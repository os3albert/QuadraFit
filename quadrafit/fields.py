# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls and attribute interpolation on the evaluated source surface."""
from math import ceil, sqrt

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from mathutils.geometry import intersect_point_line

GUIDE = "qf_flow"
DENSITY = "QF_Density"
PROTECT = "QF_Flex"


def snapshot(mesh, obj, cfg, folder):
    names = [g.name for g in obj.vertex_groups]
    arrays = {}
    controls = np.zeros((len(mesh.vertices), 2), dtype=np.float32)
    groups = {i: (DENSITY, PROTECT).index(name) for i, name in enumerate(names)
              if name in (DENSITY, PROTECT)}
    weights = []
    if groups or (cfg["weights"] and names):
        for v in mesh.vertices:
            for g in v.groups:
                if g.group in groups:
                    controls[v.index, groups[g.group]] = g.weight
                elif cfg["weights"] and g.group < len(names) and g.weight > 0:
                    weights.append((v.index, g.group, g.weight))
    if cfg["paint"] and controls.any():
        arrays["controls"] = controls
    mark = mesh.attributes.get(GUIDE)
    if cfg["guides"] and mark and mark.domain == 'EDGE':
        lines = [tuple(e.vertices) for e in mesh.edges if mark.data[e.index].value]
        if lines:
            arrays["lines"] = np.array(lines, dtype=np.int32)
    uv = mesh.uv_layers.active
    if cfg["uv"] and uv:
        values = np.empty(len(mesh.loops)*2, dtype=np.float32)
        uv.uv.foreach_get("vector", values)
        arrays["uv"] = values.reshape(-1, 2)
        cfg["uv_name"] = uv.name
    if weights:
        arrays["weights"] = np.asarray(weights, dtype=np.float64)
        cfg["groups"] = names
    if arrays or (cfg.get("face_loops") and cfg["mirror"]=="x") or cfg.get("source_density") or cfg["curvature"] or (cfg["mirror"] == "NONE" and cfg["bias"]):
        mesh.calc_loop_triangles()
        tris = np.empty(len(mesh.loop_triangles)*3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("loops", tris)
        arrays["triangles"] = tris.reshape(-1, 3)
        np.savez(folder / "fields.npz", **arrays)


def restore(obj, folder, cfg):
    path = folder / "transfer.npz"
    if not path.exists():
        return
    with np.load(path, allow_pickle=False) as data:
        if "uv" in data:
            layer = obj.data.uv_layers.new(name=cfg["uv_name"])
            layer.uv.foreach_set("vector", data["uv"])
        if "weights" in data:
            groups = {i: obj.vertex_groups.new(name=n) for i, n in enumerate(cfg["groups"])
                      if n not in (DENSITY, PROTECT)}
            for vertex, group, weight in data["weights"]:
                groups[int(group)].add([int(vertex)], float(weight), 'REPLACE')
    obj.data.update()


class Surface:
    def __init__(self, folder, inverse, cfg):
        self.map = None
        self.guide = None
        self.active = False
        self.controls = None
        self.cfg = cfg
        self.axis = "xyz".find(cfg["mirror"])
        path = folder / "fields.npz"
        if not path.exists():
            return
        with np.load(folder / "in.npz") as data:
            self.points = data["points"].reshape(-1, 3) / np.array(inverse.to_scale())
            loops = data["loops"]
        with np.load(path) as data:
            self.tri_loops = data["triangles"]
            self.tris = loops[self.tri_loops]
            if cfg["repair"]:
                # Preserve loop and vertex indices of the unmodified attribute source.
                a, b, c = self.points[self.tris].transpose(1, 0, 2)
                valid = np.linalg.norm(np.cross(b-a, c-a), axis=1) > 2e-16
                self.tri_loops = self.tri_loops[valid]
                self.tris = self.tris[valid]
                if not len(self.tris):
                    raise ValueError("Nessuna superficie valida per trasferire gli attributi")
            self.uv = data.get("uv")
            self.weights = data.get("weights")
            self.controls = data.get("controls")
            if cfg.get("source_density"):
                self.add_density(cfg["source_density"])
            if cfg["curvature"]:
                self.add_curvature(cfg["curvature"])
            if self.axis < 0 and cfg["bias"]:
                if self.controls is None:
                    self.controls = np.zeros((len(self.points), 2))
                coord = self.points[:, "xyz".index(cfg["bias_axis"])]
                width = max(1e-8, np.ptp(coord[self.tris])*0.15)
                ramp = np.clip(np.sign(cfg["bias"])*coord / width, 0, 1)
                self.controls[:, 0] = np.maximum(self.controls[:, 0], abs(cfg["bias"])*ramp)
            if "lines" in data:
                self.make_guides(data["lines"])
        self.active = self.controls is not None or self.guide is not None
        if self.controls is not None or self.uv is not None or self.weights is not None:
            self.map = BVHTree.FromPolygons(self.points.tolist(), self.tris.tolist(), all_triangles=True)

    def add_density(self, strength):
        """Diffuse log samples per unit area on the welded triangle graph."""
        _, ids = np.unique(self.points, axis=0, return_inverse=True)
        tri = ids.ravel()[self.tris]
        a, b, c = self.points[self.tris].transpose(1, 0, 2)
        areas = np.maximum(1e-20, np.linalg.norm(np.cross(b-a, c-a), axis=1))
        count = np.bincount(tri.ravel())
        sums = np.bincount(tri.ravel(), weights=np.repeat(-np.log(areas), 3))
        signal = sums / count.clip(1)
        for _ in range(3):
            mass = np.repeat(signal[tri].mean(axis=1), 3)
            signal = np.bincount(tri.ravel(), weights=mass) / count.clip(1)
        lo, hi = np.percentile(signal[count>0], [10, 95])
        field = np.zeros(len(self.points))
        field[self.tris] = np.clip((signal[tri]-lo)/max(hi-lo, np.log(2)), 0, 1)
        # Round-off in uniform grids is not a feature.
        if field.max() > .015:
            if self.controls is None:
                self.controls = np.zeros((len(self.points), 2))
            self.controls[:, 0] = np.maximum(self.controls[:, 0], strength * field)

    def add_curvature(self, strength):
        # Normal variation per unit length, measured over one target quad.
        # A finely tessellated finger must not look flatter than a coarse arm.
        a, b, c = self.points[self.tris].transpose(1, 0, 2)
        normals = np.cross(b-a, c-a)
        area = np.linalg.norm(normals, axis=1)
        normals /= np.maximum(area[:, None], 1e-15)
        ids = self.tris.ravel()
        count = np.bincount(ids, minlength=len(self.points)).clip(1)
        summed = np.column_stack([np.bincount(ids, np.repeat(axis, 3), minlength=len(count))
                                  for axis in normals.T])
        turn = np.sqrt(np.clip(1 - np.linalg.norm(summed, axis=1) / count, 0, 1))
        scale = np.bincount(ids, np.repeat(area, 3), minlength=len(count)) / count
        span = np.sqrt(.5 * area.sum() / self.cfg["target"])
        relative = np.clip(span / np.sqrt(scale.clip(1e-16)), .5, 6)
        signal = np.clip(turn * relative * 4, 0, 1)
        signal[count <= 1] = 0
        # Blur across faces, not nearby but disconnected layers.
        for _ in range(2):
            values = np.repeat(signal[self.tris].mean(axis=1), 3)
            signal = .5 * (signal + np.bincount(ids, values, minlength=len(count)) / count)
        if signal.max() > .005:
            if self.controls is None:
                self.controls = np.zeros((len(count), 2))
            self.controls[:, 0] = np.maximum(self.controls[:, 0], signal * strength)

    def samples(self, coords):
        """Batched interpolation. Keep the two sides' strongest controls."""
        if self.controls is None:
            return np.zeros((len(coords), 2))
        def evaluate(points):
            hits = [self.map.find_nearest(p) for p in points]
            q = np.array([hit[0][:] for hit in hits])
            tri = self.tris[[hit[2] for hit in hits]]
            a, b, c = self.points[tri].transpose(1, 0, 2)
            n = np.cross(b-a, c-a)
            n /= np.maximum((n*n).sum(axis=1, keepdims=True), 1e-30)
            x = (n*np.cross(q-a, c-a)).sum(axis=1)
            y = (n*np.cross(b-a, q-a)).sum(axis=1)
            weights = np.column_stack((1-x-y, x, y)).clip(0, 1)
            weights /= weights.sum(axis=1, keepdims=True)
            return np.einsum("ni,nij->nj", weights, self.controls[tri])
        result = evaluate(coords)
        if self.axis >= 0:
            reflected = coords.copy()
            reflected[:, self.axis] *= -1
            result = np.maximum(result, evaluate(reflected))
        return result

    def make_guides(self, lines):
        self.segments = []
        entries = []
        for u, v in lines:
            a, b = Vector(self.points[u]), Vector(self.points[v])
            for side in range(2 if self.axis >= 0 else 1):
                if side:
                    a, b = a.copy(), b.copy()
                    a[self.axis] *= -1
                    b[self.axis] *= -1
                length = (a-b).length
                if length < 1e-10:
                    continue
                count = max(1, ceil(length * sqrt(self.cfg["target"]) * 3))
                index = len(self.segments)
                self.segments.append((a, b))
                entries.extend((a.lerp(b, j/count), index) for j in range(count+1))
        if entries:
            self.guide = KDTree(len(entries))
            for p, index in entries:
                self.guide.insert(p, index)
            self.guide.balance()

    def line(self, p):
        _, idx, _ = self.guide.find(p)
        a, b = self.segments[idx]
        q, t = intersect_point_line(p, a, b)
        return a if t < 0 else b if t > 1 else q

    def barycentric(self, point):
        q, _, idx, _ = self.map.find_nearest(point)
        a, b, c = (Vector(self.points[i]) for i in self.tris[idx])
        u, v, w = b-a, c-a, q-a
        normal = u.cross(v)
        denom = max(normal.length_squared, 1e-30)
        x = w.cross(v).dot(normal) / denom
        y = u.cross(w).dot(normal) / denom
        coeff = np.clip([1-x-y, x, y], 0, 1)
        return idx, coeff / coeff.sum()

    def sample(self, point):
        if self.controls is None:
            return 0, 0
        idx, weights = self.barycentric(point)
        result = weights @ self.controls[self.tris[idx]]
        if self.axis >= 0:
            other = point.copy()
            other[self.axis] *= -1
            idx, weights = self.barycentric(other)
            result = np.maximum(result, weights @ self.controls[self.tris[idx]])
        return result

    def transfer(self, folder):
        if self.map is None or (self.uv is None and self.weights is None):
            return
        with np.load(folder / "out.npz") as data:
            points = [Vector(p) for p in data["points"].reshape(-1, 3)]
            faces = data["loops"].reshape(-1, 4)
        result = {}
        if self.weights is not None:
            rows = {}
            for v, group, value in self.weights:
                rows.setdefault(int(v), []).append((int(group), value))
            weights = []
            for vertex, point in enumerate(points):
                idx, coeff = self.barycentric(point)
                local = {}
                for v, factor in zip(self.tris[idx], coeff):
                    for key, value in rows.get(v, []):
                        local[key] = local.get(key, 0.0) + factor*value
                weights.extend((vertex, key, value) for key, value in local.items() if value > 1e-6)
            result["weights"] = np.asarray(weights)
        if self.uv is not None:
            # Keep shared corners identical across a continuous chart. At a UV
            # discontinuity, extrapolate the chart at the face center instead.
            corners = []
            for p in points:
                idx, coeff = self.barycentric(p)
                corners.append(coeff @ self.uv[self.tri_loops[idx]])
            uv = []
            for face in faces:
                center = sum((points[v] for v in face), Vector()) / 4
                idx, coeff = self.barycentric(center)
                tri_uv = self.uv[self.tri_loops[idx]]
                center_uv = coeff @ tri_uv
                a, b, c = self.points[self.tris[idx]]
                u, v = b-a, c-a
                normal = np.cross(u, v)
                basis = np.stack((np.cross(v, normal), np.cross(normal, u)))
                basis /= max(1e-30, normal @ normal)
                tangent = (tri_uv[1:] - tri_uv[0]).T @ basis
                for index in face:
                    step = tangent @ np.asarray(points[index] - center)
                    predicted = center_uv + step
                    sample = corners[index]
                    if np.linalg.norm(sample - predicted) > max(1e-5, 1.5*np.linalg.norm(step)):
                        sample = predicted
                    uv.extend(sample)
            result["uv"] = np.asarray(uv, dtype=np.float32)
        np.savez(folder / "transfer.npz", **result)

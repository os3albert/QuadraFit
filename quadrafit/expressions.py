# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional relative shape keys for the generated X-symmetric face rings."""

from itertools import product
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

NAMES = ("QF Palpebra +X", "QF Palpebra -X", "QF Sorriso")


def key_delta(p, e, q, tags, group, fade=True, limit=True):
    face = (tags > group) & (tags < group + 10)
    ids = np.unique(q[face])
    if len(ids) < 12:
        raise ValueError("Anelli incompleti")
    xz = p[ids][:, [0, 2]]
    size = np.ptp(xz, axis=0)
    if np.any(size <= 1e-10):
        raise ValueError("Anelli degeneri")
    x, z = ((xz - 0.5 * (xz.max(0) + xz.min(0))) / (0.5 * size)).T
    d = np.zeros(len(p))
    d[ids] = size[1] * (
        0.16 * x * x * np.exp(-2 * z * z)
        if group == 20
        else -0.28 * z * np.exp(-2 * (x * x + z * z))
    )
    n = len(p)
    patch = np.zeros(n, bool)
    patch[ids] = True
    fixed = np.zeros(n, bool)
    fixed[q[(tags > 0) & ~face]] = True
    if fixed[ids].any():
        raise ValueError("Anelli sovrapposti")
    a, b = e.T
    active = patch.copy()
    if fade:
        # Diffuse onto the adjacent surface, never off the mesh.
        for _ in range(3):
            seen = active.copy()
            active[b[seen[a]]] = True
            active[a[seen[b]]] = True
            active[fixed] = False
        halo = active & ~patch
        degree = np.bincount(e.ravel(), minlength=n)
        for _ in range(10):
            mean = np.bincount(a, d[b], minlength=n) + np.bincount(b, d[a], minlength=n)
            d[halo] = mean[halo] / degree[halo]
    if limit:
        # Only Z moves: solve an interval for each signed height difference.
        # Keep the original sign when the projected XY edge is too short.
        a, b = e[active[a] | active[b]].T
        line = p[b] - p[a]
        rest = np.linalg.norm(line, axis=1)
        flat = np.sum(line[:, :2] ** 2, axis=1)
        low = np.sqrt(np.maximum((rest * 0.54) ** 2 - flat, 0))
        high = np.sqrt(np.maximum((rest * 1.40) ** 2 - flat, 0))
        for _ in range(20):
            delta = line[:, 2] + d[b] - d[a]
            target = delta.clip(-high, high)
            must = low > 0
            target[must] = np.sign(line[must, 2]) * np.maximum(
                low[must], target[must] * np.sign(line[must, 2])
            )
            err = delta - target
            bad = np.abs(err) > rest * 0.0001
            if not bad.any():
                break
            i, j = a[bad], b[bad]
            # Split the residual between free endpoints, keeping the halo rim fixed.
            corr = err[bad] / (active[i].astype(float) + active[j])
            step = np.bincount(i, corr, minlength=n) - np.bincount(j, corr, minlength=n)
            d += 0.86 * step * active / np.bincount(np.r_[i, j], minlength=n).clip(1)
    return d


def validate(p, e, q, keys):
    """Bound edge strain over the slider cube, sample contact and orientation."""
    if not np.isfinite(keys).all():
        raise ValueError("Spostamenti non validi")
    moving = np.any(keys != 0, axis=0)
    a, b = e[moving[e].any(1)].T
    line = p[b] - p[a]
    rest2 = (line**2).sum(1)
    flat = (line[:, :2] ** 2).sum(1)
    diff = keys[:, b] - keys[:, a]
    lo = line[:, 2] + diff.clip(max=0).sum(0)
    hi = line[:, 2] + diff.clip(min=0).sum(0)
    nearest = np.maximum(0, np.maximum(lo, -hi))
    farthest = np.maximum(abs(lo), abs(hi))
    if (
        not len(rest2)
        or np.any(rest2 <= 1e-22)
        or np.any(flat + nearest**2 < 0.25 * rest2)
        or np.any(flat + farthest**2 > 2.25 * rest2)
    ):
        raise ValueError("Compressione o trazione eccessiva sul viso")
    active = q[moving[q].any(1)]

    def corners(coords):
        sides = coords[active] - coords[np.roll(active, 1, axis=1)]
        return np.cross(sides, np.roll(sides, -1, axis=1))

    ref = corners(p).sum(1)
    limit = 0.25 * (ref**2).sum(1)
    # Three single keys, pairs and all three, at half and full strength.
    faces = q.tolist()
    local = active.tolist()
    for weights in product((0, 1), repeat=3):
        if not any(weights):
            continue
        shift = np.asarray(weights) @ keys
        for t in (0.5, 1.0):
            v = p.copy()
            v[:, 2] += shift * t
            turns = corners(v)
            normal = turns.sum(1)
            if ((normal * ref).sum(1) <= limit).any() or (
                (turns * normal[:, None, :]).sum(2) <= 0
            ).any():
                raise ValueError("Piega eccessiva nella posa di prova")
            coords = v.tolist()
            tree = BVHTree.FromPolygons(coords, faces)
            patch = BVHTree.FromPolygons(coords, local)
            if any(set(local[i]).isdisjoint(faces[j]) for i, j in patch.overlap(tree)):
                raise ValueError("Contatto tra superfici nella posa di prova")


def generate(mesh):
    layer = mesh.attributes.get("qf_face_rings")
    if (
        not layer
        or layer.domain != "FACE"
        or layer.data_type != "INT"
        or not mesh.polygons
        or any(len(f.vertices) != 4 for f in mesh.polygons)
    ):
        raise ValueError("Serve la griglia quad con anelli occhi e bocca")
    tags = np.array([v.value for v in layer.data])
    p = np.array([v.co[:] for v in mesh.vertices])
    q = np.array([f.vertices[:] for f in mesh.polygons])
    e = np.array([edge.vertices[:] for edge in mesh.edges])
    keys = np.array([key_delta(p, e, q, tags, g) for g in (0, 10, 20)])
    # Check the same float coordinates that Blender will store.
    result = np.repeat(p[None], 3, axis=0).astype(np.float32)
    result[:, :, 2] += keys
    validate(p, e, q, result[:, :, 2] - p[:, 2])
    return result


class OBJECT_OT_qf_expressions(bpy.types.Operator):
    bl_idname = "object.qf_expressions"
    bl_label = "Crea pose del viso"
    bl_description = "Crea tre chiavi di forma relative a zero per palpebre e sorriso. Richiede una mesh indipendente senza chiavi"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, ctx):
        obj = ctx.object
        return bool(
            obj
            and obj.type == "MESH"
            and ctx.mode == "OBJECT"
            and obj.is_editable
            and obj.data.is_editable
            and obj.data.users == 1
            and not obj.data.shape_keys
            and not obj.get("qf_view_src")
            and "qf_face_rings" in obj.data.attributes
        )

    def execute(self, ctx):
        obj = ctx.object
        try:
            shapes = generate(obj.data)
        except (ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        try:
            obj.shape_key_add(name="Basis", from_mix=False)
            for name, coords in zip(NAMES, shapes):
                key = obj.shape_key_add(name=name, from_mix=False)
                key.value = 0.0  # Blender 5 can initialize new keys at full weight.
                key.data.foreach_set("co", coords.ravel())
            obj.data.update()
        except (RuntimeError, ValueError, TypeError) as exc:
            obj.shape_key_clear()
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, "Tre chiavi di forma create a zero · posa parziale")
        return {"FINISHED"}

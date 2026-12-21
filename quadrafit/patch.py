# SPDX-License-Identifier: GPL-3.0-or-later
"""Quad strips constrained by ordered surface strokes. No global remesher."""
from collections import defaultdict
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


class Sculpt:
    def __init__(self, obj, depsgraph):
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            if not mesh.polygons:
                raise ValueError("La scultura non ha facce")
            coords = np.empty(3 * len(mesh.vertices), dtype=np.float32)
            mesh.vertices.foreach_get("co", coords)
            matrix = np.asarray(evaluated.matrix_world)
            self.points = coords.reshape((-1, 3)) @ matrix[:3, :3].T + matrix[:3, 3]
            mesh.calc_loop_triangles()
            triangles = np.empty(3*len(mesh.loop_triangles), dtype=np.int32)
            mesh.loop_triangles.foreach_get("vertices", triangles)
            self.tri = triangles.reshape((-1, 3))
            if evaluated.matrix_world.is_negative:
                self.tri = self.tri[:, ::-1]
            self.tree = BVHTree.FromPolygons(self.points, self.tri, all_triangles=True)
            self.size = float(np.linalg.norm(np.ptp(self.points, axis=0)))
            if not self.size:
                raise ValueError("Scala nulla")
        finally:
            evaluated.to_mesh_clear()

    def project(self, p):
        hit, _, _, _ = self.tree.find_nearest(p)
        if hit is None:
            raise ValueError("Proiezione fallita")
        return hit

    def section(self, point, normal, single=False, heights=None, level=None, candidates=None):
        """Intersect the triangle soup with a plane, keeping the nearest cycle."""
        normal = normal.normalized()
        if normal.length < 0.99:
            raise ValueError("Traccia un segmento più lungo")
        if heights is None:
            heights = self.points @ np.asarray(normal)
            level = np.asarray(point) @ np.asarray(normal)
        eps = self.size*1e-8
        if candidates is None:
            candidates = self.tri
        signs = heights[candidates] > level-eps
        cuts = candidates[signs.any(axis=1) & ~signs.all(axis=1)]
        distance = {}
        for idx in np.unique(cuts):
            delta = heights[idx]-level
            distance[idx] = delta if abs(delta) >= eps else eps
        nodes = {}
        graph = defaultdict(list)
        for tri in cuts:
            pair = []
            for i in range(3):
                a, b = sorted((tri[i], tri[(i+1) % 3]))
                if (distance[a] > 0) == (distance[b] > 0):
                    continue
                key = (a, b)
                if key not in nodes:
                    t = distance[a] / (distance[a]-distance[b])
                    nodes[key] = Vector(self.points[a]*(1-t) + self.points[b]*t)
                pair.append(key)
            a, b = pair
            graph[a].append(b)
            graph[b].append(a)
        if not graph:
            raise ValueError("Nessuna sezione. Attraversa il volume con il tratto")
        start = min(nodes, key=lambda k: (point-nodes[k]).length_squared)
        current, previous = start, None
        ordered = []
        seen = set()
        while current not in seen:
            if len(graph[current]) != 2:
                raise ValueError("Sezione aperta o ramificata. Cambia posizione o usa una fascia")
            seen.add(current)
            ordered.append(nodes[current])
            a, b = graph[current]
            previous, current = current, a if a != previous else b
        if single and len(seen) != len(nodes):
            raise ValueError("Sezione con più contorni. Usa le guide o il confronto automatico")
        if current != start or len(ordered) < 3:
            raise ValueError("La sezione non forma un anello semplice")
        return ordered


def resample(points, segments, closed):
    """Arc-length parameterization. The seam vertex is never duplicated."""
    chain = [points[0]]
    for p in list(points[1:]) + ([points[0]] if closed else []):
        if (p-chain[-1]).length_squared > 1e-24:
            chain.append(p)
    if len(chain) < (4 if closed else 2):
        raise ValueError("Guida troppo corta")
    distances = np.cumsum([0.0] + [(b-a).length for a, b in zip(chain, chain[1:])])
    targets = np.linspace(0, distances[-1], segments + int(not closed), endpoint=not closed)
    coords = np.array(chain).T
    return [Vector(p) for p in np.stack([np.interp(targets, distances, axis) for axis in coords], axis=1)]


def align(previous, row, closed):
    # Correspondence by minimum squared travel, testing both winding orders.
    variants = []
    for order in (row, row[::-1]):
        if closed:
            offsets = list(range(len(row)))
        else:
            offsets = [0]
        for offset in offsets:
            candidate = order[offset:] + order[:offset]
            cost = sum((p-q).length_squared for p, q in zip(previous, candidate))
            variants.append((cost, order, offset))
    _, order, offset = min(variants, key=lambda x: x[0])
    return order[offset:] + order[:offset]


def build(sculpt, strokes, closed, segments, rows, passes):
    """Interpolate, project and relax only unconstrained rows."""
    if len(strokes) < 2:
        raise ValueError("Servono almeno due tratti in ordine")
    width = segments + int(not closed)
    grid = []
    pins = set()
    for stroke in strokes:
        line = [sculpt.project(p) for p in resample(stroke, segments, closed)]
        if grid:
            prev = grid[-1]
            line = align(prev, line, closed)
            length = sum((p-q).length for p, q in zip(prev, line)) / width
            spacing = sum((line[(i+1)%width]-line[i]).length for i in range(segments)) / segments
            n = rows or min(128, max(1, round(length/max(spacing, 1e-20))))
            if (len(grid)+n)*width > 250000:
                raise ValueError("Riduci il numero di segmenti o di file")
            for j in range(1, n):
                grid.append([sculpt.project(a.lerp(b, j/n)) for a, b in zip(prev, line)])
        pins.add(len(grid))
        grid.append(line)
    for _ in range(passes):
        moved = []
        for j in range(1, len(grid)-1):
            if j in pins:
                continue
            for i in range(0 if closed else 1, width if closed else width-1):
                p = grid[j][i]
                avg = (grid[j][i-1]+grid[j][(i+1)%width]+grid[j-1][i]+grid[j+1][i])/4
                moved.append((j, i, sculpt.project(p.lerp(avg, 0.45))))
        for j, i, p in moved:
            grid[j][i] = p

    vertices = [p for line in grid for p in line]
    faces = []
    uv = []
    winding = None
    peak = 0.0
    for j in range(len(grid)-1):
        for i in range(segments):
            a = j*width+i
            b = j*width+(i+1)%width
            corners = [a,b,b+width,a+width]
            p,q,r,s = [vertices[k] for k in corners]
            center = (p+q+r+s)/4
            _, normal, _, deviation = sculpt.tree.find_nearest(center)
            peak = max(peak, deviation)
            direction = (q-p).cross(s-p).dot(normal)
            if winding is None:
                winding = 1 if direction > 0 else -1
            coords = [p,q,r,s]
            for k, point in enumerate(coords):
                cross = (coords[(k+1)%4]-point).cross(coords[k-1]-point)
                if cross.dot(normal)*winding <= 1e-16 * sculpt.size**2:
                    raise ValueError(f"Piega alla fila {j+1}. Aggiungi un tratto intermedio o separa le guide")
            u0, u1 = i/segments, (i+1)/segments
            v0, v1 = j/(len(grid)-1), (j+1)/(len(grid)-1)
            tex = [(u0,v0), (u1,v0), (u1,v1), (u0,v1)]
            faces.append(corners[::winding])
            uv.extend(tex[::winding])
    return vertices, faces, uv, peak/sculpt.size

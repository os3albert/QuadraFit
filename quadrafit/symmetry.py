# SPDX-License-Identifier: GPL-3.0-or-later
"""Solve just the positive half. Stitch by construction, including after relaxation."""

import bmesh
from mathutils import Vector
from mathutils.kdtree import KDTree


def cut(mesh, axis, repair=True, closed=True, keep_grid=False):
    """Clip the normalized source once. Remember which border belongs to the cut."""
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        normal = Vector()
        normal[axis] = 1
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            plane_co=(0, 0, 0),
            plane_no=normal,
            dist=1e-6,
            clear_inner=True,
        )
        coplanar = [f for f in bm.faces if all(abs(v.co[axis]) < 1.1e-6 for v in f.verts)]
        if coplanar:
            bmesh.ops.delete(bm, geom=coplanar, context="FACES")
        if not bm.faces:
            raise ValueError("Metà positiva vuota. Controlla il piano")
        for v in bm.verts:
            if abs(v.co[axis]) < 1.1e-6:
                v.co[axis] = 0
        if repair:
            # Slicing a voxel mesh creates tiny slivers which fail QuadriFlow's
            # manifold test despite a valid edge fan. Collapse connected edges
            # only, never merge vertices from nearby disconnected sheets.
            bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=0.0002)
            if not keep_grid or any(len(f.verts) != 4 for f in bm.faces):
                bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        edges = [e for e in bm.edges if e.is_boundary]
        if closed:
            for edge in edges:
                for v in edge.verts:
                    if abs(v.co[axis]) > 0.0003:
                        raise ValueError("Apertura inattesa dopo il taglio")
                    v.co[axis] = 0
        seam = [all(v.co[axis] == 0 for v in e.verts) for e in edges]
        # Distinguish the natural openings of sleeves and hems from the cut.
        # Samples at most 0.001 normalized units apart on coarse edges.
        tree = None
        if any(seam) and not all(seam):
            samples = []
            for e, cut_edge in zip(edges, seam):
                a, b = e.verts
                n = min(512, 1 + int(e.calc_length() * 1000))
                samples.extend((a.co.lerp(b.co, (i + 0.5) / n), int(cut_edge)) for i in range(n))
            tree = KDTree(len(samples))
            for p, k in samples:
                tree.insert(p, k)
            tree.balance()
        bm.to_mesh(mesh)
        mesh.update()
        return any(seam), tree
    finally:
        bm.free()


class Pairs:
    def __init__(self, bm, axis, outline):
        cut, tree = outline
        self.axis = axis
        self.seam = []
        self.pairs = []
        reflected = {}
        for v in list(bm.verts):
            if not v.link_faces:
                continue
            edge = v.is_boundary and cut and (tree is None or abs(v.co[axis]) < 1e-6 or tree.find(v.co)[1])
            if edge:
                if abs(v.co[axis]) > max(.0003, .7 * max(e.calc_length() for e in v.link_edges)):
                    raise ValueError("Bordo lontano dal piano. Per una parte aperta usa Asimmetrica o Recupero parti aperte")
                v.co[axis] = 0
                reflected[v] = v
                self.seam.append(v)
            else:
                if v.co[axis] <= 0:
                    raise ValueError("Quad a cavallo del piano. Aumenta il budget o cambia seed")
                p = v.co.copy()
                p[axis] *= -1
                reflected[v] = bm.verts.new(p)
                self.pairs.append((v, reflected[v]))
        if cut and not self.seam:
            raise ValueError("La linea centrale è andata persa. Aumenta il budget")
        for f in list(bm.faces):
            if all(reflected[v] == v for v in f.verts):
                raise ValueError("Faccia collassata sul piano di simmetria")
            bm.faces.new([reflected[v] for v in reversed(list(f.verts))])
        bm.normal_update()

    @classmethod
    def from_indices(cls, vertices, mirror, axis=0):
        result = cls.__new__(cls)
        result.axis = axis
        result.seam = [v for v in vertices if v.co[axis] == 0]
        result.pairs = [(v,vertices[mirror[i]]) for i,v in enumerate(vertices) if v.co[axis] > 0]
        return result

    def sync(self, bm):
        if len(self.seam) + 2 * len(self.pairs) != len(bm.verts):
            raise ValueError("Giunzione non manifold. Cambia budget o seed")
        for v in self.seam:
            v.co[self.axis] = 0
        for v, w in self.pairs:
            if v.co[self.axis] <= 0:
                raise ValueError("Rilassamento oltre il piano")
            w.co = v.co
            w.co[self.axis] *= -1
        bm.normal_update()


def count_folds(bm):
    """Check all four corners after constraining the seam and the pairs."""
    import numpy as np

    faces = np.array([[v.co[:] for v in f.verts] for f in bm.faces])
    if faces.ndim != 3 or faces.shape[1] != 4:
        raise ValueError("Il motore non ha prodotto quad regolari")
    sides = faces - np.roll(faces, 1, axis=1)
    turns = np.cross(sides, np.roll(sides, -1, axis=1))
    dots = (turns * turns.sum(axis=1, keepdims=True)).sum(axis=2)
    return int((dots <= 0).any(axis=1).sum())

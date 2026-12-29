# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the native solver in an isolated Blender without loading the scene."""

from pathlib import Path
import sys
import traceback
import bpy
import bmesh
import numpy as np
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
if not (HERE / "flow.py").exists():
    sys.path.insert(1, str(HERE.parent / "quadrafit"))
import reconstruct, repair, symmetry, flow, weave, contours, lathe


def progress(message):
    (folder / "status").write_text(message, encoding="utf-8")


def topology(bm):
    repair.check(bm)

    # Components, Euler characteristic and number of open contours.
    def components(border):
        unseen = {v for v in bm.verts if not border or v.is_boundary}
        count = 0
        while unseen:
            stack = [unseen.pop()]
            count += 1
            while stack:
                a = stack.pop()
                for e in a.link_edges:
                    b = e.other_vert(a)
                    if (not border or e.is_boundary) and b in unseen:
                        unseen.remove(b)
                        stack.append(b)
        return count

    return (
        components(False),
        len(bm.verts) - len(bm.edges) + len(bm.faces),
        components(True),
    )


def prepare(v, t, target, axis):
    mesh = bpy.data.meshes.new("Linea")
    mesh.from_pydata(v.tolist(), [], t.tolist())
    mesh.update()
    obj = bpy.data.objects.new("Linea", mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.context.view_layer.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    proxy = reconstruct.fragmented(bm)
    if proxy:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1.0e-8)
        # Keep real openings on split but otherwise regular sheets.
        if any(e.is_boundary for e in bm.edges) and not any(repair.problems(bm)):
            proxy = False
    if proxy:
        progress("Ricucitura della superficie")
        bm.clear()
        reconstruct.volume(
            obj, target, None, min(360, max(180, round(1.71 * np.sqrt(target))))
        )
        mesh = obj.data
        bm.from_mesh(mesh)
        if axis < 0:
            bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=0.0002)
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    else:
        repair.clean(bm, True)
    base = topology(bm)
    if not proxy or axis < 0:
        bm.to_mesh(mesh)
        mesh.update()
    bm.free()
    outline = symmetry.cut(mesh, axis, closed=base[2] == 0) if axis >= 0 else None
    return obj, mesh, base, outline, proxy


def seed_grid(obj, mesh, base, outline, axis, count, seed):
    prev = obj.data
    obj.data = mesh.copy()
    if prev != mesh:
        bpy.data.meshes.remove(prev)
    status = bpy.ops.object.quadriflow_remesh(
        mode="FACES",
        target_faces=count,
        seed=seed,
        use_mesh_symmetry=False,
        use_preserve_sharp=False,
        use_preserve_boundary=True,
    )
    if (
        status != {"FINISHED"}
        or not obj.data.polygons
        or any(len(f.vertices) != 4 for f in obj.data.polygons)
    ):
        raise ValueError("Griglia incompleta. Verifica le normali e le aperture")
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        repair.candidate(bm, True)
        pairs = None
        if axis >= 0:
            pairs = symmetry.Pairs(bm, axis, outline)
            pairs.sync(bm)
        if topology(bm) != base:
            raise ValueError("Un'apertura o una componente andrebbe perduta")
        # A corner landing on the cut becomes a valence-two lens when
        # mirrored. Subdivision cannot remove that pole. Retry upstream.
        if any(not v.is_boundary and len(v.link_edges) < 3 for v in bm.verts):
            raise ValueError("Polo interno con due spigoli")
        if symmetry.count_folds(bm) or flow.intersections(bm):
            flow.refine_local(bm, base[2] == 0)
            if pairs:
                for step in range(7):
                    pairs.sync(bm)
                    contacts = flow.intersections(bm)
                    if base[2] or not contacts or len(contacts) > 64 or step == 6:
                        break
                    flow.separate_contacts(bm, contacts)
                    flow.untangle(bm)
            if symmetry.count_folds(bm) or flow.intersections(bm):
                raise ValueError("Pieghe o contatti nella griglia iniziale")
        bm.verts.index_update()
        return np.array([v.co[:] for v in bm.verts]), np.array(
            [[v.index for v in f.verts] for f in bm.faces], dtype=np.int64
        )
    finally:
        bm.free()


def check(p, q):
    turns, d = weave.corners(p, q)
    if (
        not np.isfinite(p).all()
        or d.min() <= 1.0e-10
        or (weave.dot(turns, turns.sum(1)[:, None]) <= 0).any()
    ):
        raise ValueError("Quad ripiegati o degeneri")
    faces = q.tolist()
    tree = BVHTree.FromPolygons(p.tolist(), faces)
    if any(i < j and set(faces[i]).isdisjoint(faces[j]) for i, j in tree.overlap(tree)):
        raise ValueError("Intersezioni fra facce separate")


def verified_edges(x, f, rows):
    # A closed polygon is not sufficient. Every marked edge must continue
    # straight across a four-valent fan on the finished surface.
    net = weave.Net(x, f)
    left, center, right = net.rows
    pairs = set(zip(left, center, right))
    edges = []
    for line in rows:
        if len(set(line)) != len(line) or len(line) < 4:
            raise ValueError("Anello non semplice")
        for a, b, c in zip(np.roll(line, 1), line, np.roll(line, -1)):
            if (min(a, c), b, max(a, c)) not in pairs:
                raise ValueError("Anello interrotto")
            edges.append((a, b))
    return np.array(edges, dtype=np.int32)


def manifold(x, f):
    bm = bmesh.new()
    try:
        vs = [bm.verts.new(a) for a in x]
        for face in f:
            bm.faces.new([vs[i] for i in face])
        if any(not a.is_manifold or len(a.link_edges) < 3 for a in vs):
            raise ValueError("Raccordo non valido")
        if any(not e.is_contiguous for e in bm.edges):
            raise ValueError("Raccordo aperto")
        return len(x) - len(bm.edges) + len(f)
    finally:
        bm.free()


def lathe_candidate(v, t, target, axis):
    result = lathe.solve(v, t, target, axis)
    if result is None:
        return
    p, q, m, n = result
    check(p, q)
    # Reject overly coarse profiles, e.g. a flange flattened between two rows.
    tree = BVHTree.FromPolygons(p.tolist(), q.tolist())
    limit = min(0.018, 0.62 / np.sqrt(target))
    if any(tree.find_nearest(t)[3] > limit for t in v[:: max(1, len(v) // 12000)]):
        raise ValueError("Profilo approssimato")
    grid = np.arange((n + 1) * m).reshape(-1, m)
    # Exclude ends, where the corner valence of a cap may interrupt the row.
    rows = grid[1:-1]
    if not len(rows):
        return
    return p, q, False, verified_edges(p, q, rows), len(rows), "Profilo"


def solve(v, t, target, axis):
    progress("Analisi dei contorni")
    try:
        result = lathe_candidate(v, t, target, axis)
        if result is not None:
            return result
    except ValueError:
        pass
    obj, mesh, base, outline, proxy = prepare(v, t, target, axis)
    tree = BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)
    samples = np.unique(v, axis=0)
    # A coarse scaffold puts fewer singularities into the final layout.
    split = target >= 4000 and base[2] == 0
    count = round(target / (2 if axis >= 0 else 1) / (4 if split else 1))
    # Empirical proxy compensation. Bin larger requests before the
    # measured budget correction so tiny slider changes reuse the layout.
    if proxy and split:
        count = int(count * (1.05 if axis >= 0 else 1.2) / 25) * 25
    best = None
    for attempt in range(3):
        progress(f"Griglia iniziale · {attempt + 1}/3")
        try:
            p, q = seed_grid(obj, mesh, base, outline, axis, count, attempt)
            ratio = len(q) * (4 if split else 1) / target
            if best is None or abs(ratio - 1) < best[0]:
                best = abs(ratio - 1), p, q
            if best[0] < 0.10:
                break
            count = round(count / np.clip(ratio, 0.55, 1.8))
            reason = "Numero di quad fuori obiettivo"
        except (ValueError, RuntimeError) as exc:
            reason = str(exc)
            count = round(count * 1.07)
    if best is None or best[0] > 0.2:
        raise ValueError(reason + ". Prova un budget più alto")
    _, p, q = best
    progress("Continuità delle file")
    net = weave.Net(p, q, axis)
    p = net.safe(p, net.smooth(p, 14, samples))
    if split:
        p = net.safe(p, net.conform(p, tree, samples, 2))
        p, q = net.divide(p)
        check(p, q)
        net = weave.Net(p, q, axis)
    for step in range(4):
        progress(f"Flusso e dettagli · {step + 1}/4")
        p = net.safe(p, net.smooth(p, 12, samples if step < 2 else None))
        p = net.safe(p, net.conform(p, tree, samples))
    progress("Verifica dei quad")
    p = net.safe(p, net.smooth(p, 24, finish=True))
    p = net.safe(p, net.conform(p, tree, samples, 2))
    p = net.safe(p, net.smooth(p, 6, finish=True))
    check(p, q)
    if axis in (-1, 0) and base[2] == 0 and len(q) >= 2000:
        progress("Verifica delle orbite e dei raccordi")
        try:
            x, f, rows = contours.apply(p, q, tree, samples, axis, target, check)
            edges = verified_edges(x, f, rows)
            if manifold(x, f) == base[1]:
                return x, f, proxy, edges, len(rows), "Contorni"
        except ValueError as exc:
            print("Linea · Griglia conservata ·", exc)
    return p, q, proxy, np.empty((0, 2), dtype=np.int32), 0, "Superficie"


def run():
    with np.load(folder / "input.npz") as data:
        v, t, axis, target, scale = (
            data["v"],
            data["t"],
            int(data["axis"]),
            int(data["target"]),
            data["scale"],
        )
    v = v * scale
    center = 0.5 * (v.min(0) + v.max(0))
    diag = np.linalg.norm(np.ptp(v, axis=0))
    if not np.isfinite(diag) or diag <= 0:
        raise ValueError("Dimensioni non valide")
    p, q, proxy, loops, count, layout = solve((v - center) / diag, t, target, axis)
    out = ((p * diag + center) / scale).astype(np.float32)
    check((out * scale - center) / diag, q)
    np.savez(
        folder / "result.npz",
        v=out,
        f=q,
        proxy=proxy,
        loops=loops,
        count=count,
        layout=layout,
    )


if __name__ == "__main__":
    folder = Path(sys.argv[sys.argv.index("--") + 1])
    try:
        run()
    except Exception as exc:
        traceback.print_exc()
        (folder / "error").write_text(str(exc), encoding="utf-8")
        raise

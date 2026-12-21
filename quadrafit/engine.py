# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside a disposable Blender process, with no user scene loaded."""
import json
import math
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import geometry
import loft
import cage
from fields import Surface
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def signature(bm):
    """Count components, Euler characteristic and boundary circuits."""
    if not bm.faces or any(not v.is_manifold for v in bm.verts):
        raise ValueError("Mesh non manifold. Controlla vertici e spigoli condivisi")
    if any(not (e.is_contiguous or e.is_boundary) for e in bm.edges):
        raise ValueError("Normali incoerenti o spigoli non manifold")

    def count(boundary):
        for v in bm.verts:
            v.tag = False
        groups = 0
        for v in bm.verts:
            if v.tag or (boundary and not v.is_boundary):
                continue
            groups += 1
            v.tag = True
            stack = [v]
            while stack:
                a = stack.pop()
                for e in a.link_edges:
                    b = e.other_vert(a)
                    if not b.tag and (not boundary or e.is_boundary):
                        b.tag = True
                        stack.append(b)
        return groups

    return (count(False), len(bm.verts) - len(bm.edges) + len(bm.faces), count(True))


def prepare(mesh, cfg):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if not bm.faces:
        raise ValueError("La mesh è priva di facce")
    # Keep the local origin fixed for QuadriFlow mirror planes.
    scale = Vector(cfg["scale"])
    if min(scale) <= 0:
        raise ValueError("Scala nulla su un asse")
    bm.transform(Matrix.Diagonal(scale).to_4x4())
    lo = Vector(tuple(min(v.co[i] for v in bm.verts) for i in range(3)))
    hi = Vector(tuple(max(v.co[i] for v in bm.verts) for i in range(3)))
    diag = (hi - lo).length
    if not math.isfinite(diag) or diag <= 0:
        raise ValueError("Dimensioni non valide")
    bm.transform(Matrix.Scale(1 / diag, 4))
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-8)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    topology = signature(bm)
    bm.faces.index_update()
    tree = BVHTree.FromBMesh(bm)
    mats = [f.material_index for f in bm.faces]
    samples = sample_points(bm)
    bm.to_mesh(mesh)
    bm.free()
    for axis in "xyz":
        setattr(mesh, "use_mirror_" + axis, axis == cfg["mirror"])
    return topology, tree, samples, mats, Matrix.Diagonal(Vector(tuple(diag / s for s in scale))).to_4x4()


def sample_points(bm):
    points = []
    for items, get in ((bm.verts, lambda v: v.co.copy()), (bm.faces, lambda f: f.calc_center_median())):
        step = max(1, math.ceil(len(items) / 4096))
        items.ensure_lookup_table()
        points.extend(get(items[i]) for i in range(0, len(items), step))
    return points


def stitch_mirror(bm, mirror):
    """Join duplicate seam vertices left by the native mirror pass."""
    if mirror == "NONE":
        return
    axis = "xyz".index(mirror)
    seam = [v for v in bm.verts if v.is_boundary and abs(v.co[axis]) < 0.0002]
    for v in seam:
        v.co[axis] = 0
    if seam:
        bmesh.ops.remove_doubles(bm, verts=seam, dist=1e-6)
        bm.normal_update()


def adjust_cost(bm, field, stats):
    """Match face area to inverse local density, repel poles from flex zones."""
    if not field.active:
        return
    gain = field.cfg["gain"]
    density = []
    areas = []
    pole_mass = flex_mass = 0.0
    guide_errors = []
    for v in bm.verts:
        d, flex = field.sample(v.co)
        areas.append(sum(f.calc_area() for f in v.link_faces) / len(v.link_faces))
        density.append(1 + gain * max(d, flex))
        if not v.is_boundary:
            flex_mass += flex
            if len(v.link_edges) != 4:
                pole_mass += flex
        if field.guide:
            size = math.sqrt(areas[-1])
            distance = (field.line(v.co) - v.co).length / max(size, 1e-10)
            if distance < 0.48:
                guide_errors.append(distance)
    if field.controls is not None:
        mass = np.array(areas) * np.array(density)
        error = float(np.std(mass) / np.mean(mass))
        stats.update(area_error=error, flex_poles=float(pole_mass))
        stats["cost"] += 1.8 * error + 3 * pole_mass / max(1, flex_mass)
    if field.guide:
        error = sum(guide_errors) / len(guide_errors) if guide_errors else 0.48
        stats.update(guide_error=error, guided=len(guide_errors))
        stats["cost"] += field.cfg["pull"] * error


def relax(bm, tree, cfg, field):
    """Jacobi tangential relaxation with bounded nearest-surface projection."""
    axis = "xyz".find(cfg["mirror"])
    movable = [v for v in bm.verts if not v.is_boundary and
               not (cfg["sharp"] and any(e.calc_face_angle(0) > 0.6 for e in v.link_edges))]
    for _ in range(cfg["steps"]):
        if field.controls is not None:
            weights = {v: 1 + cfg["gain"] * max(field.sample(v.co)) for v in bm.verts}
        moves = []
        for v in movable:
            offsets = [e.other_vert(v).co - v.co for e in v.link_edges]
            delta = sum(offsets, Vector()) / len(offsets)
            if field.controls is not None:
                factors = [weights[e.other_vert(v)] for e in v.link_edges]
                delta = sum((d * w for d, w in zip(offsets, factors)), Vector()) / sum(factors)
            delta -= v.normal * delta.dot(v.normal)
            p = v.co + 0.35 * delta
            if field.guide:
                q = field.line(v.co)
                radius = 0.48 * sum(d.length for d in offsets) / len(offsets)
                if (q - v.co).length < radius:
                    p = p.lerp(q, cfg["pull"] * 0.55)
            hit, normal, _, dist = tree.find_nearest(p)
            if hit is None or normal.dot(v.normal) < 0.35:
                continue
            if axis >= 0 and abs(v.co[axis]) < 1e-6:
                hit[axis] = 0
            if (hit - v.co).length < 0.4 * min(d.length for d in offsets):
                moves.append((v, hit))
        for v, point in moves:
            v.co = point
        bm.normal_update()


def measure(bm, tree, samples, target):
    output = BVHTree.FromBMesh(bm)
    errors = [output.find_nearest(p)[3] for p in samples]
    errors.extend(tree.find_nearest(p)[3] for p in sample_points(bm))
    rms = math.sqrt(sum(d*d for d in errors) / len(errors))
    irregular = sum(len(v.link_edges) != 4 for v in bm.verts if not v.is_boundary)
    shape = 0
    count = len(bm.faces)
    for f in bm.faces:
        if len(f.verts) != 4 or f.calc_area() < 1e-15:
            raise ValueError("Facce degeneri o non quadrangolari")
        perimeter = f.calc_perimeter()
        # Isoperimetric ratio equals one for a square.
        shape += max(0, 1 - 16 * f.calc_area() / perimeter**2)
    poles = irregular / len(bm.verts)
    cost = (abs(count / target - 1) + 2 * shape / count + poles
            + 60 * rms + 5 * max(errors))
    return dict(cost=cost, faces=count, rms=rms, peak=max(errors),
                poles=irregular, shape=shape/count)


def solve(folder):
    cfg = json.loads((folder / "config.json").read_text())
    source = geometry.load(folder / "in.npz")
    topology, tree, samples, mats, inverse = prepare(source, cfg)
    field = Surface(folder, inverse, cfg)
    obj = bpy.data.objects.new("QuadraFit", source)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    best = None
    history = []
    target = budget = cfg["target"]
    methods = []
    can_loft = topology == (1, 2, 0) and cfg["mirror"] == "NONE" and not cfg["sharp"]
    if cfg["method"] == "LOFT" and not can_loft:
        raise ValueError("Sezioni richiede un volume chiuso senza fori. Disattiva simmetria e spigoli vivi")
    if can_loft and cfg["method"] in {"AUTO", "LOFT"}:
        methods += [("Sezioni", i) for i in range(cfg["attempts"] if cfg["method"] == "LOFT" else 1)]
    if cfg["method"] in {"AUTO", "QUAD"}:
        methods += [("QuadriFlow", i) for i in range(cfg["attempts"])]
    if cfg["method"] in {"AUTO", "CAGE"}:
        methods.append(("Gabbia", 0))
    for index, (method, i) in enumerate(methods, 1):
        if method == "Gabbia" and best and abs(best["faces"]/target - 1) < 0.25 and not best["changed"]:
            continue
        (folder / "progress").write_text(f"{method} {index}/{len(methods)}")
        trial = source.copy()
        obj.data = trial
        bpy.context.view_layer.update()
        bm = bmesh.new()
        seed = cfg["seed"] + i
        try:
            if method == "Gabbia":
                cage.generate(obj, bm, target, tree, cfg)
                bm.to_mesh(obj.data)
            elif method == "Sezioni":
                loft.generate(obj, bm, target, i)
                bm.to_mesh(obj.data)
            else:
                status = bpy.ops.object.quadriflow_remesh(
                    mode='FACES', target_faces=budget, seed=seed,
                    use_mesh_symmetry=cfg["mirror"] != "NONE",
                    use_preserve_sharp=cfg["sharp"], use_preserve_boundary=cfg["boundary"])
                if 'FINISHED' not in status:
                    raise ValueError("QuadriFlow non è riuscito a generare la mesh")
                bm.from_mesh(obj.data)
                stitch_mirror(bm, cfg["mirror"])
            result_signature = signature(bm)
            if cfg["mirror"] != "NONE":
                bm.to_mesh(obj.data)
            changed = result_signature != topology
            if changed and cfg["strict"]:
                raise ValueError(f"Topologia cambiata {topology} → {result_signature}. Prova più quad o disattiva il controllo topologico")
            def evaluate():
                if method == "Sezioni":
                    loft.validate(bm, tree)
                stats = measure(bm, tree, samples, target)
                adjust_cost(bm, field, stats)
                if method == "Sezioni" and stats["peak"] > 0.045:
                    raise ValueError("Scostamento eccessivo della ricostruzione a sezioni")
                stats.update(method=method, changed=changed, original=topology, output=result_signature)
                if changed:
                    stats["cost"] += 1 + sum(abs(a-b) for a, b in zip(topology, result_signature))
                return stats

            raw = evaluate()
            raw.update(seed=seed, budget=budget if method == "QuadriFlow" else target, relaxed=False)
            history.append(raw)
            if cfg["steps"]:
                relax(bm, tree, cfg, field)
                try:
                    refined = evaluate()
                    refined.update(seed=seed, budget=raw["budget"], relaxed=True)
                    history.append(refined)
                    if refined["cost"] < raw["cost"]:
                        raw = refined
                        bm.to_mesh(obj.data)
                except ValueError:
                    pass
            if best is None or raw["cost"] < best["cost"]:
                best = raw
                indices = [mats[tree.find_nearest(f.center)[2]] for f in obj.data.polygons]
                geometry.save(folder / "out.npz", obj.data, np.array(indices, dtype=np.int32))
            # Correct systematic undershoot/overshoot, limiting each adjustment.
            if method == "QuadriFlow":
                budget = max(10, min(200000, round(budget * min(1.3, max(0.7, target/raw["faces"])))))
        except (RuntimeError, ValueError) as exc:
            history.append(dict(error=str(exc), method=method, seed=seed))
            if method == "QuadriFlow":
                budget = min(200000, round(1.1 * budget))
        finally:
            bm.free()
            result = obj.data
            obj.data = source
            bpy.data.meshes.remove(result)
    if best is None:
        raise ValueError(history[-1]["error"])
    (folder / "progress").write_text("Trasferimento attributi")
    field.transfer(folder)
    return dict(best=best, history=history, inverse=list(inverse.to_scale()),
                settings=cfg, controls=field.active)


if __name__ == "__main__":
    folder = Path(sys.argv[-1])
    try:
        report = solve(folder)
    except Exception as exc:
        traceback.print_exc()
        report = dict(error=str(exc))
    (folder / "result.json").write_text(json.dumps(report))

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
import repair
import reconstruct
import flow
import biped
import symmetry
from time import perf_counter
from fields import Surface
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def signature(bm, hint="Prova più quad o il motore Gabbia."):
    """Count components, Euler characteristic and boundary circuits."""
    repair.check(bm, hint)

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
    before = len(mesh.polygons)
    if cfg["repair"]:
        # Blender validates duplicate faces (including opposite winding) in C.
        mesh.validate()
    validated = before - len(mesh.polygons)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if not bm.faces:
        raise ValueError("La mesh è priva di facce")
    # Isolated points should have no influence on the working scale.
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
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
    # Preserve the input winding on disconnected UV charts for the fit.
    fragmented = cfg["method"] == "BIPED" or cfg["rebuild"] == "VOLUME" or (
        cfg["rebuild"] == "AUTO" and cfg["repair"] and reconstruct.fragmented(bm))
    reference = None
    if fragmented:
        bm.faces.index_update()
        reference = (BVHTree.FromBMesh(bm), [f.material_index for f in bm.faces])
    caps = (cfg["repair"] and cfg["method"] != "BIPED" and
            (cfg.get("cap_mode") == "ON" or
             (cfg.get("cap_mode", "ZONE") == "ZONE" and cfg.get("zone_input", cfg.get("zone")))))
    defects = ({tuple(v.co) for e in bm.edges if len(e.link_faces)>2 for v in e.verts}
               if caps and cfg.get("zone_input", cfg.get("zone")) else set())
    repairs = repair.clean(bm, cfg["repair"])
    if defects:
        repairs["caps"] = repair.close_split_pinholes(bm, defects, cfg.get("cap_size", 5) / 100)
    if caps:
        repairs["patches"] = repair.close_small_holes(bm, cfg.get("cap_size", 5) / 100)
    repairs["removed_faces"] += validated
    repairs["loose"] = len(loose)
    hint = ("Controlla la mesh con Seleziona difetti." if cfg["repair"]
            else "Attiva Ripara mesh sulla copia.")
    topology = signature(bm, hint)
    bm.faces.index_update()
    if reference and (cfg["method"] == "BIPED" or cfg["rebuild"] == "VOLUME" or topology[0] >= 64):
        tree, mats = reference
    else:
        reference = None
        tree = BVHTree.FromBMesh(bm)
        mats = [f.material_index for f in bm.faces]
    samples = sample_points(bm)
    bm.to_mesh(mesh)
    bm.free()
    for axis in "xyz":
        setattr(mesh, "use_mirror_" + axis, axis == cfg["mirror"])
    inverse = Matrix.Diagonal(Vector(tuple(diag / s for s in scale))).to_4x4()
    return topology, tree, samples, mats, inverse, repairs, bool(reference)


def sample_points(bm):
    points = []
    for items, get in ((bm.verts, lambda v: v.co.copy()), (bm.faces, lambda f: f.calc_center_median())):
        step = max(1, math.ceil(len(items) / 4096))
        items.ensure_lookup_table()
        points.extend(get(items[i]) for i in range(0, len(items), step))
    return points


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


def relax(bm, tree, cfg, field, pairs=None):
    """Jacobi tangential relaxation with bounded nearest-surface projection."""
    axis = "xyz".find(cfg["mirror"])
    movable = [v for v in bm.verts if not v.is_boundary and
               not (cfg["sharp"] and any(e.calc_face_angle(0) > 0.6 for e in v.link_edges))]
    bias = cfg["bias"] if axis < 0 else 0
    if bias:
        side = "xyz".index(cfg["bias_axis"])
        # Fade the lateral drift smoothly to zero at either end of the
        # model. Keep the constrained boundary and crease vertices fixed.
        low = min(v.co[side] for v in bm.verts)
        high = max(v.co[side] for v in bm.verts)
        if low >= 0 or high <= 0:
            bias = 0
    if pairs:
        movable = [v for v in movable if v.co[axis] >= 0]
    for _ in range(cfg["steps"]):
        if field.controls is not None:
            weights = {v: 1 + cfg["gain"] * max(field.sample(v.co)) for v in bm.verts}
        moves = []
        for v in movable:
            offsets = [e.other_vert(v).co - v.co for e in v.link_edges]
            delta = sum(offsets, Vector()) / len(offsets)
            if field.controls is not None:
                factors = [weights[e.other_vert(v)] for e in v.link_edges]
                weighted = sum((d * w for d, w in zip(offsets, factors)), Vector()) / sum(factors)
                delta += (weighted - delta) * (1 + cfg.get("source_density", 0))
            limit = min(d.length for d in offsets)
            delta *= 0.35
            if bias:
                t = v.co[side] / (high if v.co[side] > 0 else low)
                shift = min(limit * 0.23, (high-low) * 0.11 / cfg["steps"])
                delta[side] += shift * bias * (1 - t*t)**2
            delta -= v.normal * delta.dot(v.normal)
            p = v.co + delta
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
            if (hit - v.co).length < 0.4 * limit:
                moves.append((v, hit))
        for v, point in moves:
            v.co = point
        if pairs:
            pairs.sync(bm)
        else:
            bm.normal_update()


def refine_pairs(bm, pairs):
    """Keep the original if corner correction would worsen the symmetric mesh."""
    before = pairs.folds(bm), len(flow.intersections(bm))
    if not before[0]:
        return before
    backup = [v.co.copy() for v in bm.verts]
    try:
        flow.untangle(bm)
        pairs.sync(bm)
        after = pairs.folds(bm), len(flow.intersections(bm))
        if after[0] < before[0] and after[1] <= before[1]:
            return after
    except ValueError:
        pass
    for v, point in zip(bm.verts, backup):
        v.co = point
    bm.normal_update()
    return before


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
    try:
        if cfg.get("plane_miss"):
            raise ValueError("Il piano non attraversa la parte")
        return attempt(folder, cfg.copy())
    except (ValueError, RuntimeError) as exc:
        if (cfg["rebuild"] == "VOLUME" or not cfg.get("safe_open") or not cfg.get("open_input") or
                cfg["method"] not in {"AUTO","QUAD","FLOW","CAGE"}):
            raise
        reason = str(exc)
    # Start over from the untouched input. A failed mirrored trial has
    # already bisected its private mesh, so reusing it would lose one side.
    (folder / "progress").write_text("Recupero parte aperta · contorni verificati")
    original_method = cfg["method"]
    cfg.update(zone=True, method="FLOW", mirror="NONE", boundary=True, rebuild="OFF",
               strict=True, bias=0., steps=max(4,cfg["steps"]), recovery=True)
    try:
        report = attempt(folder, cfg)
    except (ValueError, RuntimeError) as exc:
        raise ValueError(f"{reason} | Recupero fallito · {exc}. Riparti dalla parte estratta e controlla i bordi") from exc
    report["best"]["retry"] = dict(method=original_method, reason=reason)
    return report


def attempt(folder, cfg):
    source = geometry.load(folder / "in.npz")
    (folder / "progress").write_text("Verifica e pulizia mesh")
    topology, tree, samples, mats, inverse, repairs, rebuild = prepare(source, cfg)
    if cfg["method"]=="FLOW" and cfg.get("zone_input") and topology[2] and cfg["mirror"]=="NONE":
        cfg["zone"]=True
    field = Surface(folder, inverse, cfg)
    obj = bpy.data.objects.new("QuadraFit", source)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if cfg["method"] == "BIPED":
        if cfg["mirror"] != "NONE":
            raise ValueError("Il bipede usa i due lati indipendenti. Scegli Asimmetrica")
        (folder / "progress").write_text("Costruzione degli anelli anatomici")
        bm = bmesh.new()
        try:
            layout, bones, stats = biped.build(bm, source, tree, cfg)
            signature_out = signature(bm)
            if signature_out != (1, 2, 0) or stats["folds"] or stats["intersections"]:
                raise ValueError(f"Bipede incompatibile · {stats['folds']} quad concavi, "
                                 f"{stats['intersections']} incroci. Verifica posa, pollici e proporzioni")
            stats.update(measure(bm, tree, samples, cfg["target"]))
            if stats["rms"] > .018 or stats["peak"] > .12:
                raise ValueError("Scostamento eccessivo dal bipede. Verifica posa A e proporzioni")
            stats.update(method="Bipede FK", original=topology, output=signature_out,
                         changed=signature_out != topology, budget=cfg["target"])
            (folder / "progress").write_text("Distribuzione dei pesi del rig")
            bones = biped.save_skin(folder, layout, bones, bm, inverse)
            bm.to_mesh(source)
            indices = [mats[tree.find_nearest(f.center)[2]] for f in source.polygons]
            geometry.save(folder / "out.npz", source, np.array(indices,dtype=np.int32))
            field.transfer(folder)
            return dict(best=stats, history=[stats], repair=repairs, bones=bones,
                        inverse=list(inverse.to_scale()), settings=cfg)
        finally:
            bm.free()
    proxy = None
    if rebuild:
        (folder / "progress").write_text("Ricostruzione delle superfici frammentate")
        bpy.context.view_layer.update()
        proxy = reconstruct.volume(obj, cfg["target"], topology, cfg["resolution"])
        source = obj.data
        base = bmesh.new()
        try:
            base.from_mesh(source)
            topology = signature(base, "Cambia risoluzione del volume.")
        finally:
            base.free()
        proxy["output"] = topology
    axis = "xyz".find(cfg["mirror"])
    # The half solve operates on a private copy. The full BVH, original
    # scale, material and UV interpolation all stay in the original frame.
    if axis >= 0:
        outline = symmetry.cut(source,axis,cfg["repair"],not topology[2])
    best = None
    history = []
    target = budget = cfg["target"]
    methods = []
    can_loft = topology == (1, 2, 0) and cfg["mirror"] == "NONE" and not cfg["sharp"]
    if cfg["method"] == "LOFT" and not can_loft:
        raise ValueError("Sezioni richiede un volume chiuso senza fori. Disattiva simmetria e spigoli vivi")
    if can_loft and cfg["method"] in {"AUTO", "LOFT"}:
        methods += [("Sezioni", i) for i in range(cfg["attempts"] if cfg["method"] == "LOFT" else 1)]
    if cfg["method"] == "FLOW" or (cfg["method"] == "AUTO" and not cfg["sharp"] and
                                      cfg["mirror"] == "NONE" and (rebuild or not can_loft or cfg["curvature"])):
        methods += [("Flusso organico", i) for i in range(3 if cfg.get("zone") else 1)]
    if cfg["method"] in {"AUTO", "QUAD"}:
        methods += [("QuadriFlow", i) for i in range(cfg["attempts"])]
    if cfg["method"] in {"AUTO", "CAGE"} or cfg.get("recovery"):
        methods.append(("Gabbia", 0))
    for index, (method, i) in enumerate(methods, 1):
        # A rebuilt sculpt already has a fitted all-quad shell. Avoid full
        # solver reruns if the requested density and shape checks are met.
        if (proxy and best and best["method"] == "Flusso organico" and not best["changed"]
                and abs(best["faces"]/target - 1) <= 0.12 and best["rms"] < 0.008
                and best["shape"] < 0.20 and not best.get("folds") and not best.get("intersections")):
            break
        if (cfg.get("zone") and best and not best.get("folds") and not best.get("intersections")
                and not best["changed"] and abs(best["faces"]/target - 1) < .12):
            break
        if method == "Gabbia" and best and abs(best["faces"]/target - 1) < 0.25 and not best["changed"]:
            continue
        (folder / "progress").write_text(f"{method} {index}/{len(methods)}")
        started = perf_counter()
        trial = source.copy()
        obj.data = trial
        bpy.context.view_layer.update()
        bm = bmesh.new()
        seed = cfg["seed"] + i
        pairs = None
        factor = 2 if axis>=0 else 1
        try:
            if method == "Flusso organico":
                if cfg["mirror"] != "NONE":
                    raise ValueError("Scegli Asimmetrica per Flusso organico o usa Automatico")
                flow.generate(obj, bm, target, tree, cfg, variant=i)
            elif method == "Gabbia":
                cage.generate(obj, bm, target/factor, tree, dict(cfg,mirror="NONE"))
            elif method == "Sezioni":
                loft.generate(obj, bm, target, i)
            else:
                if i and axis < 0 and cfg["repair"]:
                    # Repair sub-pixel slivers on a retry, preserving the original BVH.
                    tmp = bmesh.new()
                    try:
                        tmp.from_mesh(trial)
                        bmesh.ops.dissolve_degenerate(tmp,edges=list(tmp.edges),dist=.0002)
                        bmesh.ops.triangulate(tmp,faces=list(tmp.faces))
                        bmesh.ops.recalc_face_normals(tmp,faces=list(tmp.faces))
                        tmp.to_mesh(trial)
                        trial.update()
                    finally:
                        tmp.free()
                count_in = len(trial.polygons), len(trial.vertices)
                coords = np.empty(3*count_in[1],dtype=np.float32)
                trial.vertices.foreach_get("co",coords)
                status = bpy.ops.object.quadriflow_remesh(
                    mode='FACES', target_faces=max(5,round(budget/factor)), seed=seed,
                    use_mesh_symmetry=False,
                    use_preserve_sharp=cfg["sharp"], use_preserve_boundary=axis>=0 or cfg["boundary"])
                if 'FINISHED' not in status:
                    raise ValueError("QuadriFlow non è riuscito a generare la mesh")
                if (len(obj.data.polygons), len(obj.data.vertices)) == count_in:
                    trial_coords = np.empty_like(coords)
                    obj.data.vertices.foreach_get("co", trial_coords)
                    if np.array_equal(coords, trial_coords):
                        raise ValueError("Il risolutore ha restituito la mesh invariata")
                bm.from_mesh(obj.data)
            if axis>=0:
                repair.candidate(bm,cfg["repair"])
                pairs = symmetry.Pairs(bm,axis,outline)
            cleanup = repair.candidate(bm, cfg["repair"])
            if pairs:
                pairs.sync(bm)
            result_signature = signature(bm, "Risultato non valido dopo il calcolo.")
            if method == "Flusso organico" or cfg.get("recovery"):
                closed = result_signature[0] == 1 and (not result_signature[2] or cfg.get("zone"))
                folds, crossings, initial = flow.refine_local(bm, closed, cfg.get("zone"))
            if pairs and not topology[2] and result_signature[2]:
                raise ValueError("Bordo inatteso sul volume simmetrico")
            if pairs:
                folds, crossings = refine_pairs(bm, pairs)
            # Score and serialize exactly the same mesh after any repair.
            bm.to_mesh(obj.data)
            changed = result_signature != topology
            if changed and cfg["strict"]:
                raise ValueError(f"Topologia cambiata {topology} → {result_signature}. Prova più quad. Per un capo usa Abiti aperti sulla parte estratta")
            def evaluate():
                if method == "Sezioni":
                    loft.validate(bm, tree)
                stats = measure(bm, tree, samples, target)
                if method == "Flusso organico" or cfg.get("recovery"):
                    stats["folds"] = folds
                    stats["intersections"] = crossings
                    stats["initial_intersections"] = initial
                    stats["cost"] += (0.25 if cfg.get("zone") else 0.02) * (folds + crossings)
                if pairs:
                    stats.update(pairs=len(pairs.pairs), seam=len(pairs.seam), plane=cfg["plane"],
                                 folds=folds, intersections=crossings)
                    stats["cost"] += .1 * (folds + crossings)
                adjust_cost(bm, field, stats)
                if method == "Sezioni" and stats["peak"] > 0.045:
                    raise ValueError("Scostamento eccessivo della ricostruzione a sezioni")
                stats.update(method=method, changed=changed, original=topology, output=result_signature,
                             cleanup=cleanup, seconds=round(perf_counter()-started, 3))
                if changed:
                    stats["cost"] += 1 + sum(abs(a-b) for a, b in zip(topology, result_signature))
                return stats

            raw = evaluate()
            raw.update(seed=seed, budget=budget if method == "QuadriFlow" else target, relaxed=False)
            history.append(raw)
            if cfg["steps"]:
                try:
                    relax(bm, tree, cfg, field, pairs)
                    if method == "Flusso organico" or cfg.get("recovery"):
                        folds, crossings, initial = flow.refine_local(bm, closed, cfg.get("zone"))
                    if pairs:
                        folds, crossings = refine_pairs(bm, pairs)
                    refined = evaluate()
                    refined.update(seed=seed, budget=raw["budget"], relaxed=True)
                    history.append(refined)
                    if refined["cost"] < raw["cost"]:
                        raw = refined
                        bm.to_mesh(obj.data)
                except ValueError:
                    pass
            if best is None or raw["cost"] < best["cost"]:
                indices = [mats[tree.find_nearest(f.center)[2]] for f in obj.data.polygons]
                geometry.save(folder / "out.npz", obj.data, np.array(indices, dtype=np.int32))
                best = raw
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
        failures = {h["method"]: h["error"] for h in history if "error" in h}
        raise ValueError(" | ".join(f"{m} · {error}" for m, error in failures.items()))
    (folder / "progress").write_text("Trasferimento attributi")
    field.transfer(folder)
    return dict(best=best, history=history, repair=repairs, proxy=proxy, inverse=list(inverse.to_scale()),
                settings=cfg, controls=field.active)


if __name__ == "__main__":
    folder = Path(sys.argv[-1])
    try:
        report = solve(folder)
    except Exception as exc:
        traceback.print_exc()
        report = dict(error=str(exc))
    (folder / "result.json").write_text(json.dumps(report))

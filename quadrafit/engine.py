# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside a disposable Blender process, with no user scene loaded."""
import json
import math
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import detail
import junctions
import expressions
import profile_fit
import facial
import adaptive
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
    samples = field.samples(np.array([v.co[:] for v in bm.verts]))
    for v, (d, flex) in zip(bm.verts, samples):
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


def correct(bm, pairs, closed, soften):
    """Use one quality gate for all initial grids and every refinement."""
    if not pairs:
        return flow.refine_local(bm, closed, soften)
    before = symmetry.count_folds(bm), len(flow.intersections(bm))
    if before == (0, 0):
        return 0, 0, 0
    best = before
    backup = [v.co.copy() for v in bm.verts]
    try:
        flow.refine_local(bm, closed, False)
        for _ in range(7):
            pairs.sync(bm)
            contacts = flow.intersections(bm)
            after = symmetry.count_folds(bm), len(contacts)
            if sum(after) < sum(best) and after[0] <= before[0] and after[1] <= before[1]:
                best = after
                backup = [v.co.copy() for v in bm.verts]
            if not closed or not contacts or len(contacts) > 64:
                break
            flow.separate_contacts(bm, contacts)
            flow.untangle(bm)
    except ValueError:
        pass
    for v, point in zip(bm.verts, backup):
        v.co = point
    bm.normal_update()
    return *best, before[1]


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


def facial_pass(folder, cfg, field, tree, mats, samples, best):
    """Only commit the replacement after checking the whole joined mesh."""
    if best["folds"] or best["intersections"] or best["output"] != (1,2,0):
        raise ValueError("Serve un guscio chiuso senza fori o incroci")
    head = facial.Head(tree, field.points, cfg)
    with np.load(folder / "out.npz") as data:
        points = data["points"].reshape(-1,3).astype(float)
        faces = data["loops"].reshape(-1,4)
    v, f, labels, counts = facial.apply(points, faces, head)
    if len(f) > len(faces)*1.08:
        raise ValueError("Aumenta il budget del volto")
    mesh = bpy.data.meshes.new("Anelli")
    bm = bmesh.new()
    try:
        mesh.from_pydata(v.tolist(), [], f.tolist())
        mesh.update()
        if mesh.validate() or len(mesh.polygons) != len(labels):
            raise ValueError("Patch non valida")
        bm.from_mesh(mesh)
        if signature(bm) != best["output"]:
            raise ValueError("Raccordo del volto non valido")
        # Pair vertices by exact reflection, without a second cut at the lips.
        mirror = facial.mirror_indices(v)
        vertices = list(bm.verts)
        pairs = symmetry.Pairs.from_indices(vertices, mirror)
        for _ in range(2):
            if flow.untangle(bm) == 0:
                pairs.sync(bm)
                break
            pairs.sync(bm)
        if symmetry.count_folds(bm) or flow.intersections(bm):
            raise ValueError("Piega o incrocio sul volto")
        # Face labels follow construction order. Verify winding-independent
        # correspondence as well as coordinates before accepting the result.
        face_ids = {tuple(sorted(face)) for face in f}
        if any(tuple(sorted(face)) not in face_ids for face in mirror[f]):
            raise ValueError("Flussi non speculari")
        grid = adaptive.Grid(bm, field, pairs)
        after = measure(bm, tree, samples, cfg["target"])
        grid.score(after)
        adjust_cost(bm, field, after)
        if after["rms"] > best["rms"] * 1.15 + .00015:
            raise ValueError("Scostamento globale eccessivo")
        before_tree = BVHTree.FromPolygons(points.tolist(),faces.tolist())
        after_tree = BVHTree.FromBMesh(bm)
        old = face_errors(head,before_tree)
        new = face_errors(head,after_tree)
        errors = {k:[old[k],new[k]] for k in old}
        if any(new[k] > old[k]+.00001 for k in old):
            raise ValueError("Scostamento locale eccessivo")
        bm.to_mesh(mesh)
        indices = [mats[tree.find_nearest(face.center)[2]] for face in mesh.polygons]
        after.update(facial=counts, facial_rms=errors, pairs=len(pairs.pairs), seam=len(pairs.seam))
        if after["peak"] > best["peak"]*1.1 + .001:
            raise ValueError("Scostamento di picco eccessivo")
        geometry.save(folder / "face.npz",mesh,np.array(indices,dtype=np.int32))
        np.save(folder / "bands.npy",labels)
        (folder / "face.npz").replace(folder / "out.npz")
        return dict(best,**after)
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


def finish_rows(folder, cfg, field, tree, samples, best):
    """Refine the winner only. Leave its archive untouched until all checks pass."""
    if (
        cfg["steps"] < 4
        or cfg["sharp"]
        or field.guide
        or best["folds"]
        or best["intersections"]
        or best.get("flow_angle", 0) < 0.05
    ):
        return best
    started = perf_counter()
    mesh = geometry.load(folder / "out.npz")
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.normal_update()
        pairs = None
        if cfg["mirror"] != "NONE":
            axis = "xyz".index(cfg["mirror"])
            vertices = list(bm.verts)
            points = np.array([v.co[:] for v in vertices])
            mirror = facial.mirror_indices(points, axis)
            pairs = symmetry.Pairs.from_indices(vertices, mirror, axis)
        grid = adaptive.Grid(bm, field, pairs)
        protected = np.zeros(len(bm.verts), bool)
        for e in bm.edges:
            if (
                len(e.link_faces) == 2
                and e.link_faces[0].material_index != e.link_faces[1].material_index
            ):
                for v in e.verts:
                    protected[v.index] = True
        if best.get("facial"):
            head = facial.Head(tree, field.points, cfg)
            bands = np.load(folder / "bands.npy", allow_pickle=False)
            protected[grid.faces[bands > 0]] = True
            xyz = grid.points()
            protected |= (
                np.linalg.norm(xyz[:, [0, 2]] - head.nose, axis=1) < 0.28 * head.width
            ) & (xyz[:, 1] < head.limit)
            protected[grid.faces[protected[grid.faces].any(1)]] = True
        steps = min(7, cfg["steps"])
        xyz = grid.fair_positions(protected, steps, pairs)
        if not np.isfinite(xyz).all():
            raise ValueError("Coordinate non valide")
        base=grid.points()
        # Backtrack if the full displacement harms shape, detail or density.
        for strength in (1.,.65):
            for v, p in zip(grid.verts, base + strength * (xyz-base)):
                v.co = p
            if pairs:
                pairs.sync(bm)
            else:
                bm.normal_update()
            if symmetry.count_folds(bm) or flow.intersections(bm):
                continue
            result = measure(bm, tree, samples, cfg["target"])
            grid.score(result)
            adjust_cost(bm, field, result)
            if (
                result["flow_angle"] >= best["flow_angle"]
                or result["flow_p95"] > best["flow_p95"]
                or result["spacing_error"] > best["spacing_error"] + .001
                or result["spacing_p95"] > best["spacing_p95"] + .003
                or result.get("seam_angle", 0) > best.get("seam_angle", 0) + 0.001
                or result["shape"] > best["shape"] + 0.0001
                or result.get("area_error", 0) > best.get("area_error", 0) * 1.02 + 0.001
                or result["rms"] > best["rms"] * 1.005 + 0.000003
                or result["peak"] > best["peak"] * 1.005 + 0.00001
            ):
                continue
            if best.get("facial"):
                errors = face_errors(head, BVHTree.FromBMesh(bm))
                if any(
                    errors[k] > pair[1] + 1e-7 for k, pair in best["facial_rms"].items()
                ):
                    continue
                result["facial_rms"] = {
                    k: [pair[0], errors[k]] for k, pair in best["facial_rms"].items()
                }
            break
        else:
            raise ValueError("Qualità della griglia precedente migliore")
        # No connectivity or face order changes. Preserve material slots and labels.
        mesh.vertices.foreach_set("co", grid.points().astype(np.float32).ravel())
        geometry.save(folder / "rows.npz", mesh)
        (folder / "rows.npz").replace(folder / "out.npz")
        result["fairing"] = dict(
            steps=steps,
            strength=strength,
            seconds=round(perf_counter() - started, 3),
            before={
                k: best[k]
                for k in (
                    "flow_angle",
                    "flow_p95",
                    "spacing_error",
                    "spacing_p95",
                    "seam_angle",
                    "rms",
                    "shape",
                    "area_error",
                )
                if k in best
            },
        )
        return dict(best, **result)
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


def fit_profile(bm, grid, head, bands, mirror, pairs, tree, samples, field, best, current):
    """Trial on the disposable BMesh. Only return coordinates after all checks."""
    surface = BVHTree.FromBMesh(bm)
    protected = bands.copy()
    before = face_errors(head, surface, protected)
    base = grid.points()
    # Try both socket halos. If the extra contacts overconstrain the nose,
    # retain the ring locks but let the unlabelled halo move. Both trials
    # must pass the same independent source tests on both eyes.
    fallback = bands.copy()
    face_errors(head, surface, fallback, protect_negative=False)
    for mask in (protected, fallback):
        for v, point in zip(grid.verts, base):
            v.co = point
        bm.normal_update()
        trial = profile_fit.fit(grid, head, mask, mirror, field)
        if not np.isfinite(trial).all():
            continue
        fixed = np.unique(grid.faces[mask > 0])
        result = check_profile(bm, grid, head, pairs, tree, samples, field,
                               best, current, before, trial, fixed, base[fixed])
        if result is not None:
            return result


def check_profile(bm, grid, head, pairs, tree, samples, field,
                  best, current, before, trial, fixed, original):
    for v, point in zip(grid.verts, trial):
        v.co = point
    pairs.sync(bm)
    if not np.array_equal(original, grid.points()[fixed]):
        return
    if symmetry.count_folds(bm) or flow.intersections(bm):
        return
    errors = face_errors(head, BVHTree.FromBMesh(bm))
    if errors["nose"] >= before["nose"] or any(
        errors[k] > before[k] + 1e-9 for k in before if k != "nose"
    ):
        return
    stats = measure(bm, tree, samples, field.cfg["target"])
    grid.score(stats)
    adjust_cost(bm, field, stats)
    for key in ("rms", "peak", "flow_angle", "flow_p95", "seam_angle",
                "spacing_error", "shape", "area_error"):
        if key in current and stats[key] > current[key] + 1e-8:
            return
    stats["facial_rms"] = {
        k: [pair[0], errors[k]] for k, pair in best["facial_rms"].items()
    }
    stats["profile"] = dict(before=before["nose"], after=errors["nose"])
    return grid.points(), stats


def recover_detail(folder, cfg, field, tree, samples, best):
    """Discard any candidate that degrades the shell or its protected rings."""
    if (best["folds"] or best["intersections"] or best["output"] != (1,2,0)
            or cfg["sharp"] or field.guide or cfg["steps"] < 4):
        return best
    mesh = geometry.load(folder / "out.npz")
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.normal_update()
        pairs = None
        if cfg["mirror"] != "NONE":
            axis = "xyz".index(cfg["mirror"])
            vertices = list(bm.verts)
            mirror = facial.mirror_indices(np.array([v.co[:] for v in vertices]), axis)
            pairs = symmetry.Pairs.from_indices(vertices, mirror, axis)
        grid = adaptive.Grid(bm, field, pairs)
        locked = np.zeros(len(grid.verts), bool)
        if best.get("facial"):
            bands = np.load(folder / "bands.npy", allow_pickle=False)
            locked[grid.faces[bands>0]] = True
            head = facial.Head(tree, field.points, cfg)
            base = grid.points()
            locked |= (np.linalg.norm(base[:,[0,2]]-head.nose,axis=1)<.28*head.width) & (base[:,1]<head.limit)
            locked[grid.faces[locked[grid.faces].any(1)]] = True
        base = grid.points()
        xyz = detail.recover(grid,tree,field.points,locked,pairs)
        xyz = detail.protect_contacts(base,xyz,grid.faces,pairs)
        if not np.isfinite(xyz).all():
            return best
        for strength in (1., .5, .25):
            for v, p in zip(grid.verts, base + strength*(xyz-base)):
                v.co = p
            if pairs:
                pairs.sync(bm)
            else:
                bm.normal_update()
            if symmetry.count_folds(bm) or flow.intersections(bm):
                continue
            result = measure(bm,tree,samples,cfg["target"])
            grid.score(result)
            if (result["rms"] >= best["rms"] or result["peak"] > best["peak"]*1.01
                    or result["shape"] > best["shape"]+.004
                    or result.get("flow_angle",0) > best.get("flow_angle",0)+.18):
                continue
            adjust_cost(bm,field,result)
            saved = grid.points()
            if best.get("facial") and cfg["mirror"] == "x":
                # Nearest faces can change even if the rings are locked.
                errors = face_errors(head, BVHTree.FromBMesh(bm))
                if any(errors[k] > pair[1] + 1e-7
                       for k, pair in best["facial_rms"].items()):
                    continue
                result["facial_rms"] = {
                    k: [pair[0], errors[k]] for k, pair in best["facial_rms"].items()
                }
                try:
                    trial = fit_profile(bm, grid, head, bands, mirror, pairs, tree,
                                        samples, field, best, result)
                    if trial is not None:
                        saved, result = trial
                except (ValueError, RuntimeError, np.linalg.LinAlgError):
                    pass  # Keep the independent snapshot of the accepted detail pass.
            mesh.vertices.foreach_set("co", saved.astype(np.float32).ravel())
            geometry.save(folder/"detail.npz",mesh)
            (folder/"detail.npz").replace(folder/"out.npz")
            result["detail"] = dict(before=best["rms"],strength=strength)
            return dict(best,**result)
        return best
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


def finish_junctions(folder, cfg, field, tree, samples, best):
    """Trial only on the finished, symmetric winner. Commit atomically."""
    if (
        not best.get("facial")
        or cfg["mirror"] != "x"
        or cfg["sharp"]
        or field.guide
        or cfg["steps"] < 4
        or best["folds"]
        or best["intersections"]
    ):
        return best
    started = perf_counter()
    mesh = geometry.load(folder / "out.npz")
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.normal_update()
        bands = np.load(folder / "bands.npy", allow_pickle=False)
        verts = list(bm.verts)
        mirror = facial.mirror_indices(np.array([v.co[:] for v in verts]))
        pairs = symmetry.Pairs.from_indices(verts, mirror)
        grid = adaptive.Grid(bm, field, pairs)
        base = grid.points()
        blocked = np.zeros(len(base), bool)
        for edge in bm.edges:
            if len({f.material_index for f in edge.link_faces}) > 1:
                for v in edge.verts:
                    blocked[v.index] = True
        head = facial.Head(tree, field.points, cfg)
        move = junctions.proposal(grid, bands, mirror, blocked)
        before = junctions.flow_quality(grid, bands)
        dist = junctions.distances(head, BVHTree.FromBMesh(bm))
        current = measure(bm, tree, samples, cfg["target"])
        grid.score(current)
        for strength in (0.045, 0.03, 0.015):
            for v, point in zip(verts, base + strength * move):
                v.co = point
            pairs.sync(bm)
            after = junctions.flow_quality(grid, bands)
            if (after > before + 1.0e-5).any() or after.sum() >= before.sum() - 1.0e-4:
                continue
            surface = BVHTree.FromBMesh(bm)
            now = junctions.distances(head, surface)
            if any(rms > dist[k][0] + 1e-8 or peak > dist[k][1] + 1e-8
                   for k, (rms, peak) in now.items()):
                continue
            if symmetry.count_folds(bm) or flow.intersections(bm):
                continue
            result = measure(bm, tree, samples, cfg["target"])
            grid.score(result)
            if any(
                result[k] > current[k] + 1.0e-8
                for k in ("peak", "flow_angle", "flow_p95", "shape")
            ):
                continue
            # The global bidirectional sample is sparse. Also check every
            # source point around the displaced rings, including both eyes.
            if result["rms"] > current["rms"] * 1.001:
                continue
            adjust_cost(bm, field, result)
            mesh.vertices.foreach_set("co", grid.points().astype(np.float32).ravel())
            # Reject poses that would become invalid on the new grid.
            q = grid.faces
            e = np.array([edge.vertices[:] for edge in mesh.edges])
            p = grid.points()
            keys = np.array(
                [expressions.key_delta(p, e, q, bands, k) for k in (0, 10, 20)]
            )
            expressions.validate(p, e, q, (p[:, 2] + keys).astype(np.float32) - p[:, 2])
            result["junctions"] = dict(
                before=before.tolist(),
                after=after.tolist(),
                strength=strength,
                seconds=perf_counter() - started,
            )
            result["facial_rms"] = {
                k: [best["facial_rms"][k][0], d]
                for k, (d, _) in now.items()
            }
            geometry.save(folder / "junctions.npz", mesh)
            (folder / "junctions.npz").replace(folder / "out.npz")
            return dict(best, **result)
        return best
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


def face_errors(head, surface, protected=None, protect_negative=True):
    return {name: rms for name, (rms, _) in
            junctions.distances(head, surface, protected, protect_negative).items()}


def solve(folder):
    cfg = json.loads((folder / "config.json").read_text())
    try:
        if cfg.get("plane_miss"):
            raise ValueError("Il piano non attraversa la parte")
        return attempt(folder, cfg.copy())
    except (ValueError, RuntimeError) as exc:
        if ((cfg["mirror"] != "NONE" and cfg["method"] != "QUAD") or
                cfg["rebuild"] == "VOLUME" or not cfg.get("safe_open") or not cfg.get("open_input") or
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
    half_signature = None
    original_topology = topology
    fit_tree = tree
    keep_grid = (cfg["method"] == "AUTO" and not proxy
                 and abs(len(source.polygons) / cfg["target"] - 1) <= .05
                 and all(f.loop_total == 4 for f in source.polygons))
    if axis >= 0:
        outline = symmetry.cut(source,axis,cfg["repair"],not topology[2],keep_grid)
        keep_grid = keep_grid and all(f.loop_total == 4 for f in source.polygons)
        half = bmesh.new()
        try:
            half.from_mesh(source)
            fit_tree = BVHTree.FromBMesh(half)
            if not topology[2] and outline[0] and topology[0] == 1:
                half_signature = signature(half)
                # Double the positive side along complete boundary circles (Euler 0).
                # A feature on one side only is intentionally mirrored twice.
                topology = (half_signature[0], 2 * half_signature[1], 0)
        finally:
            half.free()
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
            (axis >= 0 or rebuild or not can_loft or cfg["curvature"])):
        methods += [("Flusso organico", i) for i in range(3 if cfg.get("zone") else 1)]
    if cfg["method"] in {"AUTO", "QUAD"}:
        methods += [("QuadriFlow", i) for i in range(cfg["attempts"])]
    if cfg["method"] in {"AUTO", "CAGE"} or cfg.get("recovery"):
        methods.append(("Gabbia", 0))
    if cfg["method"] == "AUTO" and proxy and target >= 2800 and topology == (1,2,0):
        # A regular field on a closed, simply connected shell usually has
        # far fewer poles than a grid built from a coarse triangulation.
        methods.sort(key=lambda item: item[0] != "QuadriFlow")
    if keep_grid:
        methods.insert(0, ("Anelli originali", 0))
    for index, (method, i) in enumerate(methods, 1):
        if (best and best["method"] in {"Anelli originali", "QuadriFlow"}
                and not best["changed"] and not best["folds"] and not best["intersections"]
                and abs(best["faces"]/target - 1) <= .065 and best["rms"] < .006
                and best["shape"] < .10 and best["poles"]/best["faces"] < .05
                and best.get("flow_angle", 90) < 6 and best.get("seam_angle", 0) < 7):
            break
        # A rebuilt sculpt already has a fitted all-quad shell. Avoid full
        # solver reruns if the requested density and shape checks are met.
        if (proxy and best and best["method"] == "Flusso organico" and not best["changed"]
                and abs(best["faces"]/target - 1) <= 0.12 and best["rms"] < 0.008
                and best["shape"] < 0.20 and not best.get("folds") and not best.get("intersections")):
            break
        if (cfg.get("zone") and best and not best.get("folds") and not best.get("intersections")
                and not best["changed"] and abs(best["faces"]/target - 1) < .12):
            break
        if (method == "Gabbia" and best and abs(best["faces"]/target - 1) < .25
                and not best["changed"] and not best["folds"] and not best["intersections"]):
            continue
        (folder / "progress").write_text(f"Flusso adattivo · {index}/{len(methods)}")
        started = perf_counter()
        trial = source.copy()
        obj.data = trial
        bpy.context.view_layer.update()
        bm = bmesh.new()
        seed = cfg["seed"] + i
        pairs = None
        factor = 2 if axis>=0 else 1
        try:
            if method == "Anelli originali":
                bm.from_mesh(trial)
            elif method == "Flusso organico":
                options = dict(cfg, half=True, mirror="NONE") if axis >= 0 else cfg
                flow.generate(obj, bm, target/factor, fit_tree, options, variant=i)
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
                if half_signature and cfg["strict"] and signature(bm) != half_signature:
                    raise ValueError("Il calcolo ha alterato i contorni o i fori della metà positiva")
                if method == "Flusso organico" and half_signature:
                    # An interior midpoint may have projected exactly onto the cut.
                    for v in bm.verts:
                        if not v.is_boundary and -1e-6 <= v.co[axis] < 1e-6:
                            v.co[axis] = max(1e-6, .15*min(e.calc_length() for e in v.link_edges))
                pairs = symmetry.Pairs(bm,axis,outline)
            cleanup = repair.candidate(bm, cfg["repair"])
            if pairs:
                pairs.sync(bm)
            result_signature = signature(bm, "Risultato non valido dopo il calcolo.")
            if pairs and not topology[2] and result_signature[2]:
                raise ValueError("Bordo inatteso sul volume simmetrico")
            closed = result_signature[0] == 1 and (not result_signature[2] or cfg.get("zone"))
            folds, crossings, initial = correct(bm, pairs, closed, cfg.get("zone"))
            # Score and serialize exactly the same mesh after any repair.
            bm.to_mesh(obj.data)
            changed = result_signature != topology
            if changed and cfg["strict"]:
                raise ValueError(f"Topologia cambiata {topology} → {result_signature}. Prova più quad. Per un capo usa Abiti aperti sulla parte estratta")
            grid = adaptive.Grid(bm, field, pairs)
            def evaluate():
                if method == "Sezioni":
                    loft.validate(bm, tree)
                stats = measure(bm, tree, samples, target)
                stats.update(folds=folds, intersections=crossings, initial_intersections=initial)
                if folds or crossings:
                    stats["cost"] += 10 + .25*(folds+crossings)
                if pairs:
                    if original_topology != topology:
                        stats.update(before_mirror=original_topology)
                    stats.update(pairs=len(pairs.pairs), seam=len(pairs.seam), plane=cfg["plane"])
                grid.score(stats)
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
                    passes = grid.improve(bm, tree, cfg, pairs)
                    folds, crossings, _ = correct(bm, pairs, closed, cfg.get("zone"))
                    refined = evaluate()
                    refined.update(passes=passes, seed=seed, budget=raw["budget"], relaxed=True)
                    if (refined["folds"] > raw["folds"] or refined["intersections"] > raw["intersections"]):
                        refined["rejected_cost"] = refined.pop("cost")
                    history.append(refined)
                    if refined.get("cost", math.inf) < raw["cost"]:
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
    if cfg.get("face_loops") and cfg["mirror"] == "x":
        (folder / "progress").write_text("Verifica anelli occhi e bocca")
        try:
            best = facial_pass(folder,cfg,field,tree,mats,samples,best)
        except (ValueError,RuntimeError) as exc:
            best = dict(best, facial_skip=str(exc))
    (folder / "progress").write_text("Controllo finale dei flussi")
    try:
        best = finish_rows(folder,cfg,field,tree,samples,best)
    except (ValueError,RuntimeError) as exc:
        best = dict(best, fairing_skip=str(exc))
    if proxy and cfg["method"] == "AUTO":
        (folder / "progress").write_text("Adattamento ai dettagli della scultura")
        try:
            best = recover_detail(folder,cfg,field,tree,samples,best)
        except (ValueError,RuntimeError) as exc:
            best = dict(best, detail_skip=str(exc))
    if best.get("facial"):
        try:
            best=finish_junctions(folder,cfg,field,tree,samples,best)
        except (ValueError,RuntimeError) as exc:
            best=dict(best,junctions_skip=str(exc))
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

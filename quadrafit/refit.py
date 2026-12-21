# SPDX-License-Identifier: GPL-3.0-or-later
"""Place the independent TripoSR surface and fit a copy with a pinned perimeter."""

import json

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import parts, rig


def vertex_indices(mesh, selected):
    loops = parts.array(mesh.loops, "vertex_index")
    active = np.repeat(selected, parts.array(mesh.polygons, "loop_total"))
    return np.unique(loops[active])


def activate(context, obj):
    for other in context.selected_objects:
        other.select_set(False)
    obj.hide_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj


def preview(ctx, job, source, selected, title, direction):
    with np.load(job / "result.npz", allow_pickle=False) as data:
        xyz, faces, rgb = data["verts"], data["faces"], data["colors"]
    if (
        xyz.ndim != 2
        or xyz.shape[1] != 3
        or faces.ndim != 2
        or faces.shape[1] != 3
        or rgb.shape != xyz.shape
        or faces.dtype.kind not in "iu"
        or len(faces) == 0
        or faces.min() < 0
        or faces.max() >= len(xyz)
        or len(xyz) < 4
        or len(faces) < 4
        or not np.isfinite(xyz).all()
        or not np.isfinite(rgb).all()
        or np.min(np.ptp(xyz, axis=0)) < 1e-6
    ):
        raise ValueError("Superficie AI vuota o non valida")
    # Images viewed from the back and the two side views of the subject.
    if direction == "BACK":
        xyz[:, :2] *= -1
    elif direction in {"LEFT", "RIGHT"}:
        xyz[:, :2] = xyz[:, [1, 0]] * ([-1, 1] if direction == "LEFT" else [1, -1])
    target = parts.points(source.data)[vertex_indices(source.data, selected)]
    bounds = np.ptp(target, axis=0)
    if np.max(bounds) < 1e-8:
        raise ValueError("Selezione senza estensione")
    bounds = np.maximum(bounds, 0.08 * np.max(bounds))
    center = (target.min(axis=0) + target.max(axis=0)) / 2
    xyz = (xyz - (xyz.min(axis=0) + xyz.max(axis=0)) / 2) * bounds / np.ptp(xyz, axis=0)
    mesh = bpy.data.meshes.new("TripoSR · " + title)
    obj, material = None, None
    try:
        mesh.from_pydata(xyz.tolist(), [], faces.tolist())
        mesh.update()
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
        color = mesh.color_attributes.new("TripoSR", "FLOAT_COLOR", "POINT")
        linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        color.data.foreach_set(
            "color", np.column_stack((linear, np.ones(len(xyz)))).astype(np.float32).ravel()
        )
        material = bpy.data.materials.new("TripoSR · Colore")
        if not material.use_nodes:
            material.use_nodes = True
        nodes = material.node_tree.nodes
        attr = nodes.new("ShaderNodeVertexColor")
        attr.layer_name = color.name
        attr.location = (-360, 220)
        shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
        material.node_tree.links.new(attr.outputs["Color"], shader.inputs["Base Color"])
        mesh.materials.append(material)
        obj = bpy.data.objects.new(mesh.name, mesh)
        ctx.collection.objects.link(obj)
        obj.matrix_world = source.matrix_world.copy()
        obj.location = source.matrix_world @ Vector(center)
        obj.hide_render = True
        obj["qf_ai_target"] = source
        obj["qf_ai_faces"] = np.flatnonzero(selected).astype(np.int32).tolist()
        obj["qf_ai_signature"] = parts.signature(source.data)
        obj["qf_ai_title"] = title
        activate(ctx, obj)
        return obj
    except Exception:
        if obj:
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        if material:
            bpy.data.materials.remove(material)
        raise


def deformed(source, preview, selected, strength, falloff):
    """Match the new surface while keeping seams together and limiting inversions."""
    mesh = source.data
    xyz = parts.points(mesh)
    loops = parts.array(mesh.loops, "vertex_index")
    active = np.repeat(selected, parts.array(mesh.polygons, "loop_total"))
    indices = np.unique(loops[active])
    # Coincident UV duplicates must share a displacement, including at the seam.
    unique, group = np.unique(xyz, axis=0, return_inverse=True)
    group = group.ravel()
    mask = np.zeros(len(unique), bool)
    mask[group[indices]] = True
    mask[group[loops[~active]]] = False
    if not mask.any():
        raise ValueError("Solo contorno selezionato. Includi più file di facce")
    ids = np.flatnonzero(mask)
    pts = unique[ids]
    relative = source.matrix_world.inverted() @ preview.matrix_world
    surface = parts.points(preview.data) @ np.asarray(relative.to_3x3()).T + np.asarray(
        relative.translation
    )
    tree = BVHTree.FromPolygons(surface.tolist(), [p.vertices[:] for p in preview.data.polygons])
    delta = np.zeros_like(unique)
    hit = np.array([tree.find_nearest(Vector(p))[0][:] for p in pts])
    delta[ids] = hit - pts
    # Diffuse normalized displacements on the welded adjacency graph, with
    # zero Dirichlet boundary conditions on the rest of the original mesh.
    edges = group[parts.array(mesh.edges, "vertices", 2)]
    edges = edges[mask[edges].any(axis=1)]
    a, b = np.vstack((edges, edges[:, ::-1])).T
    degree = np.bincount(a, minlength=len(unique)).clip(1)
    dist = np.ones(len(unique), np.float32)
    front = ~mask
    for ring in range(falloff):
        band = np.unique(a[front[b]])
        band = band[~front[band]]
        if not len(band):
            break
        dist[band] = (ring + 1) / (falloff + 1)
        front[band] = True
    delta *= (dist * dist * (3 - 2 * dist))[:, None]
    for _ in range(5):
        sums = np.zeros_like(delta)
        np.add.at(sums, a, delta[b])
        delta[ids] = 0.45 * delta[ids] + 0.55 * sums[ids] / degree[ids, None]
    delta = delta[group] * strength
    if np.max(np.linalg.norm(delta, axis=1)) < 1e-8:
        raise ValueError("Adattamento nullo. Controlla posizione e scala della parte")
    # Reduce individual steps around a flipped/collapsed triangle, never move
    # any point on the fixed side. Keep the UV-split groups in lockstep.
    mesh.calc_loop_triangles()
    tri = parts.array(mesh.loop_triangles, "vertices", 3)
    tri = tri[mask[group[tri]].any(axis=1)]

    def normals(coords):
        u, v, w = coords[tri].transpose(1, 0, 2)
        return np.cross(v - u, w - u)

    # Triangulation checks only one of a quad's diagonals. Also constrain
    # every corner so the other diagonal cannot fold to form a reflex angle.
    lengths = parts.array(mesh.polygons, "loop_total")
    quads = loops[np.repeat((lengths == 4) & selected, lengths)].reshape(-1, 4)

    def turns(coords):
        corners = coords[quads]
        sides = corners - np.roll(corners, 1, axis=1)
        crosses = np.cross(sides, np.roll(sides, -1, axis=1))
        normal = crosses.sum(axis=1)
        normal /= np.maximum(1e-20, np.linalg.norm(normal, axis=1, keepdims=True))
        return np.sum(crosses * normal[:, None], axis=2)

    original_turns = turns(xyz)
    start = normals(xyz)
    area = np.sum(start * start, axis=1)
    for _ in range(32):
        new = xyz + delta
        orientation = np.sum(start * normals(new), axis=1)
        bad = (area > 0) & (orientation < 0.20 * area)
        reflex = ((original_turns > 0) & (turns(new) < 0.28 * original_turns)).any(axis=1)
        if not bad.any() and not reflex.any():
            return new
        reduce = np.zeros(len(unique), bool)
        reduce[group[tri[bad]]] = True
        reduce[group[quads[reflex]]] = True
        # Taper the reduction over neighboring rings to avoid creating a
        # discontinuity one row away when correcting a single bad corner.
        damping = np.ones(len(unique), dtype=np.float32)
        damping[reduce] = 0.5
        for distance in (0.65, 0.8, 0.93):
            reduce[a[reduce[b]]] = True
            damping[reduce] = np.minimum(damping[reduce], distance)
        delta *= damping[group, None]
    raise ValueError("Pieghe locali. Allinea meglio il pezzo AI o riduci l'intensità")


def adapt(context, candidate, strength, falloff):
    source = candidate.get("qf_ai_target")
    if not source or source.name not in context.view_layer.objects or source.mode != "OBJECT":
        raise ValueError("Sorgente non disponibile in Object Mode")
    if parts.signature(source.data) != candidate["qf_ai_signature"]:
        raise ValueError("La mesh è cambiata. Ripeti la ricostruzione dalla selezione")
    selected = np.zeros(len(source.data.polygons), bool)
    selected[list(candidate["qf_ai_faces"])] = True
    if not candidate.data.polygons or abs(source.matrix_world.determinant()) < 1e-15:
        raise ValueError("Superficie o scala non valida")
    if source.data.shape_keys and not source.data.shape_keys.use_relative:
        raise ValueError("Per adattare la copia servono shape key relative")
    new = deformed(source, candidate, selected, strength, falloff)
    out = source.copy()
    out.data = source.data.copy()
    try:
        context.collection.objects.link(out)
        out.name = source.name + " · Revisione"
        if out.data.shape_keys is None:
            out.shape_key_add(name="Basis", from_mix=False)
        key = out.shape_key_add(name="AI · " + candidate["qf_ai_title"], from_mix=False)
        key.data.foreach_set("co", new.astype(np.float32).ravel())
        key.value = 1.0
        out.data.update()
        out["qf_ai_original"] = source
        if out.get("qf_source"):
            out["qf_source"] = source
        out["qf_ai_key"] = key.name
        out["qf_ai_preview"] = candidate
        if "qf_pose_report" in out:
            del out["qf_pose_report"]
        out.hide_render = True
        if out.get("qf_rig") and all(len(p.vertices) == 4 for p in out.data.polygons):
            report = rig.pose_test(context, out)
            out["qf_pose_report"] = json.dumps(report)
        activate(context, out)
        candidate.hide_set(True)
        source.hide_set(True)
    except Exception:
        mesh = out.data
        bpy.data.objects.remove(out, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        raise
    return out

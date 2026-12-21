# SPDX-License-Identifier: GPL-3.0-or-later
"""Face labels from skinning weights or an upright character silhouette."""

import hashlib
import re

import bmesh
import bpy
import numpy as np
from bpy.props import EnumProperty

ATTRIBUTE = "qf_body_part"
NAMES = {"HEAD": "Testa", "BODY": "Busto", "HIPS": "Bacino"}
for code, noun, ending in (
    ("ARM", "Braccio", "o"),
    ("LOWER_ARM", "Avambraccio", "o"),
    ("HAND", "Mano", "a"),
    ("THIGH", "Coscia", "a"),
    ("SHIN", "Gamba", "a"),
    ("FOOT", "Piede", "o"),
):
    NAMES[code + "_L"] = noun + " sinistr" + ending
    NAMES[code + "_R"] = noun + " destr" + ending
IDS = {name: i for i, name in enumerate(NAMES, 1)}
ITEMS = [(key, label, "") for key, label in NAMES.items()] + [
    ("CUSTOM", "Selezione manuale", "Usa le facce in Edit Mode")
]
COLORS = [
    (0.96, 0.6, 0.18),
    (0.07, 0.53, 0.51),
    (0.46, 0.29, 0.72),
    (0.85, 0.21, 0.18),
    (0.21, 0.56, 0.87),
    (0.97, 0.54, 0.25),
    (0.16, 0.76, 0.62),
    (0.83, 0.35, 0.65),
    (0.53, 0.72, 0.24),
    (0.48, 0.58, 0.9),
    (0.96, 0.69, 0.19),
    (0.17, 0.72, 0.86),
    (0.8, 0.3, 0.16),
    (0.61, 0.39, 0.83),
    (0.25, 0.68, 0.37),
]


def array(collection, key, width=1, dtype=np.int32):
    data = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(key, data)
    return data if width == 1 else data.reshape(-1, width)


def points(mesh):
    return array(mesh.vertices, "co", 3, np.float32)


def bone_part(name):
    """Recognize QuadraFit FK, common Rigify deform names and Mixamo groups."""
    name = re.sub(r"^def-|\.\d+$", "", name.lower().split(":")[-1])
    sides = {"left": "L", "right": "R"}
    side = next((letter for key, letter in sides.items() if name.startswith(key)), None)
    if not side and name.endswith((".l", ".r", "_l", "_r")):
        side = name[-1].upper()
        name = name[:-2]
    base = re.sub("left|right|[^a-z]", "", name)
    if base.startswith(("head", "eye", "jaw", "face", "neck")):
        return "HEAD"
    if base in ("pelvis", "hips", "hip"):
        return "HIPS"
    if base.startswith(("chest", "spine", "torso", "shoulder", "clavicle")):
        return "BODY"
    if side:
        for keys, code in [
            (
                ("thumb", "finger", "hand", "palm", "index", "middle", "little", "ring", "pinky"),
                "HAND",
            ),
            (("forearm", "lowerarm"), "LOWER_ARM"),
            (("upperarm", "arm"), "ARM"),
            (("upleg", "thigh", "upperleg"), "THIGH"),
            (("shin", "calf", "leg", "lowerleg"), "SHIN"),
            (("foot", "toe"), "FOOT"),
        ]:
            if base.startswith(keys):
                return code + "_" + side


def weighted_labels(obj):
    lookup = {
        group.index: IDS[code] for group in obj.vertex_groups if (code := bone_part(group.name))
    }
    if len(set(lookup.values())) < 3:
        return None
    mesh = obj.data
    weights = np.zeros((len(mesh.vertices), len(IDS) + 1), np.float32)
    for vertex in mesh.vertices:
        for group in vertex.groups:
            if group.group in lookup:
                weights[vertex.index, lookup[group.group]] += group.weight
    starts = array(mesh.polygons, "loop_start")
    ids = array(mesh.loops, "vertex_index")
    winners = np.zeros(len(starts), np.int32)
    high = np.zeros(len(starts), np.float32)
    for part in set(lookup.values()):
        score = np.add.reduceat(weights[ids, part], starts)
        better = score > high
        winners[better] = part
        high[better] = score[better]
    return winners if np.count_nonzero(winners) > 0.6 * len(starts) else None


def silhouette(mesh):
    """Approximate limb axes independently on each side in local X/Z."""
    pts = points(mesh)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = hi - lo
    fail = "Usa un bipede in posa A o T con Z in alto, oppure seleziona le facce a mano"
    if span[2] <= 0 or not 0.42 < span[0] / span[2] < 1.55 or span[1] / span[2] > 0.75:
        raise ValueError(fail)
    p = (pts - lo) / span[2]
    feet = p[p[:, 2] < 0.15, 0]
    axis = float((feet.min() + feet.max()) * 0.5)
    p[:, 0] -= axis
    x, z = p[:, 0], p[:, 2]
    head = abs(x[z > 0.92])
    chin = float(np.clip(1 - 2.32 * np.quantile(head, 0.98), 0.66, 0.89))
    centre = z[abs(x) < 0.005]
    if not len(centre) or centre.min() < 0.085 or centre.min() > 0.62:
        raise ValueError(fail)
    crotch = float(centre.min())
    hip = crotch + 0.1 * (chin - crotch)
    armpit = chin - 0.22 * (chin - crotch)
    starts = array(mesh.polygons, "loop_start")
    loops = array(mesh.loops, "vertex_index")
    faces = np.add.reduceat(p[loops], starts, axis=0) / array(mesh.polygons, "loop_total")[:, None]
    u, v = faces[:, 0], faces[:, 2]
    labels = np.where(v >= chin, IDS["HEAD"], np.where(v < hip + 0.09, IDS["HIPS"], IDS["BODY"]))
    for s, side in ((1, "_L"), (-1, "_R")):
        dx = x * s
        reach = float(dx.max())
        hand = z[dx > 0.92 * reach]
        if reach < 0.18 or not len(hand):
            raise ValueError(fail)
        end = float(np.quantile(hand, 0.10))
        shin = dx[(z < hip * 0.77) & (z > 0.08) & (dx > 0)]
        if not len(shin):
            raise ValueError(fail)
        width = min(float(np.quantile(shin, 0.98)) * 1.12, reach * 0.59)
        root = np.array([width * 0.82, armpit])
        tip = np.array([reach * 0.98, end])
        direction = tip - root
        q = np.column_stack((u * s, v)) - root
        along = (q @ direction) / max(direction @ direction, 1e-8)
        distance = abs(q[:, 0] * direction[1] - q[:, 1] * direction[0]) / max(
            np.linalg.norm(direction), 1e-6
        )
        lateral = u * s
        arm = (
            (along > 0)
            & (lateral > width * np.clip(0.9 - 0.55 * (v - armpit), 0.76, 1.08))
            & ((distance < width * 0.57) | (lateral > 1.16 * width))
        )
        leg = (v < hip) & (lateral >= 0) & ~arm
        labels[leg] = IDS["THIGH" + side]
        labels[leg & (v < hip * 0.55)] = IDS["SHIN" + side]
        labels[leg & (v < hip * 0.18)] = IDS["FOOT" + side]
        labels[arm] = IDS["ARM" + side]
        labels[arm & (along > 0.41)] = IDS["LOWER_ARM" + side]
        labels[arm & (along > 0.72)] = IDS["HAND" + side]
    return labels.astype(np.int32)


def analyze(obj):
    mesh = obj.data
    if not mesh.polygons or mesh.users > 1 or not mesh.is_editable:
        raise ValueError("Scegli una mesh modificabile con facce e un solo utente")
    labels = weighted_labels(obj)
    method = "Pesi del rig"
    if labels is None:
        labels, method = silhouette(mesh), "Stima dalla forma"
    elif not labels.all():
        try:
            fallback = silhouette(mesh)
            labels[labels == 0] = fallback[labels == 0]
            method += " e forma"
        except ValueError:
            raise ValueError("Alcune facce sono senza pesi. Correggi i gruppi o seleziona a mano")
    attr = mesh.attributes.get(ATTRIBUTE)
    if attr and (attr.domain != "FACE" or attr.data_type != "INT"):
        raise ValueError("Attributo qf_body_part incompatibile")
    attr = attr or mesh.attributes.new(ATTRIBUTE, "INT", "FACE")
    attr.data.foreach_set("value", labels)
    mesh.update()
    obj["qf_segments"] = method
    return labels


def labels_of(obj):
    attr = obj.data.attributes.get(ATTRIBUTE)
    if not attr or attr.domain != "FACE" or attr.data_type != "INT":
        raise ValueError("Prima premi Individua parti")
    return array(attr.data, "value")


def choose(obj, part):
    if part == "CUSTOM":
        if obj.mode == "EDIT":
            obj.update_from_editmode()
        selected = array(obj.data.polygons, "select", dtype=np.bool_)
    else:
        selected = labels_of(obj) == IDS[part]
    if not selected.any():
        raise ValueError("Parte vuota. Seleziona le facce in Edit Mode")
    return selected


def signature(mesh):
    digest = hashlib.sha256()
    for data in (
        points(mesh),
        array(mesh.loops, "vertex_index"),
        array(mesh.polygons, "loop_total"),
    ):
        digest.update(data)
    return digest.hexdigest()


def split_selection(piece, subset=None):
    """Translate picked faces of a static copy back to their full character."""
    source = piece.get("qf_segment_source")
    if (
        not source
        or source.mode != "OBJECT"
        or signature(source.data) != piece.get("qf_segment_signature")
        or signature(piece.data) != piece.get("qf_piece_signature")
    ):
        raise ValueError("Geometria modificata. Ripeti Dividi copie sulla sorgente")
    indices = np.asarray(piece["qf_segment_faces"], dtype=np.int32)
    selected = np.zeros(len(source.data.polygons), bool)
    selected[indices if subset is None else indices[subset]] = True
    return source, selected


def hide_pieces(context, source):
    for obj in context.view_layer.objects:
        if obj.get("qf_segment_source") == source:
            obj.hide_set(True)


def separate(context, obj, labels):
    """Materialize labeled faces as independent, static and UV-preserving meshes."""
    source = obj.data
    xyz = points(source)
    vertex = array(source.loops, "vertex_index")
    lengths = array(source.polygons, "loop_total")
    mats = array(source.polygons, "material_index")
    mask = np.repeat(labels, lengths)
    uv = source.uv_layers.active
    coords = array(uv.uv, "vector", 2, np.float32) if uv else None
    if np.any((labels < 1) | (labels > len(IDS))):
        raise ValueError("Facce senza parte. Ripeti Individua parti")
    identity = signature(source)
    collection = bpy.data.collections.new("QuadraFit · " + obj.name)
    context.scene.collection.children.link(collection)
    pieces = []
    try:
        for i, label in enumerate(NAMES.values(), 1):
            take = labels == i
            if not take.any():
                continue
            use = mask == i
            verts, inverse = np.unique(vertex[use], return_inverse=True)
            data = bpy.data.meshes.new(label)
            piece = bpy.data.objects.new(label, data)
            collection.objects.link(piece)
            pieces.append(piece)
            piece["qf_segment_source"] = obj
            piece.color = (*COLORS[i - 1], 1.0)
            piece.hide_render = True
            data.vertices.add(len(verts))
            data.vertices.foreach_set("co", xyz[verts].ravel())
            data.loops.add(len(inverse))
            data.loops.foreach_set("vertex_index", inverse.astype(np.int32))
            data.polygons.add(int(take.sum()))
            starts = np.cumsum(lengths[take], dtype=np.int32) - lengths[take]
            data.polygons.foreach_set("loop_start", starts)
            for slot in obj.material_slots:
                data.materials.append(slot.material)
            data.polygons.foreach_set("material_index", mats[take])
            data.polygons.foreach_set(
                "use_smooth", array(source.polygons, "use_smooth", dtype=np.bool_)[take]
            )
            data.update(calc_edges=True)
            if uv:
                dest = data.uv_layers.new(name=uv.name)
                dest.uv.foreach_set("vector", coords[use].ravel())
            piece["qf_segment_signature"] = identity
            piece["qf_piece_signature"] = signature(data)
            piece["qf_segment_faces"] = np.flatnonzero(take).tolist()
            piece.matrix_world = obj.matrix_world.copy()
    except Exception:
        for piece in pieces:
            data = piece.data
            bpy.data.objects.remove(piece, do_unlink=True)
            bpy.data.meshes.remove(data)
        bpy.data.collections.remove(collection)
        raise
    return pieces


class OBJECT_OT_qf_parts(bpy.types.Operator):
    bl_idname = "object.qf_parts"
    bl_label = "Gestisci parti anatomiche"
    bl_options = {"UNDO"}
    action: EnumProperty(
        items=[
            ("DETECT", "Individua parti", ""),
            ("SPLIT", "Dividi copie", ""),
            ("SELECT", "Seleziona facce", ""),
            ("ASSIGN", "Assegna facce", ""),
        ]
    )

    @classmethod
    def poll(cls, ctx):
        return bool(
            ctx.object and ctx.object.type == "MESH" and ctx.mode in {"OBJECT", "EDIT_MESH"}
        )

    def execute(self, ctx):
        obj = ctx.object
        cfg = ctx.scene.qf_ai
        try:
            if self.action == "ASSIGN":
                if obj.mode != "EDIT" or cfg.part == "CUSTOM" or obj.data.users > 1:
                    raise ValueError("Scegli una parte anatomica per le facce selezionate")
                bm = bmesh.from_edit_mesh(obj.data)
                layer = bm.faces.layers.int.get(ATTRIBUTE)
                if layer is None or not any(f.select for f in bm.faces):
                    raise ValueError("Seleziona facce dopo aver individuato le parti")
                for f in bm.faces:
                    if f.select:
                        f[layer] = IDS[cfg.part]
                bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
                return {"FINISHED"}
            if obj.mode != "OBJECT":
                raise ValueError("Torna in Object Mode")
            if self.action == "DETECT":
                labels = analyze(obj)
                self.report({"INFO"}, f"{obj['qf_segments']} · {len(np.unique(labels))} parti")
            elif self.action == "SELECT":
                selected = choose(obj, cfg.part)
                for other in ctx.selected_objects:
                    other.select_set(False)
                obj.select_set(True)
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_mode(type="FACE")
                bpy.ops.mesh.select_all(action="DESELECT")
                bm = bmesh.from_edit_mesh(obj.data)
                bm.faces.index_update()
                for f in bm.faces:
                    if selected[f.index] and not f.hide:
                        f.select_set(True)
                bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
            else:
                pieces = separate(ctx, obj, labels_of(obj))
                for other in ctx.selected_objects:
                    other.select_set(False)
                obj.hide_set(True)
                ctx.view_layer.update()
                ctx.view_layer.objects.active = pieces[0]
                pieces[0].select_set(True)
                self.report(
                    {"INFO"}, f"{len(pieces)} copie statiche. Sorgente nascosta solo nella vista"
                )
            return {"FINISHED"}
        except (ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


classes = (OBJECT_OT_qf_parts,)

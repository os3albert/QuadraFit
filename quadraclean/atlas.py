# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake original base colour onto an independent UV atlas, without Cycles."""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from bpy.props import BoolProperty, PointerProperty, IntProperty, EnumProperty
from .surface import positions, read


def reference(obj):
    seen = set()
    while obj and obj not in seen:
        seen.add(obj)
        src = (
            obj.get("qc_texture_ref")
            or obj.get("qf_source")
            or obj.get("qc_source")
            or obj.get("qz_source")
        )
        if not src or not isinstance(src, bpy.types.Object):
            break
        obj = src
    return obj


def world(obj, mesh):
    m = np.asarray(obj.matrix_world)
    return positions(mesh) @ m[:3, :3].T + m[:3, 3]


def unwrap(mesh, size):
    """Blender can report FINISHED with islands outside the tile if padding is infeasible."""
    for method, margin in (("FRACTION", 3 / size), ("SCALED", 0.002), ("FRACTION", 0.0006)):
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            bpy.ops.mesh.reveal()
            bpy.ops.mesh.select_all(action="SELECT")
            ok = bpy.ops.uv.smart_project(
                angle_limit=0.90, island_margin=margin, margin_method=method, scale_to_bounds=False
            )
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
        coords = read(mesh.uv_layers.active.uv, "vector", 2, np.float32)
        if (
            ok == {"FINISHED"}
            and np.isfinite(coords).all()
            and coords.min() >= -1e-6
            and coords.max() <= 1.000001
            and np.min(np.ptp(coords, axis=0)) > 1e-7
        ):
            return
    raise ValueError("Isole UV fuori dall'immagine. Aumenta la risoluzione o separa la parte")


def pixels(mesh, xyz, size):
    """Chunked triangle scan conversion. Coordinates are sampled at pixel centres."""
    mesh.calc_loop_triangles()
    faces = read(mesh.loop_triangles, "vertices", 3)
    uv = read(mesh.uv_layers.active.uv, "vector", 2, np.float32)[
        read(mesh.loop_triangles, "loops", 3)
    ]
    uv = uv.astype(float) * size - 0.5
    lo = np.ceil(uv.min(1)).astype(int).clip(0, size)
    hi = np.floor(uv.max(1)).astype(int).clip(-1, size - 1)
    width, height = (hi - lo + 1).clip(0).T
    ends = (width * height).cumsum()
    for start in range(0, int(ends[-1]), 131072):
        index = np.arange(start, min(start + 131072, ends[-1]))
        tri = np.searchsorted(ends, index, side="right")
        pos = index - ends[tri] + width[tri] * height[tri]
        x = lo[tri, 0] + pos % width[tri]
        y = lo[tri, 1] + pos // width[tri]
        a, b, c = uv[tri].transpose(1, 0, 2)
        d = np.stack((x, y), axis=1) - a
        e, f = b - a, c - a

        def cross(p, q):
            return p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]

        area = cross(e, f)
        area[abs(area) < 1e-14] = np.nan
        u, v = cross(d, f) / area, cross(e, d) / area
        inside = (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1.0000001)
        if inside.any():
            a, b, c = xyz[faces[tri[inside]]].transpose(1, 0, 2)
            yield (y * size + x)[inside], a + (b - a) * u[inside, None] + (c - a) * v[inside, None]


def sample(data, uv, extension="REPEAT", interpolation="Linear"):
    """Apply the image node's border mode to each tap, including the half-pixel rim."""
    h, w = data.shape[:2]
    if interpolation == "Cubic":
        # Uniform cubic B-spline. Each tap addresses the *original* image,
        # including taps up to two texels beyond a UV island's image edge.
        xy = uv * (w, h) - 0.5
        origin = np.floor(xy).astype(int)
        t = xy - origin
        u = 1.0 - t
        weights = (u**3, 4 - 6*t*t + 3*t**3, 4 - 6*u*u + 3*u**3, t**3)
        col, row = origin.T
        def address(i, size):
            if extension == "REPEAT":
                return i % size
            if extension == "MIRROR":
                m = i % (2 * size)
                return np.minimum(m, 2 * size - 1 - m)
            return i.clip(0, size - 1)

        columns = [address(col + dx, w) for dx in range(-1, 3)]
        result = np.zeros((len(uv), data.shape[2]), dtype=float)
        for j, wy in enumerate(weights):
            y = row + j - 1
            iy = address(y, h)
            for i, wx in enumerate(weights):
                weight = wx[:, 0] * wy[:, 1]
                if extension == "CLIP":
                    x = col + i - 1
                    weight *= (x >= 0) & (x < w) & (y >= 0) & (y < h)
                result += data[iy, columns[i]] * weight[:, None]
        return result / 36.0

    if extension == "MIRROR":
        uv = 1 - np.abs(uv % 2 - 1)
    if extension in {"EXTEND", "MIRROR"}:
        uv = np.clip(uv, 0, 1)

    def fetch(x, y):
        if extension == "REPEAT":
            return data[y % h, x % w]
        color = data[y.clip(0, h - 1), x.clip(0, w - 1)]
        if extension == "CLIP":
            color[(x < 0) | (x >= w) | (y < 0) | (y >= h)] = 0
        return color

    xy = uv * (w, h)
    if interpolation == "Closest":
        return fetch(*np.floor(xy).astype(int).T)
    x, y = (xy - 0.5).T
    a, b = np.floor(x).astype(int), np.floor(y).astype(int)
    s, t = (x - a)[:, None], (y - b)[:, None]
    return (1 - t) * ((1 - s) * fetch(a, b) + s * fetch(a + 1, b)) + t * (
        (1 - s) * fetch(a, b + 1) + s * fetch(a + 1, b + 1)
    )


def upstream(socket):
    """Walk through reroutes only, preserving the actual source socket."""
    seen = set()
    while socket.is_linked:
        link = socket.links[0]
        node = link.from_node
        if link.is_muted or not link.is_valid or node in seen or node.mute:
            raise ValueError("Collegamento disattivato, ciclico o non valido")
        if node.type != "REROUTE":
            return link
        seen.add(node)
        socket = node.inputs[0]
    if seen:
        raise ValueError("Nodo di reindirizzamento scollegato")
    return None


def surface_shader(mat):
    """Resolve the live surface, ignoring unused nodes and following reroutes."""
    tree = mat.node_tree if mat and mat.use_nodes else None
    if not tree:
        return None
    engine = bpy.context.scene.render.engine
    target = "CYCLES" if engine == "CYCLES" else "EEVEE" if engine.startswith("BLENDER_EEVEE") else "ALL"
    output = tree.get_output_node(target)
    if not output:
        return None
    socket = output.inputs["Surface"]
    link = upstream(socket)
    if link and link.from_node.type == "BSDF_PRINCIPLED":
        return link.from_node
    return None


def sources(obj, mesh, materials):
    # The UV editor and the renderer may use different layers. Each shader
    # can override the render default, even when they share an image.
    layers = mesh.uv_layers
    default = next((layer for layer in layers if layer.active_render), layers.active)
    if default is None:
        raise ValueError("La sorgente valutata non ha coordinate UV")
    cache = {}
    result = {}
    for i in np.unique(materials):
        mat = obj.material_slots[i].material if i < len(obj.material_slots) else None
        shader = surface_shader(mat)
        if not shader:
            raise ValueError("Collega Principled BSDF alla superficie dell’uscita attiva")
        socket = shader.inputs["Base Color"]
        color = upstream(socket)
        node = color.from_node if color else None
        if node is None:
            result[i] = np.array(socket.default_value[:3], np.float32) ** (1 / 2.2)
            continue
        if (node.type != "TEX_IMAGE" or color.from_socket != node.outputs["Color"]
                or not node.image or node.image.source == "TILED"):
            raise ValueError("Collega una texture immagine direttamente al colore di base")
        layer = default
        link = upstream(node.inputs["Vector"])
        if link:
            if link.from_socket.name != "UV" or link.from_node.type not in {"UVMAP", "TEX_COORD"}:
                raise ValueError("Usa UV dirette senza nodi di trasformazione")
            if link.from_node.type == "UVMAP":
                uv_node = link.from_node
                if uv_node.from_instancer:
                    raise ValueError("Le UV dell’istanza non sono disponibili sulla mesh")
                if uv_node.uv_map:
                    layer = layers.get(uv_node.uv_map)
                    if layer is None:
                        raise ValueError("Mappa UV mancante · " + uv_node.uv_map)
        image = node.image
        if image not in cache:
            w, h = image.size
            if not w or not h or image.channels != 4:
                raise ValueError("Immagine colore non disponibile")
            data = np.empty(w * h * 4, np.float32)
            image.pixels.foreach_get(data)
            data = data.reshape(h, w, 4)[:, :, :3]
            if image.is_float:
                data = np.where(
                    data <= 0.0031308,
                    12.92 * data,
                    1.055 * np.maximum(data, 0) ** (1 / 2.4) - 0.055,
                )
            cache[image] = data
        # Sampler settings belong to the node, even for shared image data.
        result[i] = (cache[image], node.extension, node.interpolation, layer.name)
    if not cache:
        raise ValueError("Seleziona l'originale con texture a colori")
    return result


def bake(obj, mesh, target, size):
    mesh.calc_loop_triangles()
    vertices = world(obj, mesh)
    tris = read(mesh.loop_triangles, "vertices", 3)
    corners = read(mesh.loop_triangles, "loops", 3)
    materials = read(mesh.loop_triangles, "material_index")
    images = sources(obj, mesh, materials)
    # Each polygon owns its corners. Assemble one per-loop buffer instead
    # of retaining an entire UV array for every material.
    tex = np.zeros((len(mesh.loops), 2), np.float32)
    maps = {}
    for slot, src in images.items():
        if isinstance(src, tuple):
            maps.setdefault(src[3], []).append(slot)
    for name, slots in maps.items():
        uv = read(mesh.uv_layers[name].uv, "vector", 2, np.float32)
        ids = corners[np.isin(materials, slots)]
        tex[ids] = uv[ids]
    tree = BVHTree.FromPolygons(vertices.tolist(), tris.tolist(), all_triangles=True)
    scale = np.linalg.norm(np.ptp(vertices, axis=0))
    rgba = np.zeros((size * size, 4), np.float32)
    far = 0
    total = 0
    for ids, points in pixels(target.data, world(target, target.data), size):
        hits = [tree.find_nearest(p) for p in points]
        if any(hit[0] is None for hit in hits):
            raise ValueError("Sorgente senza triangoli validi")
        t = np.array([hit[2] for hit in hits])
        pts = np.asarray([hit[0][:] for hit in hits])
        far += sum(hit[3] > 0.03 * scale for hit in hits)
        total += len(ids)
        if total > 10000 and far > total * 0.75:
            raise ValueError("Allinea la sorgente al modello prima del trasferimento")
        a, b, c = vertices[tris[t]].transpose(1, 0, 2)
        e, f, d = b - a, c - a, pts - a
        n = np.cross(e, f)

        def weight(v):
            return (np.sum(n * v, axis=1) / np.maximum(np.sum(n * n, axis=1), 1e-30)).clip(0, 1)[
                :, None
            ]

        u, v = weight(np.cross(d, f)), weight(np.cross(e, d))
        a, b, c = tex[corners[t]].transpose(1, 0, 2)
        uv = a + (b - a) * u + (c - a) * v
        for material in np.unique(materials[t]):
            use = materials[t] == material
            source = images[material]
            if isinstance(source, tuple):
                data, extension, interpolation, _ = source
                rgba[ids[use], :3] = sample(data, uv[use], extension, interpolation)
            else:
                rgba[ids[use], :3] = source
        rgba[ids, 3] = 1
    if not total:
        raise ValueError("Atlante UV vuoto. Aumenta la risoluzione o riduci le isole")
    if far > 0.25 * total:
        raise ValueError("Controlla scala, posa e allineamento della sorgente")
    # Dilate the atlas gutter only. Never blur valid texels across islands.
    buf = rgba.reshape(size, size, 4)
    for _ in range(8):
        mask = buf[:, :, 3].copy() > 0
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            dst = buf[max(0, dy) : size + dy, max(0, dx) : size + dx]
            src = buf[max(0, -dy) : size - dy, max(0, -dx) : size - dx]
            take = (dst[:, :, 3] == 0) & mask[max(0, -dy) : size - dy, max(0, -dx) : size - dx]
            dst[take] = src[take]
    rgba[:, 3] = 1
    return rgba, far / total


class Settings:
    reference: PointerProperty(
        name="Originale",
        type=bpy.types.Object,
        poll=lambda self, o: o.type == "MESH",
        description="Mesh allineata con UV e texture originali. Se vuoto usa la sorgente di QuadraFit",
    )
    resolution: EnumProperty(
        name="Texture", items=[(str(x), f"{x} px", "") for x in (512, 1024, 2048)], default="1024"
    )
    voxels: IntProperty(name="Voxel sul lato lungo", default=224, min=48, max=384)


def draw(layout, obj, cfg, operator):
    box = layout.box()
    box.label(text="Texture · colore di base", icon="IMAGE_DATA")
    box.prop(cfg, "resolution")
    box.prop(cfg, "reference")
    box.operator(operator, text="Ripristina texture").voxel = False
    box.prop(cfg, "voxels")
    box.operator(operator, text="Voxel + texture su copia").voxel = True
    if obj.get("qc_atlas"):
        box.label(text=f"Colore incorporato · {obj['qc_atlas']} px")


class Bake:
    bl_label = "Ripristina texture"
    bl_description = "Crea una copia statica con nuove UV e colore base dall'originale allineato"
    bl_options = {"UNDO", "BLOCKING"}
    voxel: BoolProperty(default=False, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == "OBJECT" and ctx.object and ctx.object.type == "MESH"

    def execute(self, ctx):
        from . import activate, hide_wires

        orig = ctx.object
        cfg = getattr(ctx.scene, self.settings)
        src = orig if self.voxel else (cfg.reference or reference(orig))
        if src == orig and not self.voxel:
            self.report({"ERROR"}, "Scegli in Originale una mesh distinta con UV e texture integre")
            return {"CANCELLED"}
        if not src or src.type != "MESH" or not src.data.uv_layers.active:
            self.report(
                {"ERROR"}, "Serve l’originale con UV. Reimporta il GLB nella stessa posizione"
            )
            return {"CANCELLED"}
        deps = ctx.evaluated_depsgraph_get()
        selected = list(ctx.selected_objects)
        mesh = out = image = mat = None
        size = int(cfg.resolution)
        try:
            mesh = bpy.data.meshes.new_from_object(orig.evaluated_get(deps), depsgraph=deps)
            out = bpy.data.objects.new(orig.name + " · Colore", mesh)
            ctx.collection.objects.link(out)
            out.matrix_world = orig.matrix_world.copy()
            activate(ctx, out)
            if self.voxel:
                extent = np.ptp(positions(mesh), axis=0).max()
                mesh.remesh_voxel_size = extent / cfg.voxels
                mesh.use_remesh_preserve_attributes = False
                if bpy.ops.object.voxel_remesh() != {"FINISHED"}:
                    raise ValueError("Voxel Remesh non completato")
                mesh = out.data
                mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
            if not mesh.polygons:
                raise ValueError("Il remesh è vuoto")
            while mesh.uv_layers:
                mesh.uv_layers.remove(mesh.uv_layers[0])
            mesh.uv_layers.new(name="QC_Atlas")
            unwrap(mesh, size)
            ref = src.evaluated_get(ctx.evaluated_depsgraph_get())
            data, far = bake(ref, ref.data, out, size)
            image = bpy.data.images.new("QC · Colore", size, size, alpha=False)
            image.colorspace_settings.name = "sRGB"
            image.pixels.foreach_set(data.ravel())
            image.update()
            image.pack()
            mat = bpy.data.materials.new("QC · Colore")
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            tex = nodes.new("ShaderNodeTexImage")
            tex.image = image
            tex.location = (-600, 200)
            nodes.active = tex
            shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
            mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
            mesh.materials.clear()
            mesh.materials.append(mat)
            mesh.polygons.foreach_set("material_index", np.zeros(len(mesh.polygons), np.int32))
            mesh.update()
            out.hide_render = True
            out["qc_source"] = orig
            out["qc_texture_ref"] = src
            out["qc_atlas"] = size
            out["qc_distance_warning"] = far
            out.show_wire = False
            orig.hide_set(True)
            hide_wires(ctx)
            if (
                ctx.space_data
                and ctx.space_data.type == "VIEW_3D"
                and ctx.space_data.shading.type == "SOLID"
            ):
                ctx.space_data.shading.color_type = "TEXTURE"
            self.report(
                {"WARNING"} if far > 0.01 else {"INFO"},
                f"Colore {size} px · Campioni lontani {far:.1%}",
            )
            return {"FINISHED"}
        except Exception as exc:
            if out and out.mode == "EDIT":
                bpy.ops.object.mode_set(mode="OBJECT")
            if out:
                bpy.data.objects.remove(out, do_unlink=True)
            if mesh:
                bpy.data.meshes.remove(mesh)
            if mat:
                bpy.data.materials.remove(mat)
            if image:
                bpy.data.images.remove(image)
            orig.hide_set(False)
            for item in selected:
                item.select_set(True)
            ctx.view_layer.objects.active = orig
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

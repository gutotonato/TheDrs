r"""Build the AAA Forte do Golf 3D scene combining:
  - Mapa reconstruído.blend (high-res terrain relief, pools, retaining walls, nav boundary)
  - FDG_NOVO.blend exact surveyed road/walkway network & building anchors (via Procrustes fit)
  - Faithful Forte do Golf architectural landmarks from the 14 real photos & aerial references

Run inside Blender:
  blender --background --factory-startup "C:\Users\gusta\Downloads\Mapa reconstruído.blend" \
    --python Tools/build_fortedogolf_aaa.py -- Assets/Resources/TheDrs/Maps/reconstruido.json Builds/ForteDoGolf_AAA.blend
"""
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
import mathutils

ANCHOR_BLENDER = (0.0, 0.0, 20.0)
FDG_DATA_PATH = Path(r"C:\Users\gusta\.gemini\antigravity\brain\07189de6-920f-45cb-ab59-8ff54a45e909\scratch\fdg_novo_data.json")
FDG_XFORM_PATH = Path(r"C:\Users\gusta\.gemini\antigravity\brain\07189de6-920f-45cb-ab59-8ff54a45e909\scratch\fdg_xform.json")
CLEAN_TOWER_BLEND = Path(r"C:\Users\gusta\.gemini\antigravity\brain\07189de6-920f-45cb-ab59-8ff54a45e909\scratch\models\ForteDoGolfTower_Clean.blend")

# Surface enum in SandboxMatchView.cs:
# 0=Wall, 1=Floor, 2=Wood, 3=Metal, 4=Bricks, 5=Tiles, 6=Terrain, 7=Water, 8=Glass, 9=Emissive,
# 10=PedraPortuguesa, 11=Intertravado, 12=Bark, 13=PalmBark, 14=Leaf, 15=SkateConcrete, 16=Soil, 17=FenceMesh
SURFACE_TEXTURES = {
    0: "ConcreteWall.jpg",
    1: "PisoPlaca.png",
    2: "Wood.jpg",
    3: "Metal.jpg",
    4: "Bricks.jpg",
    5: "Tiles.jpg",
    6: "Gramado.png",
    10: "PedraPortuguesa.png",
    11: "Intertravado.png",
    12: "Casca.png",
    13: "CascaPalmeira.png",
    14: "Sebe.png",
    15: "ConcretoLiso.png",
    16: "Terra.png",
    17: "Alambrado.png",
}

MATERIAL_SPEC = {
    # Terrain & Roads (photo-referenced to IMG_3519 / IMG_3520!)
    "Via":                (11, (212, 214, 212)),  # Interlocking grey concrete pavers (Alameda)
    "Meio Fio":           (15, (218, 216, 208)),  # Crisp concrete curb border
    "Faixa Amarela":      ( 1, (240, 200,  64)),  # Yellow road lane markings
    "Piso":               (10, (244, 240, 232)),  # Cream/white pedra portuguesa walkways
    "Piso Areia":         (10, (232, 210, 176)),  # Warm sandstone/tan mosaic promenade
    "Piso Placa":         ( 1, (238, 232, 222)),  # Large beige stone lobby slabs
    "Deck":               ( 2, (176, 126,  84)),  # Rich warm timber wood deck
    "Borda piscina":      ( 1, (236, 230, 214)),  # Cream sandstone pool coping
    "Piscina":            ( 7, ( 38, 168, 228)),  # Vibrant turquoise mosaic pool water
    "Lago":               ( 7, ( 42, 138, 126)),  # Clear emerald koi pond & stream water
    "Quadra verde":       (15, ( 76, 140,  94)),  # Sage-green tennis/sports apron
    "Quadra azul":        (15, ( 68,  98, 128)),  # Slate-blue inner tennis court
    "Quadra terracota":   (15, (192,  86,  66)),  # Terracotta sports court
    "Grama Society":      ( 6, ( 52, 146,  72)),  # Lush synthetic soccer turf
    "Marcação":           (15, (248, 248, 244)),  # Crisp white court/field lines
    "Concreto Skate":     (15, (232, 228, 220)),  # Smooth weathered skate bowl concrete
    "Borracha Parque":    (15, ( 74,  88,  92)),  # Playground rubber safety pad
    "Terra":              (16, (224, 200, 182)),  # Brazilian red-brown garden soil
    "Alambrado":          (17, ( 54,  66,  60)),  # Real see-through chain-link court fence mesh
    # Nature
    "Grama 1":            ( 6, (182, 214, 152)),
    "Grama 2":            ( 6, (194, 224, 162)),
    "Grama 3":            ( 6, (206, 232, 170)),
    "Grama 4":            ( 6, (170, 204, 142)),
    "Mata 1":             ( 6, (132, 176, 114)),
    "Mata 2":             ( 6, (118, 162, 102)),
    "Mata 3":             ( 6, (108, 150,  94)),
    "Terrapleno":         (16, (176, 182, 142)),
    "Tronco":             (12, (208, 198, 188)),  # Fissured dark bark with pale lichen (Casca.png)
    "Tronco Palmeira":    (13, (224, 218, 208)),  # Ringed palm trunk bark (CascaPalmeira.png)
    "Folha 1":            (14, (152, 196, 134)),
    "Folha 2":            (14, (168, 210, 144)),
    "Folha 3":            (14, (184, 222, 156)),
    "Folha 4":            (14, (196, 230, 162)),
    "Folha 5":            (14, (136, 180, 122)),
    "Folha 6":            (14, (160, 204, 142)),
    "Folha Palmeira":     (14, (158, 212, 136)),
    "Sebe":               (14, (168, 206, 152)),
    "Trepadeira":         (14, (174, 216, 156)),
    # Architecture
    "Fachada Branca":     ( 0, (234, 232, 224)),
    "Faixa Terracota":    ( 0, (198, 156, 122)),
    "Sacada":             ( 0, (214, 210, 202)),
    "Vidro":              ( 8, ( 92, 142, 178)),
    "Vidro Aquecido":     ( 8, (118, 184, 214)),
    "Clube":              ( 0, (232, 230, 224)),
    "Faixa Clube":        ( 4, (176,  72,  48)),
    "Cobertura":          ( 3, (186, 190, 194)),
    "Telhado":            ( 4, (192,  94,  58)),
    "Palha":              ( 2, (196, 166, 112)),
    "Palha Escura":       (14, ( 62,  48,  38)),  # Dark Hawaiian piaçava thatch (Pool Wet-Bar!)
    "Lona Branca":        ( 0, (240, 242, 246)),  # Bright white tensile canvas tent
    "Tijolo":             ( 4, (188,  98,  68)),
    "Pedra":              ( 4, (148, 146, 134)),
    "Topo do muro":       ( 0, (192, 188, 172)),
    "Madeira Escura":     ( 2, (108,  74,  50)),
    "Metal Escuro":       ( 3, ( 52,  60,  64)),
    "Metal Branco":       ( 3, (238, 240, 242)),
    "Luz Quente":         ( 9, (255, 228, 162)),
    "Luz Fonte":          ( 9, (124, 246, 232)),
    "Koi Laranja":        ( 9, (248, 118,  34)),
    "Koi Ouro":           ( 9, (248, 208,  72)),
    "Brinquedo Azul":     ( 3, ( 58, 146, 224)),
    "Brinquedo Vermelho": ( 3, (228,  78,  68)),
    "Brinquedo Amarelo":  ( 3, (244, 196,  54)),
    "Cone Laranja":       ( 3, (242, 102,  34)),
    "Vaso Terracota":     ( 4, (196, 104,  66)),
    "Volume":             ( 0, (226, 222, 214)),
    "Faixa":              ( 3, (132, 144, 152)),
}

NO_COLLIDE_MATERIALS = {
    "Folha 1", "Folha 2", "Folha 3", "Folha 4", "Folha 5", "Folha 6",
    "Folha Palmeira", "Trepadeira", "Marcação", "Faixa Amarela",
    "Luz Quente", "Luz Fonte", "Koi Laranja", "Koi Ouro", "Lago", "Piscina",
}

# Road classification from FDG_NOVO.blend:
ALAMEDA_ROADS = {"TPX_Roads_12", "TPX_Roads_28"}
SANDSTONE_PATHS = {"TPX_Roads_18", "TPX_Roads_20", "TPX_Roads_5", "TPX_Roads_11"}
SKIP_ROADS = {"TPX_Roads_9"}  # tiny 3.8m stub outside perimeter


def blender_to_unity(v):
    return (
        round(v[0] - ANCHOR_BLENDER[0], 3),
        round(v[2] - ANCHOR_BLENDER[2], 3),
        round(v[1] - ANCHOR_BLENDER[1], 3),
    )


def vec_dict(u):
    return {"x": round(u[0], 4), "y": round(u[1], 4), "z": round(u[2], 4)}


_TEX_CACHE = {}
TEX_DIR = Path(__file__).resolve().parent.parent / "Assets" / "Resources" / "TheDrs" / "Maps" / "Textures"


def get_or_create_blender_mat(name):
    mat = bpy.data.materials.get(name)
    surf, rgb = MATERIAL_SPEC.get(name, (0, (200, 200, 200)))
    lin_rgba = (
        pow(rgb[0] / 255.0, 2.2),
        pow(rgb[1] / 255.0, 2.2),
        pow(rgb[2] / 255.0, 2.2),
        1.0,
    )
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = lin_rgba
            tex_file = SURFACE_TEXTURES.get(surf)
            tex_path = TEX_DIR / tex_file if tex_file else None
            if tex_path and tex_path.exists():
                img = _TEX_CACHE.get(tex_file)
                if img is None:
                    img = bpy.data.images.load(str(tex_path), check_existing=True)
                    _TEX_CACHE[tex_file] = img
                tc = nodes.new("ShaderNodeTexCoord")
                mp = nodes.new("ShaderNodeMapping")
                scale = 1.6 if surf == 17 else (0.55 if surf in (12, 13, 14) else 0.35)
                mp.inputs["Scale"].default_value = (scale, scale, scale)
                ti = nodes.new("ShaderNodeTexImage")
                ti.image = img
                ti.projection = 'BOX'
                ti.projection_blend = 0.2
                links.new(tc.outputs["Object"], mp.inputs["Vector"])
                links.new(mp.outputs["Vector"], ti.inputs["Vector"])
                if surf == 17:
                    # Chain-link fence alpha cutout in Blender
                    links.new(ti.outputs["Color"], bsdf.inputs["Base Color"])
                    links.new(ti.outputs["Alpha"], bsdf.inputs["Alpha"])
                    bsdf.inputs["Metallic"].default_value = 0.45
                    bsdf.inputs["Roughness"].default_value = 0.35
                else:
                    mix = nodes.new("ShaderNodeMix")
                    mix.data_type = 'RGBA'
                    mix.blend_type = 'MULTIPLY'
                    mix.inputs["Factor"].default_value = 0.85
                    mix.inputs["B"].default_value = lin_rgba
                    links.new(ti.outputs["Color"], mix.inputs["A"])
                    links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
            if surf == 8:
                bsdf.inputs["Roughness"].default_value = 0.08
                bsdf.inputs["Metallic"].default_value = 0.25
            elif surf == 7:
                bsdf.inputs["Roughness"].default_value = 0.05
            elif surf == 3:
                bsdf.inputs["Metallic"].default_value = 0.55
                bsdf.inputs["Roughness"].default_value = 0.35
            elif surf == 9:
                bsdf.inputs["Emission Strength"].default_value = 2.0
    mat.diffuse_color = (lin_rgba[0], lin_rgba[1], lin_rgba[2], 0.28 if surf == 17 else 1.0)
    return mat


class GeoBuilder:
    def __init__(self, name, collection):
        self.name = name
        self.collection = collection
        self.bm = bmesh.new()
        self.mats = []
        self.mat_idx = {}

    def mat(self, name):
        idx = self.mat_idx.get(name)
        if idx is None:
            idx = len(self.mats)
            self.mats.append(get_or_create_blender_mat(name))
            self.mat_idx[name] = idx
        return idx

    def add_box(self, center, size, mat_name, yaw=0.0, pitch=0.0):
        m_idx = self.mat(mat_name)
        xform = (
            mathutils.Matrix.Translation(center)
            @ mathutils.Euler((pitch, 0.0, yaw), 'XYZ').to_matrix().to_4x4()
            @ mathutils.Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        )
        res = bmesh.ops.create_cube(self.bm, size=1.0, matrix=xform)
        verts = set(res["verts"])
        for f in self.bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = m_idx

    def add_cylinder(self, base_center, radius_bottom, radius_top, height, segments, mat_name, yaw=0.0):
        m_idx = self.mat(mat_name)
        center = (base_center[0], base_center[1], base_center[2] + height * 0.5)
        xform = mathutils.Matrix.Translation(center) @ mathutils.Matrix.Rotation(yaw, 4, 'Z')
        res = bmesh.ops.create_cone(
            self.bm, cap_ends=True, cap_tris=False, segments=segments,
            radius1=radius_bottom, radius2=radius_top, depth=height, matrix=xform
        )
        verts = set(res["verts"])
        for f in self.bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = m_idx

    def add_icosphere(self, center, radius, mat_name, subdivisions=1, scale=(1.0, 1.0, 1.0)):
        m_idx = self.mat(mat_name)
        xform = mathutils.Matrix.Translation(center) @ mathutils.Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
        res = bmesh.ops.create_icosphere(self.bm, subdivisions=subdivisions, radius=radius, matrix=xform)
        verts = set(res["verts"])
        for f in self.bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = m_idx

    def add_ribbon(self, pts_xy, width, terrain_bvh, mat_name, lift_z=0.06, curb_mat=None, curb_w=0.45):
        """Drape a crisp multi-segment 3D road/path/stream ribbon seamlessly onto terrain relief!"""
        if len(pts_xy) < 2:
            return
        # Subdivide polyline every ~3.0m so it follows every hill & curve cleanly without clipping
        dense = [pts_xy[0]]
        for i in range(1, len(pts_xy)):
            ax, ay = pts_xy[i - 1]; bx, by = pts_xy[i]
            d = math.hypot(bx - ax, by - ay)
            steps = max(1, int(round(d / 3.0)))
            for s in range(1, steps + 1):
                t = s / steps
                dense.append((ax + (bx - ax) * t, ay + (by - ay) * t))

        def sample_z(x, y):
            loc, _, _, _ = terrain_bvh.ray_cast((x, y, 200.0), (0, 0, -1), 400.0)
            return loc.z if loc else 20.0

        m_main = self.mat(mat_name)
        m_curb = self.mat(curb_mat) if curb_mat else None
        half = width * 0.5

        left_vs, right_vs = [], []
        c_left_vs, c_right_vs = [], []
        for i, (x, y) in enumerate(dense):
            p_prev = dense[max(0, i - 1)]
            p_next = dense[min(len(dense) - 1, i + 1)]
            tx, ty = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
            tl = math.hypot(tx, ty) or 1.0
            nx, ny = -ty / tl, tx / tl

            lx, ly = x + nx * half, y + ny * half
            rx, ry = x - nx * half, y - ny * half
            cz = sample_z(x, y)
            lz = max(sample_z(lx, ly), cz - 0.15) + lift_z
            rz = max(sample_z(rx, ry), cz - 0.15) + lift_z
            left_vs.append(self.bm.verts.new((lx, ly, lz)))
            right_vs.append(self.bm.verts.new((rx, ry, rz)))

            if m_curb is not None:
                clx, cly = x + nx * (half + curb_w), y + ny * (half + curb_w)
                crx, cry = x - nx * (half + curb_w), y - ny * (half + curb_w)
                c_left_vs.append(self.bm.verts.new((clx, cly, sample_z(clx, cly) + lift_z + 0.03)))
                c_right_vs.append(self.bm.verts.new((crx, cry, sample_z(crx, cry) + lift_z + 0.03)))

        for i in range(len(dense) - 1):
            try:
                f = self.bm.faces.new((left_vs[i], right_vs[i], right_vs[i + 1], left_vs[i + 1]))
                f.material_index = m_main
            except ValueError:
                pass
            if m_curb is not None:
                for quad in (
                    (c_left_vs[i], left_vs[i], left_vs[i + 1], c_left_vs[i + 1]),
                    (right_vs[i], c_right_vs[i], c_right_vs[i + 1], right_vs[i + 1]),
                ):
                    try:
                        fc = self.bm.faces.new(quad)
                        fc.material_index = m_curb
                    except ValueError:
                        pass

    def finalize(self):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        obj = bpy.data.objects.new(self.name, me)
        self.collection.objects.link(obj)
        return obj


def rot2d(x, y, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return x * c - y * s, x * s + y * c


def local_to_world(origin, yaw, lx, ly, lz):
    rx, ry = rot2d(lx, ly, yaw)
    return (origin[0] + rx, origin[1] + ry, origin[2] + lz)


def load_fdg_network():
    """Load exact FDG_NOVO road polylines and building centers transformed into Mapa reconstruído space."""
    fdg = json.loads(FDG_DATA_PATH.read_text(encoding="utf-8"))
    xf = json.loads(FDG_XFORM_PATH.read_text(encoding="utf-8"))

    def xform(x, y):
        ux = -(x - xf["msx"]) if xf["flip_x"] else (x - xf["msx"])
        uy = y - xf["msy"]
        return (xf["a"] * ux - xf["b"] * uy + xf["mdx"], xf["b"] * ux + xf["a"] * uy + xf["mdy"])

    def extract_polylines(verts, edges):
        adj = {}
        for a, b in edges:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
        visited = set()
        chains = []

        def walk(start, nxt):
            chain = [start]
            prev, cur = start, nxt
            while True:
                edge_key = (min(prev, cur), max(prev, cur))
                if edge_key in visited:
                    break
                visited.add(edge_key)
                chain.append(cur)
                nbrs = [n for n in adj.get(cur, []) if n != prev and (min(cur, n), max(cur, n)) not in visited]
                if not nbrs:
                    break
                prev, cur = cur, nbrs[0]
            return chain

        # Start from degree-1 endpoints first
        for v, nbrs in adj.items():
            if len(nbrs) == 1:
                for nb in nbrs:
                    if (min(v, nb), max(v, nb)) not in visited:
                        chains.append(walk(v, nb))
        # Remaining closed loops
        for a, b in edges:
            if (min(a, b), max(a, b)) not in visited:
                chains.append(walk(a, b))

        return [[xform(verts[idx][0], verts[idx][1]) for idx in ch] for ch in chains if len(ch) >= 2]

    roads = []
    for r in fdg["roads"]:
        if r["name"] in SKIP_ROADS:
            continue
        chains = extract_polylines(r["verts"], r["edges"])
        roads.append({"name": r["name"], "chains": chains})

    buildings = {}
    for b in fdg["buildings"]:
        cx, cy = xform(b["center"][0], b["center"][1])
        buildings[b["name"]] = (cx, cy)

    return roads, buildings


def clean_base_terrain_materials(terrain, tower_centers):
    """Restore old misaligned Piso/Via polygons on base terrain to Grama so exact FDG_NOVO roads shine cleanly!"""
    me = terrain.data
    mw = terrain.matrix_world
    mat_idx = {m.name: i for i, m in enumerate(me.materials) if m}
    g2 = mat_idx.get("Grama 2", 0)
    g3 = mat_idx.get("Grama 3", g2)
    via_i = mat_idx.get("Via", -1)
    piso_i = mat_idx.get("Piso", -1)
    pedra_i = mat_idx.get("Pedra", -1)
    qv_i = mat_idx.get("Quadra verde", -1)
    qt_i = mat_idx.get("Quadra terracota", -1)

    for p in me.polygons:
        c = mw @ p.center
        near_tower = any(math.hypot(c.x - tx, c.y - ty) < 18.0 for tx, ty in tower_centers)
        if p.material_index == piso_i and not near_tower:
            p.material_index = g2 if ((int(c.x) + int(c.y)) & 1) else g3
        elif p.material_index in (via_i, qv_i, qt_i):
            # Restore old misaligned road/court patches back to grass so our leveled exact courts & FDG roads are crisp!
            p.material_index = g2
        elif p.material_index == pedra_i:
            if math.hypot(c.x - 33.6, c.y - (-39.9)) < 26.0:
                p.material_index = g3


def flatten_terrain_plateau(terrain, center_xy, yaw, half_w, half_l, target_z, margin=9.0):
    """Smoothly grade base terrain vertices into a dead-flat plateau under a sports court so zero grass pokes through and nothing floats!"""
    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    cx, cy = center_xy
    # Subdivide terrain polygons overlapping the court area once if sparse so the plateau edge is crisp!
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    # First pass: collect edges near plateau boundary to refine locally
    near_edges = []
    for e in bm.edges:
        p0 = mw @ e.verts[0].co
        p1 = mw @ e.verts[1].co
        mx, my = (p0.x + p1.x) * 0.5, (p0.y + p1.y) * 0.5
        lx, ly = rot2d(mx - cx, my - cy, -yaw)
        if abs(lx) <= half_w + margin + 3.0 and abs(ly) <= half_l + margin + 3.0:
            if (p1 - p0).length > 2.2:
                near_edges.append(e)
    if near_edges:
        bmesh.ops.subdivide_edges(bm, edges=near_edges, cuts=2, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.ensure_lookup_table()

    changed = 0
    for v in bm.verts:
        wp = mw @ v.co
        lx, ly = rot2d(wp.x - cx, wp.y - cy, -yaw)
        dx = max(0.0, abs(lx) - (half_w + 1.0))
        dy = max(0.0, abs(ly) - (half_l + 1.0))
        dist = math.hypot(dx, dy)
        if dist < margin:
            t = dist / margin
            # Smooth Hermite blend: 0 inside plateau -> 1 at outer margin
            s = t * t * (3.0 - 2.0 * t)
            wp.z = target_z * (1.0 - s) + wp.z * s
            v.co = inv @ wp
            changed += 1
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f"Graded flat terrain plateau at {center_xy} z={target_z:.2f}m ({changed} verts)")


def carve_pool_water_channel(terrain):
    """Carve a crisp recessed water channel through the deck strip uniting Piscina Adulta (-52, 9) and Piscina Infantil (-46, 8) directly beneath the arched wooden bridge!"""
    cx, cy = -49.0, 8.5
    chan_yaw = math.radians(-9.5)
    half_len, half_w = 5.4, 1.90
    floor_z = 19.92

    # 1. Subdivide and depress Terreno contínuo deck strip in the channel down to recessed pool basin floor
    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    mat_idx = {m.name: i for i, m in enumerate(me.materials) if m}
    borda_i = mat_idx.get("Borda piscina", 0)

    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(2):
        bm.edges.ensure_lookup_table()
        edges_sub = []
        for e in bm.edges:
            p0 = mw @ e.verts[0].co
            p1 = mw @ e.verts[1].co
            mx, my = (p0.x + p1.x) * 0.5, (p0.y + p1.y) * 0.5
            lx, ly = rot2d(mx - cx, my - cy, -chan_yaw)
            if abs(lx) <= half_len + 2.5 and abs(ly) <= half_w + 2.5 and (p1 - p0).length > 1.1:
                edges_sub.append(e)
        if edges_sub:
            bmesh.ops.subdivide_edges(bm, edges=edges_sub, cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.ensure_lookup_table()
    carved = 0
    for v in bm.verts:
        wp = mw @ v.co
        lx, ly = rot2d(wp.x - cx, wp.y - cy, -chan_yaw)
        if abs(lx) <= half_len and abs(ly) <= half_w:
            wp.z = floor_z
            v.co = inv @ wp
            carved += 1
        elif abs(lx) <= half_len + 0.45 and abs(ly) <= half_w + 0.45:
            # Steep clean basin wall transition just outside channel edge
            t = max(max(0.0, abs(lx) - half_len), max(0.0, abs(ly) - half_w)) / 0.45
            wp.z = floor_z * (1.0 - t) + wp.z * t
            v.co = inv @ wp
            carved += 1
    for f in bm.faces:
        fc = mw @ f.calc_center_median()
        lx, ly = rot2d(fc.x - cx, fc.y - cy, -chan_yaw)
        if abs(lx) <= half_len + 0.2 and abs(ly) <= half_w + 0.2 and fc.z < 20.65:
            f.material_index = borda_i
    bm.to_mesh(me)
    bm.free()
    me.update()

    # 2. Lower the pointy dividing wall lips on Piscina principal (-52, 9) and Piscina menor (-46, 8) below water (20.70)
    for pname in ("Piscina principal", "Piscina menor"):
        po = bpy.data.objects.get(pname)
        if not po:
            continue
        pmw = po.matrix_world
        pinv = pmw.inverted()
        for v in po.data.vertices:
            wp = pmw @ v.co
            lx, ly = rot2d(wp.x - cx, wp.y - cy, -chan_yaw)
            if abs(lx) <= half_len + 0.3 and abs(ly) <= half_w + 0.3 and wp.z > 20.75:
                wp.z = 20.28
                v.co = pinv @ wp
        po.data.update()
    print(f"Carved recessed connecting water channel between Piscina Adulta & Infantil ({carved} verts)")


def carve_wetbar_pit(terrain, center_xy, yaw=0.0, half_w=1.45, half_l=1.15, depth=1.05):
    """Carve a crisp sunken wet-bar pit (~1.05m chest-deep!) inside the poolside deck beneath the Hawaiian thatched bar."""
    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    cx, cy = center_xy
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(2):
        bm.edges.ensure_lookup_table()
        sub = []
        for e in bm.edges:
            p0 = mw @ e.verts[0].co
            p1 = mw @ e.verts[1].co
            mx, my = (p0.x + p1.x) * 0.5, (p0.y + p1.y) * 0.5
            lx, ly = rot2d(mx - cx, my - cy, -yaw)
            if abs(lx) <= half_w + 1.8 and abs(ly) <= half_l + 1.8 and (p1 - p0).length > 0.75:
                sub.append(e)
        if sub:
            bmesh.ops.subdivide_edges(bm, edges=sub, cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.ensure_lookup_table()
    carved = 0
    for v in bm.verts:
        wp = mw @ v.co
        lx, ly = rot2d(wp.x - cx, wp.y - cy, -yaw)
        if abs(lx) <= half_w and abs(ly) <= half_l:
            wp.z -= depth
            v.co = inv @ wp
            carved += 1
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f"Carved sunken Hawaiian wet-bar pit at {center_xy} depth={depth:.2f}m ({carved} verts)")


def carve_skate_bowl_cavity(terrain, lobe1_xy, lobe2_xy, r1=4.4, r2=3.4, depth=1.50):
    """Carve a figure-8 peanut cavity into base terrain under Pista de Skate so both lobes of the sunken bowl sit cleanly recessed!"""
    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    cx = (lobe1_xy[0] + lobe2_xy[0]) * 0.5
    cy = (lobe1_xy[1] + lobe2_xy[1]) * 0.5
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(2):
        bm.edges.ensure_lookup_table()
        sub = []
        for e in bm.edges:
            p0 = mw @ e.verts[0].co
            p1 = mw @ e.verts[1].co
            mx, my = (p0.x + p1.x) * 0.5, (p0.y + p1.y) * 0.5
            if math.hypot(mx - cx, my - cy) <= 9.5 and (p1 - p0).length > 1.0:
                sub.append(e)
        if sub:
            bmesh.ops.subdivide_edges(bm, edges=sub, cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.ensure_lookup_table()
    carved = 0
    for v in bm.verts:
        wp = mw @ v.co
        d1 = math.hypot(wp.x - lobe1_xy[0], wp.y - lobe1_xy[1]) / r1
        d2 = math.hypot(wp.x - lobe2_xy[0], wp.y - lobe2_xy[1]) / r2
        d = min(d1, d2)
        if d < 1.15:
            t = max(0.0, min(1.0, (1.15 - d) / 0.35))
            s = t * t * (3.0 - 2.0 * t)
            wp.z -= depth * s
            v.co = inv @ wp
            carved += 1
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f"Carved figure-8 skate bowl cavity at ({cx:.1f}, {cy:.1f}) depth={depth:.2f}m ({carved} verts)")


def extract_tree_crowns_and_keep_trunks(trees_obj):
    """Extract every pruned tree crown blob into compact [x,y,z,radius,tint] records for Unity alpha-cutout foliage cards,
    and remove the low-poly faceted blob faces from Árvores simplificadas so real fissured trunks + lush leaf cards shine!"""
    me = trees_obj.data
    mw = trees_obj.matrix_world
    mats = [m.name if m else "" for m in me.materials]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited = set()
    crowns = []  # flat Unity floats: x, y, z, radius, tint
    blob_verts = []
    for v in bm.verts:
        if v.index in visited:
            continue
        comp = []
        stack = [v]
        visited.add(v.index)
        mat_indices = set()
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for f in cur.link_faces:
                mat_indices.add(f.material_index)
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visited:
                    visited.add(nb.index)
                    stack.append(nb)
        is_foliage = any(
            (mats[mi].startswith("Folha") if mi < len(mats) else False)
            for mi in mat_indices
        )
        if is_foliage:
            pts = [mw @ c.co for c in comp]
            cx = sum(p.x for p in pts) / len(pts)
            cy = sum(p.y for p in pts) / len(pts)
            cz = sum(p.z for p in pts) / len(pts)
            rx = (max(p.x for p in pts) - min(p.x for p in pts)) * 0.5
            ry = (max(p.y for p in pts) - min(p.y for p in pts)) * 0.5
            rz = (max(p.z for p in pts) - min(p.z for p in pts)) * 0.5
            rad = max(1.1, (rx + ry + rz) / 3.0 * 1.18)
            mi = next(iter(mat_indices), 1)
            u = blender_to_unity((cx, cy, cz))
            crowns.extend((round(u[0], 2), round(u[1], 2), round(u[2], 2), round(rad, 2), mi % 6))
            blob_verts.extend(comp)

    if blob_verts:
        bmesh.ops.delete(bm, geom=blob_verts, context='VERTS')
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f"Extracted {len(crowns)//5} lush tree crowns for alpha-cutout foliage cards (kept textured bark trunks).")
    return crowns


def prune_obstructing_trees(trees_obj, road_polylines, keep_clear_zones):
    """Remove any simplified tree components that stand inside roads, courts, Koi Lake, Riacho, or plazas!"""
    me = trees_obj.data
    mw = trees_obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Build quick 2m spatial grid of all road points
    road_cells = set()
    for pts in road_polylines:
        for i in range(len(pts) - 1):
            ax, ay = pts[i]; bx, by = pts[i + 1]
            steps = max(1, int(math.hypot(bx - ax, by - ay) / 1.5))
            for s in range(steps + 1):
                t = s / steps
                px = ax + (bx - ax) * t
                py = ay + (by - ay) * t
                gx, gy = int(round(px / 2.0)), int(round(py / 2.0))
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        road_cells.add((gx + ox, gy + oy))

    def is_blocked(cx, cy):
        if (int(round(cx / 2.0)), int(round(cy / 2.0))) in road_cells:
            return True
        for zx, zy, zr in keep_clear_zones:
            if math.hypot(cx - zx, cy - zy) < zr:
                return True
        return False

    # Connected components of vertices in Árvores simplificadas = individual tree parts
    visited = set()
    to_delete_verts = []
    for v in bm.verts:
        if v.index in visited:
            continue
        comp = []
        stack = [v]
        visited.add(v.index)
        sx = sy = 0.0
        while stack:
            cur = stack.pop()
            comp.append(cur)
            wco = mw @ cur.co
            sx += wco.x; sy += wco.y
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visited:
                    visited.add(nb.index)
                    stack.append(nb)
        cx, cy = sx / len(comp), sy / len(comp)
        if is_blocked(cx, cy):
            to_delete_verts.extend(comp)

    if to_delete_verts:
        bmesh.ops.delete(bm, geom=to_delete_verts, context='VERTS')
    bm.to_mesh(me)
    bm.free()
    print(f"Pruned {len(to_delete_verts)} tree vertices obstructing roads/courts/lake.")


def estimate_object_frame(obj, terrain_bvh):
    me = obj.data
    mw = obj.matrix_world
    pts = [mw @ v.co for v in me.vertices]
    cx = sum(p.x for p in pts) / len(pts)
    cy = sum(p.y for p in pts) / len(pts)
    loc, _, _, _ = terrain_bvh.ray_cast((cx, cy, 200.0), (0, 0, -1), 400.0)
    gz = loc.z if loc else min(p.z for p in pts)

    best_len = 0.0
    best_ang = 0.0
    for e in me.edges:
        p0 = mw @ me.vertices[e.vertices[0]].co
        p1 = mw @ me.vertices[e.vertices[1]].co
        if abs(p1.z - p0.z) > 0.5:
            continue
        l = math.hypot(p1.x - p0.x, p1.y - p0.y)
        if l > best_len:
            best_len = l
            best_ang = math.atan2(p1.y - p0.y, p1.x - p0.x)

    us, vs = [], []
    for p in pts:
        u, v = rot2d(p.x - cx, p.y - cy, -best_ang)
        us.append(u); vs.append(v)
    return (cx, cy, gz), max(max(vs) - min(vs), 9.0), max(max(us) - min(us), 18.0), best_ang - math.pi * 0.5


def build_forte_do_golf_tower(gb, origin, width, length, yaw):
    W = max(11.5, min(14.0, width))
    L = max(21.0, min(25.0, length))
    H_LOBBY = 4.4
    H_BODY = 56.4
    H_TOP = H_LOBBY + H_BODY

    gb.add_box(local_to_world(origin, yaw, 0, 0, H_LOBBY * 0.5 - 0.8), (W - 1.4, L - 1.4, H_LOBBY + 1.6), "Vidro", yaw)
    for sx in (-W * 0.45, 0.0, W * 0.45):
        for sy in (-L * 0.46, -L * 0.16, L * 0.16, L * 0.46):
            if sx == 0.0 and abs(sy) < L * 0.3:
                continue
            gb.add_box(local_to_world(origin, yaw, sx, sy, H_LOBBY * 0.5 - 0.6), (0.85, 0.85, H_LOBBY + 1.2), "Fachada Branca", yaw)
    gb.add_box(local_to_world(origin, yaw, W * 0.52 + 1.2, 0, H_LOBBY - 0.3), (2.8, 7.2, 0.45), "Fachada Branca", yaw)
    gb.add_box(local_to_world(origin, yaw, W * 0.52 + 2.3, -3.0, (H_LOBBY - 0.5) * 0.5), (0.35, 0.35, H_LOBBY - 0.5), "Metal Escuro", yaw)
    gb.add_box(local_to_world(origin, yaw, W * 0.52 + 2.3,  3.0, (H_LOBBY - 0.5) * 0.5), (0.35, 0.35, H_LOBBY - 0.5), "Metal Escuro", yaw)

    gb.add_box(local_to_world(origin, yaw, 0, 0, H_LOBBY + H_BODY * 0.5), (W - 0.4, L - 0.4, H_BODY), "Fachada Branca", yaw)
    spine_w = W + 0.55
    spine_l = L * 0.28
    gb.add_box(local_to_world(origin, yaw, 0, 0, H_LOBBY + H_BODY * 0.5 + 0.6), (spine_w, spine_l, H_BODY + 1.2), "Faixa Terracota", yaw)
    for sy in (-1, 1):
        gb.add_box(local_to_world(origin, yaw, 0, sy * (L * 0.5 + 0.12), H_LOBBY + H_BODY * 0.5), (W * 0.34, 0.35, H_BODY), "Faixa Terracota", yaw)
    for sy in (-L * 0.36, -L * 0.21, L * 0.21, L * 0.36):
        gb.add_box(local_to_world(origin, yaw, 0, sy, H_LOBBY + H_BODY * 0.5), (W + 0.04, 2.35, H_BODY - 1.2), "Vidro", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H_LOBBY + H_BODY * 0.5), (spine_w + 0.08, 1.35, H_BODY - 1.8), "Vidro", yaw)
    for i in range(12):
        fz = H_LOBBY + i * (H_BODY / 11.0)
        gb.add_box(local_to_world(origin, yaw, 0, 0, fz), (W + 0.42, L + 0.28, 0.52), "Sacada", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H_TOP + 0.75), (W + 0.6, L + 0.4, 1.5), "Fachada Branca", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H_TOP + 1.55), (W - 0.6, L - 0.6, 0.25), "Cobertura", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H_TOP + 3.2), (W * 0.56, L * 0.34, 3.6), "Faixa Terracota", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H_TOP + 5.15), (W * 0.60, L * 0.38, 0.35), "Cobertura", yaw)


def build_casa_clube(gb, clube_obj, apoio_obj, fdg_b, terrain_bvh):
    origin, W, L, yaw = estimate_object_frame(clube_obj, terrain_bvh)
    H = 5.4
    gb.add_box(local_to_world(origin, yaw, 0, 0, H * 0.5 - 0.5), (W - 0.8, L - 0.8, H + 1.0), "Vidro Aquecido", yaw)
    for sx in (-W * 0.46, W * 0.46):
        for sy in (-L * 0.46, 0.0, L * 0.46):
            gb.add_box(local_to_world(origin, yaw, sx, sy, H * 0.5 - 0.4), (1.35, 1.65, H + 0.8), "Clube", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H - 0.45), (W + 0.4, L + 0.4, 0.85), "Faixa Clube", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H + 0.38), (W + 3.0, L + 2.8, 0.78), "Clube", yaw)
    gb.add_box(local_to_world(origin, yaw, 0, 0, H + 0.82), (W + 2.4, L + 2.2, 0.16), "Cobertura", yaw)

    a_orig, aW, aL, aYaw = estimate_object_frame(apoio_obj, terrain_bvh)
    aH = 4.4
    gb.add_box(local_to_world(a_orig, aYaw, 0, 0, aH * 0.5 - 0.5), (aW - 0.6, aL - 0.6, aH + 1.0), "Vidro", aYaw)
    for sx in (-aW * 0.45, aW * 0.45):
        for sy in (-aL * 0.45, aL * 0.45):
            gb.add_box(local_to_world(a_orig, aYaw, sx, sy, aH * 0.5 - 0.4), (1.2, 1.2, aH + 0.8), "Clube", aYaw)
    gb.add_box(local_to_world(a_orig, aYaw, 0, 0, aH - 0.38), (aW + 0.3, aL + 0.3, 0.7), "Faixa Clube", aYaw)
    gb.add_box(local_to_world(a_orig, aYaw, 0, 0, aH + 0.32), (aW + 2.2, aL + 2.2, 0.65), "Clube", aYaw)

    # Academia Externa Pergola at exact FDG_NOVO TPX_Buildings_34 (-20.5, 10.1)!
    ac_xy = fdg_b.get("TPX_Buildings_34", (-20.5, 10.1))
    loc, _, _, _ = terrain_bvh.ray_cast((ac_xy[0], ac_xy[1], 200.0), (0, 0, -1), 400.0)
    ac_o = (ac_xy[0], ac_xy[1], loc.z if loc else 21.1)
    pW, pL, pH = 7.4, 9.8, 3.1
    gb.add_box(local_to_world(ac_o, yaw, 0, 0, 0.06), (pW, pL, 0.32), "Deck", yaw)
    for sx in (-pW * 0.44, pW * 0.44):
        for sy in (-pL * 0.42, 0.0, pL * 0.42):
            gb.add_cylinder(local_to_world(ac_o, yaw, sx, sy, 0.15), 0.16, 0.16, pH, 8, "Madeira Escura")
    for sx in (-pW * 0.44, pW * 0.44):
        gb.add_box(local_to_world(ac_o, yaw, sx, 0, pH + 0.18), (0.22, pL + 0.8, 0.24), "Madeira Escura", yaw)
    for i in range(12):
        ry = -pL * 0.48 + i * (pL * 0.96 / 11.0)
        gb.add_box(local_to_world(ac_o, yaw, 0, ry, pH + 0.38), (pW + 1.8, 0.12, 0.16), "Madeira Escura", yaw)
    gb.add_box(local_to_world(ac_o, yaw, 0, -pL * 0.54, 0.55), (pW + 0.4, 0.85, 1.1), "Sebe", yaw)
    gb.add_cylinder(local_to_world(ac_o, yaw, -pW * 0.32, pL * 0.25, 1.1), 0.20, 0.20, 1.25, 8, "Metal Escuro")

    # LARGE White Tensile Canvas Tent (Lona Branca) connected directly to Academia Externa (matches real photos & IMG_3520!)
    gz_xy = (-23.6, 1.4)
    loc_g, _, _, _ = terrain_bvh.ray_cast((gz_xy[0], gz_xy[1], 200.0), (0, 0, -1), 400.0)
    gzo = (gz_xy[0], gz_xy[1], loc_g.z if loc_g else 21.15)
    # Paved connecting walkway linking Academia Externa (-20.5, 10.1) directly into the Tensile Tent (-23.6, 1.4)!
    conn_mid = ((ac_o[0] + gzo[0]) * 0.5, (ac_o[1] + gzo[1]) * 0.5, (ac_o[2] + gzo[2]) * 0.5 + 0.05)
    conn_ang = math.atan2(gzo[1] - ac_o[1], gzo[0] - ac_o[0])
    conn_len = math.hypot(gzo[0] - ac_o[0], gzo[1] - ac_o[1])
    gb.add_box(conn_mid, (conn_len, 3.2, 0.24), "Piso", conn_ang)

    # Large R=5.5m octagonal stone/wood platform + continuous octagonal dark-wood perimeter bench on concrete supports!
    R_TENT = 5.45
    gb.add_cylinder((gzo[0], gzo[1], gzo[2] - 0.14), R_TENT + 0.45, R_TENT + 0.45, 0.28, 8, "Piso")
    gb.add_cylinder((gzo[0], gzo[1], gzo[2] + 0.10), R_TENT - 0.05, R_TENT - 0.05, 0.10, 8, "Deck")
    for i in range(8):
        a0 = i * (math.pi / 4.0)
        a1 = (i + 1) * (math.pi / 4.0)
        # Leave entry opening on side facing Academia Externa (i == 1)
        if i != 1:
            p0x, p0y = gzo[0] + math.cos(a0) * (R_TENT - 0.45), gzo[1] + math.sin(a0) * (R_TENT - 0.45)
            p1x, p1y = gzo[0] + math.cos(a1) * (R_TENT - 0.45), gzo[1] + math.sin(a1) * (R_TENT - 0.45)
            seg_b = math.hypot(p1x - p0x, p1y - p0y)
            ang_b = math.atan2(p1y - p0y, p1x - p0x)
            gb.add_box(((p0x + p1x) * 0.5, (p0y + p1y) * 0.5, gzo[2] + 0.52), (seg_b + 0.12, 0.56, 0.10), "Madeira Escura", ang_b)
            gb.add_box((p0x, p0y, gzo[2] + 0.28), (0.36, 0.36, 0.42), "Topo do muro", ang_b)
        # Slender white steel outer tension poles + angled guy-wires!
        px, py = gzo[0] + math.cos(a0) * (R_TENT + 0.10), gzo[1] + math.sin(a0) * (R_TENT + 0.10)
        gb.add_cylinder((px, py, gzo[2] + 0.05), 0.075, 0.075, 2.75, 6, "Metal Branco")

    # Tall central white steel mast supporting the pointed tensile canvas canopy!
    gb.add_cylinder((gzo[0], gzo[1], gzo[2] + 0.10), 0.14, 0.11, 5.65, 8, "Metal Branco")
    # Sculpted sagging catenary white tensile canvas tent roof (Lona Branca — smooth curved 4-ring tensile membrane!)
    m_lona = gb.mat("Lona Branca")
    tent_rings = []
    n_seg_t = 16
    for rk, (frac, sag_z) in enumerate([(0.06, 5.75), (0.35, 4.35), (0.68, 3.32), (1.03, 2.72)]):
        ring = []
        for i in range(n_seg_t):
            a = i * (2.0 * math.pi / n_seg_t)
            # Subtle scalloped upward arch between outer poles!
            scallop = 0.22 * (1.0 - abs(math.sin(a * 4.0))) if rk == 3 else 0.0
            rad = (R_TENT + 0.15) * frac
            ring.append(gb.bm.verts.new((gzo[0] + math.cos(a) * rad, gzo[1] + math.sin(a) * rad, gzo[2] + sag_z + scallop)))
        tent_rings.append(ring)
    peak_v = gb.bm.verts.new((gzo[0], gzo[1], gzo[2] + 5.95))
    for i in range(n_seg_t):
        j = (i + 1) % n_seg_t
        try:
            f = gb.bm.faces.new((peak_v, tent_rings[0][i], tent_rings[0][j]))
            f.material_index = m_lona
        except ValueError:
            pass
    for rk in range(len(tent_rings) - 1):
        ra, rb = tent_rings[rk], tent_rings[rk + 1]
        for i in range(n_seg_t):
            j = (i + 1) % n_seg_t
            try:
                f = gb.bm.faces.new((ra[i], rb[i], rb[j], ra[j]))
                f.material_index = m_lona
                # Double-sided underside so looking up inside the white tent shows bright white canvas!
                f2 = gb.bm.faces.new((ra[j], rb[j], rb[i], ra[i]))
                f2.material_index = m_lona
            except ValueError:
                pass


def build_pool_resort_details(gb, terrain_bvh):
    """Build:
      1) Arched wooden footbridge with X-braced dark timber railings SEPARATING Piscina Infantil & Piscina Adulta (NO water connection!).
      2) Authentic Hawaiian Poolside Wet-Bar (Quiosque de Piaçava Escura) with single central timber post,
         chest-deep sunken pit with descending stone steps, curved black granite bar counter & submerged pool stools!
    """
    div_center = (-49.0, 8.5, 20.98)
    chan_yaw = math.radians(-9.5)   # direction from Adulta (-52,9) to Infantil (-46,8)
    bridge_yaw = chan_yaw + math.pi * 0.5  # crosses PERPENDICULAR over the solid divide separating both pools!

    # 1. Clean solid stone/masonry dividing strip separating Piscina Adulta & Piscina Infantil (NO water connecting them!)
    gb.add_box((div_center[0], div_center[1], 20.88), (5.8, 4.4, 0.22), "Borda piscina", chan_yaw)

    # 2. Smooth continuous arched wooden bridge spanning over the pool divide with X-braced dark timber railings!
    m_deck = gb.mat("Deck")
    m_wood = gb.mat("Madeira Escura")
    span = 7.8
    half_w = 1.15
    segs = 14
    arch_h = 0.72
    deck_z0 = 20.99

    top_l, top_r, bot_l, bot_r = [], [], [], []
    rail_l_top, rail_r_top, rail_l_mid, rail_r_mid = [], [], [], []
    for i in range(segs + 1):
        u = i / segs
        lx = (u - 0.5) * span
        az = math.sin(u * math.pi) * arch_h
        z = deck_z0 + az
        p_tl = local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx, -half_w, 0.08)
        p_tr = local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx,  half_w, 0.08)
        p_bl = local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx, -half_w, -0.10)
        p_br = local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx,  half_w, -0.10)
        top_l.append(gb.bm.verts.new(p_tl)); top_r.append(gb.bm.verts.new(p_tr))
        bot_l.append(gb.bm.verts.new(p_bl)); bot_r.append(gb.bm.verts.new(p_br))

        if i % 2 == 0:
            for sy in (-half_w + 0.07, half_w - 0.07):
                gb.add_box(local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx, sy, 0.56), (0.11, 0.11, 1.02), "Madeira Escura", bridge_yaw)
        rail_l_top.append(local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx, -half_w + 0.07, 1.04))
        rail_r_top.append(local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx,  half_w - 0.07, 1.04))
        rail_l_mid.append(local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx, -half_w + 0.07, 0.18))
        rail_r_mid.append(local_to_world((div_center[0], div_center[1], z), bridge_yaw, lx,  half_w - 0.07, 0.18))

    def add_beam(a_pt, b_pt, thick=0.085):
        a = mathutils.Vector(a_pt); b = mathutils.Vector(b_pt)
        mid = (a + b) * 0.5; diff = b - a
        seg_len = diff.length
        pitch = -math.atan2(diff.z, math.hypot(diff.x, diff.y))
        yaw_r = math.atan2(diff.y, diff.x)
        xform = (
            mathutils.Matrix.Translation(mid)
            @ mathutils.Matrix.Rotation(yaw_r, 4, 'Z')
            @ mathutils.Matrix.Rotation(pitch, 4, 'Y')
            @ mathutils.Matrix.Diagonal((seg_len + 0.04, thick, thick, 1.0))
        )
        res = bmesh.ops.create_cube(gb.bm, size=1.0, matrix=xform)
        vs = set(res["verts"])
        for f in gb.bm.faces:
            if all(v in vs for v in f.verts):
                f.material_index = m_wood

    for i in range(segs):
        for quad, mat_i in (
            ((top_l[i], top_r[i], top_r[i + 1], top_l[i + 1]), m_deck),
            ((bot_r[i], bot_l[i], bot_l[i + 1], bot_r[i + 1]), m_wood),
            ((bot_l[i], top_l[i], top_l[i + 1], bot_l[i + 1]), m_wood),
            ((top_r[i], bot_r[i], bot_r[i + 1], top_r[i + 1]), m_wood),
        ):
            try:
                f = gb.bm.faces.new(quad)
                f.material_index = mat_i
            except ValueError:
                pass
        for rail_pts in (rail_l_top, rail_r_top, rail_l_mid, rail_r_mid):
            add_beam(rail_pts[i], rail_pts[i + 1], 0.085)
        # Signature X-bracing inside each railing bay (matches real photo!)
        if i % 2 == 0 and i + 2 <= segs:
            add_beam(rail_l_mid[i], rail_l_top[i + 2], 0.06)
            add_beam(rail_l_top[i], rail_l_mid[i + 2], 0.06)
            add_beam(rail_r_mid[i], rail_r_top[i + 2], 0.06)
            add_beam(rail_r_top[i], rail_r_mid[i + 2], 0.06)

    # 3. Authentic Hawaiian Poolside Wet-Bar (Quiosque de Piaçava Escura — matches close-up reference photo!)
    # Single thick dark timber central column, chest-deep sunken pit (1.05m) with 4 stone steps, curved black granite counter & submerged stools!
    tk_o = (-53.8, 14.3, 20.98)
    tk_yaw = math.radians(15.0)
    pit_z = tk_o[2] - 1.05
    # Sunken wet-bar floor & tiled white walls
    gb.add_box(local_to_world(tk_o, tk_yaw, 0.0, 0.0, -1.10), (2.7, 2.1, 0.14), "Borda piscina", tk_yaw)
    gb.add_box(local_to_world(tk_o, tk_yaw, 0.0,  1.05, -0.52), (2.8, 0.16, 1.08), "Fachada Branca", tk_yaw)
    gb.add_box(local_to_world(tk_o, tk_yaw, 0.0, -1.05, -0.52), (2.8, 0.16, 1.08), "Fachada Branca", tk_yaw)
    gb.add_box(local_to_world(tk_o, tk_yaw, -1.35, 0.0, -0.52), (0.16, 2.2, 1.08), "Fachada Branca", tk_yaw)
    # 4 crisp descending stone steps entering from the deck side (+lx) down to chest-depth!
    for st in range(4):
        sx = 1.25 - st * 0.34
        sz = -0.15 - st * 0.25
        gb.add_box(local_to_world(tk_o, tk_yaw, sx, 0.0, sz), (0.38, 1.35, 0.26), "Borda piscina", tk_yaw)
    # Curved/straight black granite wet-bar counter along the pool edge (-lx) + submerged pool stools!
    gb.add_box(local_to_world(tk_o, tk_yaw, -1.38, 0.0, 0.10), (0.72, 2.65, 0.12), "Metal Escuro", tk_yaw)
    for sy in (-0.95, -0.32, 0.32, 0.95):
        gb.add_cylinder(local_to_world(tk_o, tk_yaw, -2.05, sy, -0.45), 0.22, 0.22, 0.10, 10, "Borda piscina")
    # Low lush hedge planter behind the wet-bar counter
    gb.add_box(local_to_world(tk_o, tk_yaw, 0.0, 1.35, 0.28), (2.8, 0.55, 0.56), "Sebe", tk_yaw)
    # SINGLE thick dark-wood central column rising from the bar counter
    gb.add_cylinder(local_to_world(tk_o, tk_yaw, -0.95, 0.0, -1.05), 0.18, 0.16, 3.75, 10, "Madeira Escura")
    # Lush multi-tiered dark Hawaiian thatched piaçava roof (Palha Escura — thick flared shaggy eaves!)
    rc = local_to_world(tk_o, tk_yaw, -0.95, 0.0, 2.38)
    gb.add_cylinder((rc[0], rc[1], rc[2] - 0.12), 3.35, 3.15, 0.36, 16, "Palha Escura")  # thick shaggy overhanging fringe!
    gb.add_cylinder((rc[0], rc[1], rc[2] + 0.18), 3.22, 1.55, 0.98, 16, "Palha Escura")  # broad curved mid-tier
    gb.add_cylinder((rc[0], rc[1], rc[2] + 1.10), 1.60, 0.14, 0.95, 14, "Palha Escura")  # pointed Hawaiian peak

    # 4. Poolside umbrellas & sun loungers around the wooden deck
    for ux, uy in [(-72.0, 26.0), (-68.0, 6.0), (-43.0, 29.0), (-36.5, 17.5)]:
        loc, _, _, _ = terrain_bvh.ray_cast((ux, uy, 200.0), (0, 0, -1), 400.0)
        uz = loc.z if loc else 21.0
        gb.add_cylinder((ux, uy, uz), 0.06, 0.06, 2.3, 6, "Metal Branco")
        gb.add_cylinder((ux, uy, uz + 2.1), 1.65, 0.1, 0.55, 8, "Fachada Branca")
        gb.add_box((ux + 0.9, uy, uz + 0.25), (0.75, 1.9, 0.16), "Fachada Branca", 0.4)
        gb.add_box((ux - 0.9, uy, uz + 0.25), (0.75, 1.9, 0.16), "Fachada Branca", 0.4)


# Exact winding Riacho path shared between stream builder & stone-walkway culvert crossings
STREAM_PTS = [
    (-28.2, -37.8), (-23.8, -40.8), (-18.5, -43.8), (-13.0, -46.2),
    (-7.5, -49.8),  (-2.0, -53.2),  (4.0, -56.4),   (10.5, -58.8),
    (17.0, -61.2),  (23.8, -62.8),  (30.5, -64.4),  (37.5, -64.8),
    (43.5, -64.8),  (46.2, -64.6),
]


def build_real_koi_lake_stream_and_quiosque(gb, fdg_b, terrain_bvh):
    """Build the TRUE Forte do Golf Koi Pond + Winding Stream (Riacho) + Red-Brick Quiosque:
      - 100% continuous water connection (open stone-rim mouths at BOTH Koi Pond and western rock pool!)
      - NO wooden bridge (the pedra portuguesa walkway crosses cleanly over the stream!)
      - Shallow crystal water (no waist-deep sinking!)
    """
    # 1. Main Organic Koi Pond inside the NW half of the central oval loop!
    pond_xy = (-31.5, -35.5)
    loc_p, _, _, _ = terrain_bvh.ray_cast((pond_xy[0], pond_xy[1], 200.0), (0, 0, -1), 400.0)
    pz = (loc_p.z if loc_p else 21.5) + 0.08

    m_water = gb.mat("Lago")
    m_stone = gb.mat("Pedra")
    segs = 32
    ring_in, ring_out = [], []
    rx_base, ry_base = 7.4, 5.0
    yaw_pond = math.radians(-32.0)
    # Direction from Koi Pond center toward Riacho exit (-23.8, -40.8)
    exit_ang = math.atan2(-40.8 - pond_xy[1], -23.8 - pond_xy[0])
    ring_world_angs = []
    for i in range(segs):
        a = i * (2.0 * math.pi / segs)
        pinch = 1.0 + 0.14 * math.sin(a * 2.0 + 0.4) - 0.10 * math.cos(a * 3.0)
        lx, ly = math.cos(a) * rx_base * pinch, math.sin(a) * ry_base * pinch
        wx, wy = local_to_world((pond_xy[0], pond_xy[1], pz), yaw_pond, lx, ly, 0.0)[:2]
        ox, oy = local_to_world((pond_xy[0], pond_xy[1], pz), yaw_pond, lx * 1.14, ly * 1.14, 0.0)[:2]
        ring_world_angs.append(math.atan2(wy - pond_xy[1], wx - pond_xy[0]))
        ring_in.append(gb.bm.verts.new((wx, wy, pz + 0.04)))
        ring_out.append(gb.bm.verts.new((ox, oy, pz + 0.14)))
    center_v = gb.bm.verts.new((pond_xy[0], pond_xy[1], pz + 0.04))
    for i in range(segs):
        j = (i + 1) % segs
        try:
            f = gb.bm.faces.new((center_v, ring_in[i], ring_in[j]))
            f.material_index = m_water
            # Leave WIDE OPEN MOUTH where Riacho connects so ZERO stone divider cuts across the water!
            ang_diff = abs(((ring_world_angs[i] - exit_ang + math.pi) % (2.0 * math.pi)) - math.pi)
            if ang_diff > math.radians(24.0):
                fr = gb.bm.faces.new((ring_in[i], ring_out[i], ring_out[j], ring_in[j]))
                fr.material_index = m_stone
        except ValueError:
            pass

    # River pebble boulders clustered naturally around the Koi Pond edge (skipping the open Riacho mouth!)
    rng = random.Random(42)
    for i in range(28):
        a = i * (2.0 * math.pi / 28.0)
        pinch = 1.0 + 0.14 * math.sin(a * 2.0 + 0.4) - 0.10 * math.cos(a * 3.0)
        lx, ly = math.cos(a) * rx_base * pinch * 1.06, math.sin(a) * ry_base * pinch * 1.06
        bx, by = local_to_world((pond_xy[0], pond_xy[1], pz), yaw_pond, lx, ly, 0.0)[:2]
        b_ang = math.atan2(by - pond_xy[1], bx - pond_xy[0])
        if abs(((b_ang - exit_ang + math.pi) % (2.0 * math.pi)) - math.pi) < math.radians(28.0):
            continue
        gb.add_icosphere((bx, by, pz + 0.16), rng.uniform(0.22, 0.42), "Pedra", 1, (1.25, 1.0, 0.60))

    # Two cantilevered wooden viewing decks on opposite rims of the Koi Pond
    gb.add_box(local_to_world((pond_xy[0], pond_xy[1], pz), yaw_pond, -rx_base * 0.92, 0.0, 0.24), (2.8, 4.2, 0.24), "Deck", yaw_pond)
    gb.add_box(local_to_world((pond_xy[0], pond_xy[1], pz), yaw_pond,  0.0, ry_base * 0.92, 0.24), (4.0, 2.4, 0.24), "Deck", yaw_pond)

    # Central glowing stone fountain nozzle
    gb.add_cylinder((pond_xy[0], pond_xy[1], pz - 0.12), 0.72, 0.48, 0.36, 10, "Pedra")
    gb.add_cylinder((pond_xy[0], pond_xy[1], pz + 0.22), 0.30, 0.20, 0.12, 10, "Luz Fonte")

    # Colorful swimming Koi fish inside the Koi Pond!
    for kx, ky, ka, km in [
        (-33.5, -34.0, 0.4, "Koi Laranja"), (-30.0, -36.8, 1.4, "Koi Ouro"),
        (-28.5, -34.2, -0.7, "Koi Laranja"), (-34.2, -37.5, 2.1, "Koi Ouro"),
        (-31.8, -32.8, -1.9, "Koi Laranja"), (-29.2, -37.5, 0.8, "Koi Ouro"),
    ]:
        gb.add_box((kx, ky, pz + 0.06), (0.20, 0.62, 0.06), km, ka)

    # 2. Winding Stone-Edged Stream (Riacho) flowing continuously from INSIDE Koi Pond -> under pedra portuguesa walkway -> INSIDE western rock pool!
    gb.add_ribbon(STREAM_PTS, 2.3, terrain_bvh, "Lago", lift_z=0.05, curb_mat="Pedra", curb_w=0.45)

    # Terminal western rock pool cleanly in the lawn pocket (OPEN MOUTH facing incoming Riacho — zero stone divider!)
    ep = STREAM_PTS[-1]
    loc_e, _, _, _ = terrain_bvh.ray_cast((ep[0], ep[1], 200.0), (0, 0, -1), 400.0)
    ez = (loc_e.z if loc_e else 22.8) + 0.06
    in_ang = math.atan2(STREAM_PTS[-3][1] - ep[1], STREAM_PTS[-3][0] - ep[0])
    w_in, w_out = [], []
    w_segs = 20
    for i in range(w_segs):
        a = i * (2.0 * math.pi / w_segs)
        w_in.append(gb.bm.verts.new((ep[0] + math.cos(a) * 2.6, ep[1] + math.sin(a) * 2.6, ez + 0.03)))
        w_out.append(gb.bm.verts.new((ep[0] + math.cos(a) * 3.25, ep[1] + math.sin(a) * 3.25, ez + 0.12)))
    w_ctr = gb.bm.verts.new((ep[0], ep[1], ez + 0.03))
    for i in range(w_segs):
        j = (i + 1) % w_segs
        a = i * (2.0 * math.pi / w_segs)
        try:
            f = gb.bm.faces.new((w_ctr, w_in[i], w_in[j]))
            f.material_index = m_water
            if abs(((a - in_ang + math.pi) % (2.0 * math.pi)) - math.pi) > math.radians(36.0):
                fr = gb.bm.faces.new((w_in[i], w_out[i], w_out[j], w_in[j]))
                fr.material_index = m_stone
        except ValueError:
            pass

    # 3. Iconic Red-Brick Quiosque at EXACT FDG_NOVO TPX_Buildings_36 (-22.4, -30.3)!
    qx, qy = fdg_b.get("TPX_Buildings_36", (-22.4, -30.3))
    loc_q, _, _, _ = terrain_bvh.ray_cast((qx, qy, 200.0), (0, 0, -1), 400.0)
    qo = (qx, qy, loc_q.z if loc_q else 21.6)
    gb.add_cylinder((qo[0], qo[1], qo[2] - 0.10), 4.4, 4.4, 0.22, 8, "Piso")
    R_COL = 3.0
    for i in range(6):
        a = i * math.pi / 3.0
        px, py = qo[0] + math.cos(a) * R_COL, qo[1] + math.sin(a) * R_COL
        gb.add_cylinder((px, py, qo[2]), 0.36, 0.36, 0.34, 8, "Topo do muro")
        gb.add_cylinder((px, py, qo[2] + 0.32), 0.28, 0.28, 2.50, 8, "Tijolo")
        a2 = (i + 1) * math.pi / 3.0
        mx = qo[0] + (math.cos(a) + math.cos(a2)) * 0.5 * R_COL
        my = qo[1] + (math.sin(a) + math.sin(a2)) * 0.5 * R_COL
        bang = math.atan2(math.sin(a2) - math.sin(a), math.cos(a2) - math.cos(a))
        gb.add_box((mx, my, qo[2] + 2.92), (R_COL + 0.85, 0.20, 0.22), "Madeira Escura", bang)
        gb.add_icosphere((mx, my, qo[2] + 2.64), 0.62, "Trepadeira", 1, (1.75, 0.72, 0.72))
    gb.add_cylinder((qo[0], qo[1], qo[2] + 3.06), 4.3, 0.22, 1.50, 6, "Telhado")
    for bx, by, ba in [(qo[0] - 1.1, qo[1], 0.3), (qo[0] + 1.1, qo[1], math.pi + 0.3)]:
        gb.add_box((bx, by, qo[2] + 0.46), (0.58, 1.80, 0.10), "Madeira Escura", ba)
        gb.add_box((bx - math.cos(ba) * 0.25, by - math.sin(ba) * 0.25, qo[2] + 0.82), (0.10, 1.80, 0.52), "Madeira Escura", ba)

    return (pond_xy[0], pond_xy[1], pz + 0.32), pz


def build_sports_courts_separated(gb, fdg_b, terrain_bvh):
    """Build all 3 sports areas in their EXACT real-world separated zones (Image 4 & User's Image 5!):
      1) Quadra de Tênis + Pavilhão (TPX_Buildings_28) at NW (-88.5, 91.5)
      2) Campo Society + Pavilhão (TPX_Buildings_184) + Pista de Skate at CENTER-SE (32.5, -36.5) [where fake lake was!]
      3) Quadra Poliesportiva at FAR SE (87.5, -60.5) [completely separated by 58m & TPX_Roads_27!]
    """
    def add_fence_ring(origin, yaw, half_w, half_l, h=3.8, post_step=5.5, base_z=0.0, gate_sides=(1,)):
        corners = [(-half_w, -half_l), (half_w, -half_l), (half_w, half_l), (-half_w, half_l)]
        m_mesh = gb.mat("Alambrado")
        for side in range(4):
            a, b = corners[side], corners[(side + 1) % 4]
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            n = max(2, int(round(seg / post_step)))
            ang = math.atan2(b[1] - a[1], b[0] - a[0]) + yaw
            pts = [(a[0] + (b[0] - a[0]) * (k / n), a[1] + (b[1] - a[1]) * (k / n)) for k in range(n + 1)]
            for k in range(n):
                t_mid = (k + 0.5) / n
                is_gate = (side in gate_sides) and abs(t_mid - 0.5) < 0.14
                p0, p1 = pts[k], pts[k + 1]
                # Vertical fence post at p0
                gb.add_cylinder(local_to_world(origin, yaw, p0[0], p0[1], -0.2), 0.07, 0.07, h + 0.2, 6, "Metal Escuro")
                if is_gate:
                    # Gate frame post on far edge too
                    gb.add_cylinder(local_to_world(origin, yaw, p1[0], p1[1], -0.2), 0.07, 0.07, h + 0.2, 6, "Metal Escuro")
                    continue
                # Double-sided real chain-link fence panel (Alambrado) spanning p0 -> p1!
                w0_b = local_to_world(origin, yaw, p0[0], p0[1], base_z)
                w1_b = local_to_world(origin, yaw, p1[0], p1[1], base_z)
                w1_t = local_to_world(origin, yaw, p1[0], p1[1], h)
                w0_t = local_to_world(origin, yaw, p0[0], p0[1], h)
                v0 = gb.bm.verts.new(w0_b); v1 = gb.bm.verts.new(w1_b)
                v2 = gb.bm.verts.new(w1_t); v3 = gb.bm.verts.new(w0_t)
                try:
                    f = gb.bm.faces.new((v0, v1, v2, v3))
                    f.material_index = m_mesh
                except ValueError:
                    pass
                # Mid-height horizontal support rail
                mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
                panel_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                gb.add_box(local_to_world(origin, yaw, mx, my, base_z + (h - base_z) * 0.52), (panel_len, 0.055, 0.055), "Metal Escuro", ang)
            # Top continuous perimeter bar
            mx, my = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
            gb.add_box(local_to_world(origin, yaw, mx, my, h), (seg, 0.08, 0.08), "Metal Escuro", ang)

    # 1. QUADRA DE TÊNIS + PAVILHÃO — exact orientation matching Screenshot 5 & 6 (long axis parallel to Alameda, leveled plateau!)
    tq_xy = (-89.0, 94.0)
    tq_z = 16.88
    tq_o = (tq_xy[0], tq_xy[1], tq_z)
    tq_yaw = math.radians(17.0)  # long axis (ly) at screen angle -21 deg -> EXACT match to Screenshot 5!
    # Solid stone retaining foundation skirt embedded 3.6m deep into the hillside (ZERO floating edges!)
    gb.add_box(local_to_world(tq_o, tq_yaw, 0, 0, -1.86), (17.0, 33.6, 3.60), "Pedra", tq_yaw)
    # Flush green court apron & inner slate-blue playing surface
    gb.add_box(local_to_world(tq_o, tq_yaw, 0, 0, 0.02), (16.6, 33.2, 0.18), "Quadra verde", tq_yaw)
    gb.add_box(local_to_world(tq_o, tq_yaw, 0, 0, 0.13), (10.97, 23.77, 0.06), "Quadra azul", tq_yaw)
    # Crisp white aligned tennis court lines (doubles, singles, baselines, service boxes)
    for sx in (-5.48, -4.11, 4.11, 5.48):
        gb.add_box(local_to_world(tq_o, tq_yaw, sx, 0, 0.18), (0.10, 23.77, 0.03), "Marcação", tq_yaw)
    for sy in (-11.88, 11.88):
        gb.add_box(local_to_world(tq_o, tq_yaw, 0, sy, 0.18), (11.06, 0.10, 0.03), "Marcação", tq_yaw)
    for sy in (-6.40, 6.40):
        gb.add_box(local_to_world(tq_o, tq_yaw, 0, sy, 0.18), (8.22, 0.10, 0.03), "Marcação", tq_yaw)
    gb.add_box(local_to_world(tq_o, tq_yaw, 0, 0, 0.18), (0.10, 12.80, 0.03), "Marcação", tq_yaw)
    gb.add_box(local_to_world(tq_o, tq_yaw, 0, 0, 0.60), (12.4, 0.06, 0.85), "Metal Escuro", tq_yaw)
    gb.add_box(local_to_world(tq_o, tq_yaw, 0, 0, 1.06), (12.4, 0.10, 0.10), "Metal Branco", tq_yaw)
    for sx in (-6.2, 6.2):
        gb.add_cylinder(local_to_world(tq_o, tq_yaw, sx, 0, 0.10), 0.08, 0.08, 1.12, 6, "Metal Escuro")
    add_fence_ring(tq_o, tq_yaw, 8.2, 16.5, h=3.6, base_z=0.10, gate_sides=(1,))
    for sx in (-8.4, 8.4):
        for sy in (-10.0, 10.0):
            gb.add_cylinder(local_to_world(tq_o, tq_yaw, sx, sy, -0.2), 0.10, 0.07, 8.6, 6, "Metal Escuro")
            gb.add_box(local_to_world(tq_o, tq_yaw, sx * 0.96, sy, 8.45), (0.95, 0.35, 0.25), "Luz Quente", tq_yaw)
    # Terracotta-roofed viewing Pavilion flush along the NE/Alameda (+lx) long side of Tennis Court (exact Screenshot 5!)
    pav_o = local_to_world(tq_o, tq_yaw, 11.4, -3.5, 0.0)
    gb.add_box(local_to_world(pav_o, tq_yaw, 0, 0, -1.2), (5.0, 13.0, 2.55), "Pedra", tq_yaw)
    gb.add_box(local_to_world(pav_o, tq_yaw, 0, 0, 0.12), (4.8, 12.8, 0.16), "Piso", tq_yaw)
    gb.add_box(local_to_world(pav_o, tq_yaw, 0, -3.8, 1.48), (2.6, 3.4, 2.7), "Fachada Branca", tq_yaw)
    for sx in (-1.7, 1.7):
        for sy in (-5.0, -1.0, 2.4, 5.2):
            gb.add_cylinder(local_to_world(pav_o, tq_yaw, sx, sy, 0.15), 0.13, 0.13, 2.7, 6, "Madeira Escura")
    gb.add_box(local_to_world(pav_o, tq_yaw, 0, 0, 3.10), (5.6, 13.8, 0.55), "Telhado", tq_yaw)

    # 2. CAMPO SOCIETY + PAVILHÃO + PISTA DE SKATE FIGURE-8 (AMENDOIM) + PRAÇA DOS ADOLESCENTES!
    patch_z = 23.45
    sc_xy = (31.5, -38.5)
    sc_o = (sc_xy[0], sc_xy[1], patch_z + 0.02)
    sc_yaw = math.radians(2.0)  # long axis (ly) at screen angle -37 deg -> EXACT match to Screenshot 4!
    sk_o = local_to_world(sc_o, sc_yaw, 14.5, -3.5, 0.0)
    lobe1_xy = local_to_world(sk_o, sc_yaw, 0.0, -2.35, 0.0)[:2]  # Deep circular main bowl (R1=3.75m)
    lobe2_xy = local_to_world(sk_o, sc_yaw, 0.0,  2.35, 0.0)[:2]  # Connected smaller circular pocket (R2=2.85m)
    # Fill 100% of old removed-Lago terrain cutout with a gridded Grama 2 patch that cleanly depresses below BOTH lobes of the figure-8 Skate Bowl!
    m_g2 = gb.mat("Grama 2")
    grid_n = 30
    g_cx, g_cy, g_r = 34.5, -40.5, 27.5
    g_verts = []
    for iy in range(grid_n + 1):
        row = []
        wy = g_cy - g_r + (2.0 * g_r) * (iy / grid_n)
        for ix in range(grid_n + 1):
            wx = g_cx - g_r + (2.0 * g_r) * (ix / grid_n)
            d1 = math.hypot(wx - lobe1_xy[0], wy - lobe1_xy[1]) / 4.4
            d2 = math.hypot(wx - lobe2_xy[0], wy - lobe2_xy[1]) / 3.4
            d_bowl = min(d1, d2)
            gz = patch_z - 0.04
            if d_bowl < 1.25:
                t_b = max(0.0, min(1.0, (1.25 - d_bowl) / 0.35))
                gz -= 1.65 * (t_b * t_b * (3.0 - 2.0 * t_b))
            row.append(gb.bm.verts.new((wx, wy, gz)))
        g_verts.append(row)
    for iy in range(grid_n):
        for ix in range(grid_n):
            cx_q = g_cx - g_r + (2.0 * g_r) * ((ix + 0.5) / grid_n)
            cy_q = g_cy - g_r + (2.0 * g_r) * ((iy + 0.5) / grid_n)
            if math.hypot(cx_q - g_cx, cy_q - g_cy) <= g_r:
                try:
                    f = gb.bm.faces.new((g_verts[iy][ix], g_verts[iy][ix + 1], g_verts[iy + 1][ix + 1], g_verts[iy + 1][ix]))
                    f.material_index = m_g2
                except ValueError:
                    pass
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, 0, -0.50), (18.2, 27.6, 1.25), "Pedra", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, 0, 0.16), (17.5, 27.0, 0.18), "Grama Society", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, 0, 0.27), (15.8, 0.15, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, -7.9, 0, 0.27), (0.15, 25.0, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw,  7.9, 0, 0.27), (0.15, 25.0, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, -12.5, 0.27), (15.8, 0.15, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0,  12.5, 0.27), (15.8, 0.15, 0.03), "Marcação", sc_yaw)
    for sx in (-8.8, 8.8):
        gb.add_box(local_to_world(sc_o, sc_yaw, sx, 0, 0.56), (0.24, 27.2, 0.92), "Madeira Escura", sc_yaw)
    for sy in (-13.55, 13.55):
        gb.add_box(local_to_world(sc_o, sc_yaw, 0, sy, 0.56), (17.8, 0.24, 0.92), "Madeira Escura", sc_yaw)
    add_fence_ring(sc_o, sc_yaw, 8.85, 13.6, h=4.8, base_z=0.98, gate_sides=(3,))
    for sy in (-12.2, 12.2):
        gb.add_box(local_to_world(sc_o, sc_yaw, -2.1, sy, 1.28), (0.11, 0.11, 2.2), "Metal Branco", sc_yaw)
        gb.add_box(local_to_world(sc_o, sc_yaw,  2.1, sy, 1.28), (0.11, 0.11, 2.2), "Metal Branco", sc_yaw)
        gb.add_box(local_to_world(sc_o, sc_yaw,  0.0, sy, 2.38), (4.30, 0.11, 0.11), "Metal Branco", sc_yaw)

    # Pavilhão do Campo Society flush along the TOP-RIGHT (-lx) long side facing Riacho/Oval (exact Screenshot 4!)
    sp_o = local_to_world(sc_o, sc_yaw, -11.9, -1.5, 0.0)
    gb.add_box(local_to_world(sp_o, sc_yaw, 0, 0, 0.08), (4.6, 10.6, 0.30), "Piso", sc_yaw)
    gb.add_box(local_to_world(sp_o, sc_yaw, 0, -2.4, 1.44), (2.6, 3.2, 2.6), "Fachada Branca", sc_yaw)
    for sx in (-1.8, 1.8):
        for sy in (-4.4, 0.2, 4.4):
            gb.add_cylinder(local_to_world(sp_o, sc_yaw, sx, sy, 0.12), 0.12, 0.12, 2.6, 6, "Madeira Escura")
    gb.add_box(local_to_world(sp_o, sc_yaw, 0, 0, 3.04), (5.6, 11.8, 0.55), "Telhado", sc_yaw)

    # TRUE SUNKEN FIGURE-8 (PEANUT) CONCRETE SKATE BOWL — faithful to real photo (deep circular main bowl + connected pocket + wide deck + coping + hedge!)
    z_deck = sc_o[2] + 0.06
    bowl_depth = 1.18
    n_ang = 48
    n_curve = 6

    def peanut_lip_r(theta):
        """Smooth asymmetric figure-8 / peanut radial contour in sk_o local frame (larger deep circle at -ly, smaller pocket at +ly, pinched waist at ly=0!)."""
        s = math.sin(theta)  # -1 toward deep lobe (-ly), +1 toward smaller lobe (+ly)
        c = math.cos(theta)  # +/-1 at waist (+/-lx)
        # Smoothly blend lobe radii + waist pinch matching the real photo!
        base = 4.95 - 0.65 * s             # ~5.6m on deep side (-ly), ~4.3m on pocket side (+ly)
        waist = 1.0 - 0.44 * (c * c) ** 1.35  # crisp concave hip/waist on the sides!
        return base * waist

    m_skate = gb.mat("Concreto Skate")
    rings = []
    # Ring 0: wide smooth concrete deck apron around the figure-8 bowl
    deck_ring = []
    for i in range(n_ang):
        a = i * (2.0 * math.pi / n_ang)
        rad = peanut_lip_r(a) + 2.05
        # Keep deck neatly straight along Campo Society's edge (-lx)
        lx, ly = math.cos(a) * rad, math.sin(a) * rad
        lx = max(-4.85, lx)
        wx, wy = local_to_world(sk_o, sc_yaw, lx, ly, 0.0)[:2]
        deck_ring.append(gb.bm.verts.new((wx, wy, z_deck)))
    rings.append(deck_ring)

    # Ring 1: figure-8 lip edge (with continuous tubular steel coping!)
    lip_pts = []
    lip_ring = []
    for i in range(n_ang):
        a = i * (2.0 * math.pi / n_ang)
        rad = peanut_lip_r(a)
        lx, ly = math.cos(a) * rad, math.sin(a) * rad
        wx, wy = local_to_world(sk_o, sc_yaw, lx, ly, 0.0)[:2]
        lip_pts.append((wx, wy))
        lip_ring.append(gb.bm.verts.new((wx, wy, z_deck)))
    rings.append(lip_ring)

    # Rings 2..7: 6 smooth concave quarter-pipe transition steps down to flat peanut floor!
    for k in range(1, n_curve + 1):
        u = 1.0 - (k / n_curve)  # 1 at lip -> 0 at floor
        ring = []
        for i in range(n_ang):
            a = i * (2.0 * math.pi / n_ang)
            r_lip_a = peanut_lip_r(a)
            r_floor_a = r_lip_a * 0.56
            rad = r_floor_a + (r_lip_a - r_floor_a) * u
            # Slightly deeper in the main circle (-ly) than the pocket (+ly)
            local_depth = bowl_depth * (1.0 - 0.14 * max(0.0, math.sin(a)))
            z_ring = (z_deck - local_depth) + local_depth * (u ** 1.45)
            lx, ly = math.cos(a) * rad, math.sin(a) * rad
            wx, wy = local_to_world(sk_o, sc_yaw, lx, ly, 0.0)[:2]
            ring.append(gb.bm.verts.new((wx, wy, z_ring)))
        rings.append(ring)

    for r_i in range(len(rings) - 1):
        ra, rb = rings[r_i], rings[r_i + 1]
        for i in range(n_ang):
            j = (i + 1) % n_ang
            try:
                f = gb.bm.faces.new((ra[i], ra[j], rb[j], rb[i]))
                f.material_index = m_skate
            except ValueError:
                pass

    # Flat bottom floor closing the figure-8 basin + central drain grate in the deep circular lobe!
    center_v = gb.bm.verts.new((sk_o[0], sk_o[1], z_deck - bowl_depth * 0.96))
    inner_ring = rings[-1]
    for i in range(n_ang):
        j = (i + 1) % n_ang
        try:
            f = gb.bm.faces.new((center_v, inner_ring[i], inner_ring[j]))
            f.material_index = m_skate
        except ValueError:
            pass
    gb.add_cylinder((lobe1_xy[0], lobe1_xy[1], z_deck - bowl_depth), 0.30, 0.30, 0.05, 10, "Metal Escuro")

    # Outer concrete foundation skirt around deck apron
    outer_bot = []
    for v in deck_ring:
        outer_bot.append(gb.bm.verts.new((v.co.x, v.co.y, z_deck - 0.65)))
    for i in range(n_ang):
        j = (i + 1) % n_ang
        try:
            f = gb.bm.faces.new((outer_bot[i], outer_bot[j], deck_ring[j], deck_ring[i]))
            f.material_index = m_skate
        except ValueError:
            pass

    # Continuous tubular dark steel coping rail tracing the exact figure-8 rim!
    for i in range(n_ang):
        p0x, p0y = lip_pts[i]
        p1x, p1y = lip_pts[(i + 1) % n_ang]
        seg_l = math.hypot(p1x - p0x, p1y - p0y)
        ang_c = math.atan2(p1y - p0y, p1x - p0x)
        gb.add_box(((p0x + p1x) * 0.5, (p0y + p1y) * 0.5, z_deck + 0.045), (seg_l + 0.04, 0.12, 0.10), "Metal Escuro", ang_c)

    # Low clipped hedge strip separating the skate apron from Campo Society's fence (exact match to photo!)
    gb.add_box(local_to_world(sc_o, sc_yaw, 9.45, -3.5, 0.42), (0.65, 13.5, 0.72), "Sebe", sc_yaw)

    # PRAÇA DOS ADOLESCENTES right in front of the Skate Bowl (circular pedra portuguesa plaza + curved concrete benches + bollard!)
    pr_o = local_to_world(sc_o, sc_yaw, 22.8, -5.2, 0.0)
    loc_pr, _, _, _ = terrain_bvh.ray_cast((pr_o[0], pr_o[1], 200.0), (0, 0, -1), 400.0)
    prz = loc_pr.z if loc_pr else z_deck - 0.12
    gb.add_cylinder((pr_o[0], pr_o[1], prz - 0.12), 4.4, 4.4, 0.24, 16, "Piso")
    # 3 curved concrete/stone plaza benches facing the center of the plaza (exact match to skate photo!)
    for bi in range(3):
        ba = sc_yaw + math.radians(-50.0 + bi * 55.0)
        bx = pr_o[0] + math.cos(ba) * 3.25
        by = pr_o[1] + math.sin(ba) * 3.25
        gb.add_box((bx, by, prz + 0.48), (0.68, 2.35, 0.14), "Topo do muro", ba)
        for off in (-0.80, 0.80):
            gb.add_box((bx - math.sin(ba) * off, by + math.cos(ba) * off, prz + 0.22), (0.50, 0.26, 0.40), "Pedra", ba)
    # Plaza bollard light & low trimmed hedge accent
    gb.add_cylinder((pr_o[0] - 1.8, pr_o[1] + 1.8, prz + 0.06), 0.11, 0.10, 0.92, 6, "Metal Escuro")
    gb.add_cylinder((pr_o[0] - 1.8, pr_o[1] + 1.8, prz + 0.98), 0.10, 0.10, 0.16, 6, "Luz Quente")

    # 3. QUADRA POLIESPORTIVA — exact horizontal alignment parallel to Alameda matching Screenshot 4 & 6!
    pq_xy = (92.0, -61.5)
    pq_z = 25.95
    pq_o = (pq_xy[0], pq_xy[1], pq_z)
    pq_yaw = math.radians(55.0)  # long axis (ly) 100% parallel to bottom Alameda road -> EXACT match to Screenshot 4!
    gb.add_box(local_to_world(pq_o, pq_yaw, 0, 0, -1.10), (17.8, 25.8, 2.35), "Pedra", pq_yaw)
    gb.add_box(local_to_world(pq_o, pq_yaw, 0, 0, 0.12), (17.2, 25.2, 0.18), "Quadra verde", pq_yaw)
    gb.add_cylinder((pq_o[0], pq_o[1], pq_o[2] + 0.22), 3.1, 3.1, 0.04, 16, "Quadra terracota")
    for sx in (-7.2, 7.2):
        gb.add_box(local_to_world(pq_o, pq_yaw, sx, 0, 0.25), (0.12, 22.0, 0.03), "Marcação", pq_yaw)
    for sy in (-11.0, 0.0, 11.0):
        gb.add_box(local_to_world(pq_o, pq_yaw, 0, sy, 0.25), (14.52, 0.12, 0.03), "Marcação", pq_yaw)
    for sy in (-10.6, 10.6):
        sgn = -1 if sy < 0 else 1
        gb.add_box(local_to_world(pq_o, pq_yaw, 0, sy * 0.88, 0.23), (14.2, 3.4, 0.04), "Quadra terracota", pq_yaw)
        gb.add_box(local_to_world(pq_o, pq_yaw, -1.5, sy, 1.22), (0.10, 0.10, 2.1), "Metal Branco", pq_yaw)
        gb.add_box(local_to_world(pq_o, pq_yaw,  1.5, sy, 1.22), (0.10, 0.10, 2.1), "Metal Branco", pq_yaw)
        gb.add_box(local_to_world(pq_o, pq_yaw,  0.0, sy, 2.27), (3.10, 0.10, 0.10), "Metal Branco", pq_yaw)
        gb.add_cylinder(local_to_world(pq_o, pq_yaw, 0.0, sy + sgn * 0.9, 0.18), 0.11, 0.10, 3.85, 6, "Metal Escuro")
        gb.add_box(local_to_world(pq_o, pq_yaw, 0.0, sy + sgn * 0.15, 3.62), (1.85, 0.08, 1.15), "Metal Branco", pq_yaw)
        gb.add_cylinder(local_to_world(pq_o, pq_yaw, 0.0, sy - sgn * 0.25, 3.22), 0.26, 0.26, 0.06, 8, "Cone Laranja")
    add_fence_ring(pq_o, pq_yaw, 8.5, 12.5, h=4.2, base_z=0.14, gate_sides=(1, 3))


def build_plazas_playgrounds_portaria_and_markings(gb, fdg_b, terrain_bvh, route_blender):
    # 1. Praça das Orquídeas (-94, 42)
    oq_xy = (-94.0, 42.0)
    loc, _, _, _ = terrain_bvh.ray_cast((oq_xy[0], oq_xy[1], 200.0), (0, 0, -1), 400.0)
    oq = (oq_xy[0], oq_xy[1], loc.z if loc else 19.6)
    gb.add_cylinder((oq[0], oq[1], oq[2] - 0.10), 6.0, 6.0, 0.22, 8, "Piso")
    for i in range(8):
        if i == 0:
            continue
        a, a2 = i * math.pi / 4.0, (i + 1) * math.pi / 4.0
        mx = oq[0] + (math.cos(a) + math.cos(a2)) * 0.5 * 4.7
        my = oq[1] + (math.sin(a) + math.sin(a2)) * 0.5 * 4.7
        ang = math.atan2(math.sin(a2) - math.sin(a), math.cos(a2) - math.cos(a))
        gb.add_box((mx, my, oq[2] + 0.45), (3.6, 0.55, 0.14), "Madeira Escura", ang)
        gb.add_box((mx, my, oq[2] + 0.92), (3.6, 0.42, 0.12), "Madeira Escura", ang)
        gb.add_box((mx, my, oq[2] + 2.35), (3.8, 1.35, 0.14), "Metal Escuro", ang)
        for p_off in (-1.0, 0.0, 1.0):
            px, py = mx + math.cos(ang) * p_off, my + math.sin(ang) * p_off
            gb.add_cylinder((px, py, oq[2] + 0.98), 0.14, 0.18, 0.24, 6, "Vaso Terracota")
            gb.add_icosphere((px, py, oq[2] + 1.34), 0.22, "Folha Palmeira", 1)

    # 2. Parquinhos 1, 2, 3
    for px, py in [(-74.0, 52.0), (-112.0, 82.0), (107.5, -81.0)]:
        loc, _, _, _ = terrain_bvh.ray_cast((px, py, 200.0), (0, 0, -1), 400.0)
        pz = loc.z if loc else 20.0
        gb.add_cylinder((px, py, pz - 0.10), 5.2, 5.2, 0.22, 12, "Borracha Parque")
        for dx in (-0.9, 0.9):
            for dy in (-0.9, 0.9):
                gb.add_cylinder((px + dx, py + dy, pz), 0.09, 0.09, 2.8, 6, "Madeira Escura")
        gb.add_box((px, py, pz + 1.35), (2.0, 2.0, 0.18), "Brinquedo Azul")
        gb.add_cylinder((px, py, pz + 2.75), 1.65, 0.12, 1.1, 4, "Brinquedo Vermelho")
        gb.add_box((px + 2.0, py, pz + 0.72), (2.4, 0.65, 0.12), "Brinquedo Amarelo", 0.0, math.radians(26))

    # 3. Portaria / Entrada at EXACT FDG_NOVO TPX_Buildings_43 (40.2, 10.7) & 44 (27.8, 23.0) (outside NE Alameda!)
    ent_xy = fdg_b.get("TPX_Buildings_44", (27.8, 23.0))
    loc_e, _, _, _ = terrain_bvh.ray_cast((ent_xy[0], ent_xy[1], 200.0), (0, 0, -1), 400.0)
    ent = (ent_xy[0], ent_xy[1], loc_e.z if loc_e else 21.0)
    ent_yaw = math.radians(-48.0)
    gb.add_box(local_to_world(ent, ent_yaw, 0, 0, 1.65), (4.2, 8.2, 3.3), "Clube", ent_yaw)
    gb.add_box(local_to_world(ent, ent_yaw, 0, 0, 3.35), (5.0, 9.2, 0.45), "Faixa Clube", ent_yaw)
    gb.add_box(local_to_world(ent, ent_yaw, -0.8, 0, 3.85), (7.0, 10.6, 0.55), "Clube", ent_yaw)
    gb.add_cylinder(local_to_world(ent, ent_yaw, -4.0, 2.8, 0.0), 0.22, 0.05, 0.65, 6, "Cone Laranja")

    # 4. Yellow painted road stripes & pedestrian bollard lights along NE Alameda (Payload Road!)
    for i in range(len(route_blender) - 1):
        if i % 2 == 1:
            continue
        a, b = route_blender[i], route_blender[i + 1]
        mx, my, mz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5
        dx, dy = b[0] - a[0], b[1] - a[1]
        seg = math.hypot(dx, dy)
        ang = math.atan2(dy, dx)
        gb.add_box((mx, my, mz + 0.07), (seg * 0.70, 0.20, 0.04), "Faixa Amarela", ang)
        if i % 4 == 0:
            nx, ny = dy / max(seg, 1e-4), -dx / max(seg, 1e-4)
            bx, by = mx + nx * 4.6, my + ny * 4.6
            loc_b, _, _, _ = terrain_bvh.ray_cast((bx, by, 200.0), (0, 0, -1), 400.0)
            if loc_b:
                gb.add_cylinder((bx, by, loc_b.z), 0.10, 0.09, 0.85, 6, "Metal Escuro")
                gb.add_cylinder((bx, by, loc_b.z + 0.85), 0.09, 0.09, 0.16, 6, "Luz Quente")


def build_tropical_palms(gb, terrain_bvh):
    palm_spots = [
        (-32.5, 15.5, 11.5), (-48.0, 39.0, 12.0), (-75.0, 16.0, 10.5), (-32.0, 5.0, 11.0),
        (-24.0, 42.0, 12.5), (-5.0, 32.0, 11.0), (-95.5, 43.2, 13.0), (-92.5, 40.8, 12.5),
        (-74.0, 110.0, 11.5), (-56.0, 96.0, 12.0), (-36.0, 76.0, 11.0), (-18.0, 58.0, 12.0),
        (2.0, 35.0, 11.5), (14.0, 11.0, 12.5), (34.0, -12.0, 11.0), (58.0, -28.0, 12.0),
        (78.0, -40.0, 11.5), (104.0, -56.0, 11.0), (126.0, -72.0, 12.0),
        # Around real Koi Pond & Quiosque (-31, -35)!
        (-42.0, -32.0, 11.0), (-18.0, -24.0, 10.5), (-26.0, -48.0, 10.0),
        # Around Tennis, Society & Poliesportiva (clear of Pavilions & Courts!)
        (-67.5, 87.5, 11.5), (-102.0, 104.0, 10.5), (16.0, -24.0, 11.0), (62.0, -52.0, 11.5),
        (106.0, -54.0, 10.5),
        # Flanking Tower Lobbies
        (-125.0, 96.0, 10.5), (-115.0, 32.0, 11.0), (-86.0, -22.0, 11.5), (-40.0, -64.0, 10.5),
        (16.0, -74.0, 11.0), (76.0, -84.0, 10.5), (138.0, -98.0, 11.0),
    ]
    palm_crowns = []  # flat Unity floats: x, y, z, scale (for curved feathery alpha-cutout fronds!)
    for px, py, h in palm_spots:
        loc, _, _, _ = terrain_bvh.ray_cast((px, py, 200.0), (0, 0, -1), 400.0)
        if not loc:
            continue
        pz = loc.z
        # Ringed tapered palm trunk (CascaPalmeira.png!)
        gb.add_cylinder((px, py, pz - 0.35), 0.32, 0.17, h + 0.35, 8, "Tronco Palmeira")
        gb.add_icosphere((px, py, pz + h + 0.15), 0.42, "Tronco Palmeira", 1, (1.0, 1.0, 0.85))
        u = blender_to_unity((px, py, pz + h + 0.25))
        palm_crowns.extend((round(u[0], 2), round(u[1], 2), round(u[2], 2), round(h / 11.0, 2)))
    return palm_crowns


def build_garden_vegetation(terrain_bvh, all_road_chains, clear_zones):
    """Place rich tropical condominium garden vegetation observed in IMG_3519 / IMG_3520:
      type 0 = Flowering tropical shrub (pink blossoms)
      type 1 = Variegated strappy garden clump (lining walkways)
      type 2 = Sculptural silvery-green Agave rosette (Casa Clube & lobbies)
      type 3 = Magenta-green Bromeliad rosette (garden beds & plazas)
    Returns flat Unity array: [x, y, z, scale, type, ...]
    """
    shrubs = []
    rng = random.Random(2026)

    def blocked(x, y):
        for zx, zy, zr in clear_zones:
            # Allow plants right around the edges of plazas & Koi pond, just never inside courts/pools!
            if math.hypot(x - zx, y - zy) < zr * 0.72:
                return True
        if -79.0 < x < -31.0 and 0.0 < y < 38.0:  # Pools
            return True
        return False

    def add_plant(x, y, scale, ptype):
        loc, _, _, _ = terrain_bvh.ray_cast((x, y, 200.0), (0, 0, -1), 400.0)
        if not loc:
            return
        u = blender_to_unity((x, y, loc.z - 0.04))
        shrubs.extend((round(u[0], 2), round(u[1], 2), round(u[2], 2), round(scale, 2), ptype))

    # 1. Iconic Agave & Bromeliad beds around Casa Clube entrance, Tower lobbies & Praça das Orquídeas (IMG_3519_09 / IMG_3520_19!)
    curated_beds = [
        # Casa Clube entrance & walkway bends
        (-28.0, 24.0, 1.15, 2), (-25.5, 22.5, 1.05, 2), (-23.0, 21.0, 1.20, 2),
        (-19.0, 26.0, 0.95, 3), (-17.5, 24.5, 1.05, 1), (-15.0, 23.0, 1.10, 0),
        (-34.0, 2.0, 1.10, 2), (-31.5, 0.5, 0.95, 3), (-29.0, -3.5, 1.15, 0),
        # Koi Pond & Riacho lush tropical banks (safely outside water & stone rim!)
        (-40.5, -33.5, 1.25, 0), (-36.5, -42.5, 1.10, 1), (-20.5, -36.5, 1.05, 3),
        (-14.5, -41.5, 1.15, 1), (-5.5, -45.5, 1.20, 0), (6.0, -52.5, 1.10, 1),
        (19.0, -57.5, 1.15, 0), (35.0, -61.0, 1.05, 1), (48.5, -60.5, 1.15, 3),
        # Around Tennis Pavilhão & Society Pavilhão & Skate Bowl perimeter
        (-71.5, 92.0, 1.15, 0), (-73.0, 98.0, 1.05, 1), (-99.0, 88.0, 1.20, 0),
        (14.5, -39.0, 1.15, 0), (22.0, -28.0, 1.10, 1), (51.5, -45.5, 1.10, 0),
        (46.0, -51.0, 1.05, 1), (78.0, -65.0, 1.15, 0), (105.0, -58.0, 1.10, 0),
        # Praça das Orquídeas & Parquinhos
        (-88.0, 44.0, 1.10, 3), (-99.0, 40.0, 1.20, 0), (-71.0, 56.0, 1.05, 1),
        (-110.0, 76.0, 1.15, 0), (104.0, -76.0, 1.10, 0),
    ]
    for x, y, s, pt in curated_beds:
        add_plant(x, y, s, pt)

    # 2. Lush flowering shrubs & variegated strappy clumps lining the FDG_NOVO walkways (IMG_3519_06 / IMG_3520_04!)
    road_pts = []
    for ch in all_road_chains:
        for i in range(len(ch) - 1):
            ax, ay = ch[i]; bx, by = ch[i + 1]
            seg = math.hypot(bx - ax, by - ay)
            if seg < 0.8:
                continue
            nx, ny = -(by - ay) / seg, (bx - ax) / seg
            steps = max(1, int(seg / 9.5))
            for s in range(steps):
                t = (s + 0.5) / steps
                px, py = ax + (bx - ax) * t, ay + (by - ay) * t
                if abs(px) > 160 or abs(py) > 135:
                    continue
                side = 1.0 if rng.random() < 0.5 else -1.0
                off = rng.uniform(2.6, 5.2) * side
                gx, gy = px + nx * off, py + ny * off
                road_pts.append((gx, gy))

    rng.shuffle(road_pts)
    placed = []
    for gx, gy in road_pts:
        if len(shrubs) // 5 >= 340:
            break
        if blocked(gx, gy):
            continue
        # Ensure not standing on any road surface
        on_road = False
        for ch in all_road_chains:
            for p in ch[::2]:
                if (p[0] - gx) ** 2 + (p[1] - gy) ** 2 < 5.2:
                    on_road = True
                    break
            if on_road:
                break
        if on_road:
            continue
        if any((gx - px) ** 2 + (gy - py) ** 2 < 9.0 for px, py in placed):
            continue
        placed.append((gx, gy))
        r = rng.random()
        ptype = 0 if r < 0.42 else (1 if r < 0.78 else (2 if r < 0.90 else 3))
        scale = rng.uniform(0.85, 1.35) if ptype == 0 else rng.uniform(0.75, 1.18)
        add_plant(gx, gy, scale, ptype)

    print(f"Placed {len(shrubs)//5} tropical garden plants (shrubs, strappy clumps, agaves, bromeliads).")
    return shrubs


def trace_alameda_payload_route(roads, terrain_bvh):
    """Build smooth 61-waypoint Payload route directly along the exact FDG_NOVO NE Alameda road!"""
    # Collect all XY points on the NE side of Alameda (TPX_Roads_12 & TPX_Roads_28)
    ne_pts = []
    for r in roads:
        if r["name"] not in ALAMEDA_ROADS:
            continue
        for ch in r["chains"]:
            for i in range(len(ch) - 1):
                ax, ay = ch[i]; bx, by = ch[i + 1]
                steps = max(1, int(math.hypot(bx - ax, by - ay) / 2.0))
                for s in range(steps + 1):
                    t = s / steps
                    x, y = ax + (bx - ax) * t, ay + (by - ay) * t
                    # NE Alameda lies above diagonal from (-125, 95) to (135, -105)
                    if (x - (-125.0)) * 200.0 + (y - 95.0) * 260.0 > 6000.0:
                        ne_pts.append((x, y))

    # Guide targets from NW (near Bloco A / Quadra de Tênis) to SE (near Bloco G)
    guides = [
        (-82.0, 123.5), (-73.0, 117.5), (-64.0, 110.5), (-55.0, 103.5), (-46.0, 96.0),
        (-38.0, 88.5), (-31.0, 80.5), (-24.5, 72.5), (-17.5, 65.0), (-10.5, 58.0),
        (-3.0, 51.0), (4.0, 43.5), (9.5, 34.5), (14.0, 25.0), (18.5, 15.5),
        (23.5, 6.5), (30.5, -1.0), (38.5, -7.5), (46.5, -14.0), (54.5, -20.0),
        (63.0, -25.8), (72.0, -30.8), (81.0, -35.2), (90.0, -40.5), (98.5, -46.2),
        (107.0, -51.8), (115.5, -57.2), (124.5, -62.8), (133.5, -68.8), (141.5, -75.5),
    ]
    # Snap every guide target straight onto the exact nearest vertex of FDG_NOVO's NE Alameda (radius 24m)!
    pts2d = []
    for gx, gy in guides:
        near = [(x, y) for x, y in ne_pts if math.hypot(x - gx, y - gy) <= 24.0]
        if near:
            best = min(near, key=lambda p: math.hypot(p[0] - gx, p[1] - gy))
            pts2d.append(best)
        else:
            pts2d.append((gx, gy))

    for _ in range(2):
        nxt = [pts2d[0]]
        for i in range(1, len(pts2d) - 1):
            nxt.append((
                0.25 * pts2d[i - 1][0] + 0.5 * pts2d[i][0] + 0.25 * pts2d[i + 1][0],
                0.25 * pts2d[i - 1][1] + 0.5 * pts2d[i][1] + 0.25 * pts2d[i + 1][1],
            ))
        nxt.append(pts2d[-1])
        pts2d = nxt

    dense = []
    for i in range(len(pts2d) - 1):
        ax, ay = pts2d[i]; bx, by = pts2d[i + 1]
        steps = max(1, int(round(math.hypot(bx - ax, by - ay) / 5.0)))
        for s in range(steps):
            t = s / steps
            x, y = ax + (bx - ax) * t, ay + (by - ay) * t
            loc, _, _, _ = terrain_bvh.ray_cast((x, y, 200.0), (0, 0, -1), 400.0)
            dense.append((x, y, loc.z if loc else 20.0))
    lx, ly = pts2d[-1]
    loc, _, _, _ = terrain_bvh.ray_cast((lx, ly, 200.0), (0, 0, -1), 400.0)
    dense.append((lx, ly, loc.z if loc else 20.0))

    z_smooth = []
    for i in range(len(dense)):
        lo, hi = max(0, i - 1), min(len(dense) - 1, i + 1)
        avg_z = sum(dense[j][2] for j in range(lo, hi + 1)) / (hi - lo + 1)
        z_smooth.append((dense[i][0], dense[i][1], max(dense[i][2], avg_z) + 0.06))

    route_u = [vec_dict(blender_to_unity(p)) for p in z_smooth]
    return route_u, z_smooth


def yaw_unity_towards(from_u, to_u):
    return round(math.degrees(math.atan2(to_u[0] - from_u[0], to_u[2] - from_u[2])), 2)


def make_spawn_cluster(bvh, center_xy, look_target_xy, offsets):
    spawns = []
    t_loc, _, _, _ = bvh.ray_cast((look_target_xy[0], look_target_xy[1], 200.0), (0, 0, -1), 400.0)
    target_u = blender_to_unity((look_target_xy[0], look_target_xy[1], t_loc.z if t_loc else 20.0))
    fx, fy = look_target_xy[0] - center_xy[0], look_target_xy[1] - center_xy[1]
    fl = math.hypot(fx, fy) or 1.0
    fx /= fl; fy /= fl
    rx, ry = fy, -fx
    for fwd_off, side_off in offsets:
        bx, by = center_xy[0] + fx * fwd_off + rx * side_off, center_xy[1] + fy * fwd_off + ry * side_off
        loc, _, _, _ = bvh.ray_cast((bx, by, 200.0), (0, 0, -1), 400.0)
        if loc is None:
            continue
        pos_u = blender_to_unity((bx, by, loc.z + 0.12))
        spawns.append({"pos": vec_dict(pos_u), "yaw": yaw_unity_towards(pos_u, target_u)})
    return spawns


def sample_grass_tufts(terrain, road_polylines, clear_zones):
    me = terrain.data
    mw = terrain.matrix_world
    rng = random.Random(2026)

    # Quick grid to avoid placing grass tufts on exact FDG_NOVO paved roads/paths
    road_cells = set()
    for pts in road_polylines:
        for i in range(len(pts) - 1):
            ax, ay = pts[i]; bx, by = pts[i + 1]
            steps = max(1, int(math.hypot(bx - ax, by - ay) / 1.5))
            for s in range(steps + 1):
                t = s / steps
                gx, gy = int(round((ax + (bx - ax) * t) / 2.5)), int(round((ay + (by - ay) * t) / 2.5))
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        road_cells.add((gx + ox, gy + oy))

    tufts = []
    for p in me.polygons:
        mname = me.materials[p.material_index].name
        if not mname.startswith("Grama"):
            continue
        c = mw @ p.center
        if c.x < -165 or c.x > 175 or c.y < -130 or c.y > 140 or p.normal.z < 0.78:
            continue
        if (int(round(c.x / 2.5)), int(round(c.y / 2.5))) in road_cells:
            continue
        if any(math.hypot(c.x - zx, c.y - zy) < zr for zx, zy, zr in clear_zones):
            continue
        n = 2 if p.area > 7.5 else (1 if rng.random() < 0.72 else 0)
        verts = [mw @ me.vertices[vi].co for vi in p.vertices]
        for _ in range(n):
            v = verts[rng.randrange(len(verts))]
            w = rng.uniform(0.15, 0.70)
            px = c.x * (1 - w) + v.x * w
            py = c.y * (1 - w) + v.y * w
            pz = c.z * (1 - w) + v.z * w
            u = blender_to_unity((px, py, pz))
            tufts.extend((round(u[0], 2), round(u[1], 2), round(u[2], 2)))
    return tufts


def run_build(json_out: Path, blend_out: Path):
    terrain = bpy.data.objects["Terreno contínuo com vias e pisos"]
    terrain_bvh = mathutils.bvhtree.BVHTree.FromObject(terrain, bpy.context.evaluated_depsgraph_get())

    # 1. DELETE THE OLD WRONG GIANT LAGO from Mapa reconstruído.blend!
    old_lago = bpy.data.objects.get("Lago")
    if old_lago:
        bpy.data.objects.remove(old_lago, do_unlink=True)
        print("Removed oversized wrong Lago object from base blend!")

    # 2. Load exact FDG_NOVO road network & building anchors!
    fdg_roads, fdg_b = load_fdg_network()
    all_road_chains = [ch for r in fdg_roads for ch in r["chains"]]

    # Gather tower centers so base terrain keeps stone plazas directly under towers
    tower_centers = []
    for letter in "ABCDEFG":
        ref_obj = bpy.data.objects.get(f"Bloco {letter}")
        if ref_obj:
            o, _, _, _ = estimate_object_frame(ref_obj, terrain_bvh)
            tower_centers.append((o[0], o[1]))

    # Clean old misaligned Via/Piso/Pedra/Quadra patches on base terrain so FDG_NOVO exact roads & courts are 100% crisp!
    clean_base_terrain_materials(terrain, tower_centers)

    # Grade dead-flat leveled plateaus in base terrain mesh under all 3 sports courts (ZERO floating, ZERO dirt poking through!)
    flatten_terrain_plateau(terrain, (-89.0,  94.0), math.radians(17.0), 14.8, 18.2, 16.82, margin=9.5)  # Quadra de Tênis + Pavilhão
    flatten_terrain_plateau(terrain, ( 31.5, -38.5), math.radians( 2.0), 16.2, 15.8, 23.42, margin=8.0)  # Campo Society + Pavilhão + Skate
    flatten_terrain_plateau(terrain, ( 92.0, -61.5), math.radians(55.0),  9.8, 13.8, 25.92, margin=8.0)  # Quadra Poliesportiva
    # Carve sunken Hawaiian wet-bar pit (~1.05m chest-deep!) beneath the poolside bar (NO water channel between pools!)
    carve_wetbar_pit(terrain, (-53.8, 14.3), math.radians(15.0), half_w=1.45, half_l=1.15, depth=1.05)
    # Carve recessed figure-8 peanut cavity for Pista de Skate bowl so zero grass pokes into either lobe!
    sc_base = (31.5, -38.5, 23.47)
    sk_base = local_to_world(sc_base, math.radians(2.0), 14.5, -3.5, 0.0)
    lobe1_c = local_to_world(sk_base, math.radians(2.0), 0.0, -2.35, 0.0)[:2]
    lobe2_c = local_to_world(sk_base, math.radians(2.0), 0.0,  2.35, 0.0)[:2]
    carve_skate_bowl_cavity(terrain, lobe1_c, lobe2_c, r1=4.4, r2=3.4, depth=1.50)
    # Rebuild terrain BVH after grading plateaus & carving wet-bar/skate cavities so every road, post, pavilion & spawn snaps cleanly!
    terrain_bvh = mathutils.bvhtree.BVHTree.FromObject(terrain, bpy.context.evaluated_depsgraph_get())

    # Gently nudge Muro do limite nordeste outward anywhere it pinches inside FDG_NOVO's exact Alameda road!
    ne_wall = bpy.data.objects.get("Muro do limite nordeste")
    if ne_wall:
        alameda_samples = []
        for r in fdg_roads:
            if r["name"] not in ALAMEDA_ROADS:
                continue
            for ch in r["chains"]:
                for i in range(len(ch) - 1):
                    ax, ay = ch[i]; bx, by = ch[i + 1]
                    steps = max(1, int(math.hypot(bx - ax, by - ay) / 2.0))
                    for s in range(steps + 1):
                        t = s / steps
                        alameda_samples.append((ax + (bx - ax) * t, ay + (by - ay) * t))
        me_w = ne_wall.data
        mw_w = ne_wall.matrix_world
        inv_w = mw_w.inverted()
        nudged = 0
        for v in me_w.vertices:
            wp = mw_w @ v.co
            best = min(alameda_samples, key=lambda p: (p[0] - wp.x) ** 2 + (p[1] - wp.y) ** 2)
            dist = math.hypot(wp.x - best[0], wp.y - best[1])
            # Signed distance along outward NE normal (+0.62, +0.78) from nearest Alameda point
            signed_ne = (wp.x - best[0]) * 0.62 + (wp.y - best[1]) * 0.78
            if dist < 14.0 and signed_ne < 5.4:
                push = 5.6 - signed_ne
                wp.x += 0.62 * push
                wp.y += 0.78 * push
                v.co = inv_w @ wp
                nudged += 1
        me_w.update()
        print(f"Adjusted {nudged} Muro do limite nordeste vertices to stay cleanly outside FDG_NOVO Alameda.")

    # Clear obstructing simplified trees from roads, real Koi Pond, Riacho, Campo Society, Skate Bowl, Poliesportiva & Quiosque!
    clear_zones = [
        (-31.5, -35.5, 11.0),   # Real Koi Pond inside oval
        (-22.4, -30.3,  7.0),   # Red-brick Quiosque
        ( 31.5, -38.5, 18.5),   # Campo Society
        ( 19.6, -40.4,  8.0),   # Pavilhão Campo Society
        ( 44.4, -42.5,  8.5),   # Pista de Skate
        ( 92.0, -61.5, 16.5),   # Quadra Poliesportiva
        (-89.0,  94.0, 18.5),   # Quadra de Tênis
        (-77.1,  94.0,  8.5),   # Pavilhão Quadra de Tênis
        (-20.5,  10.1,  8.0),   # Academia Externa
        (-25.8,  -1.7,  5.5),   # White Gazebo
        (-94.0,  42.0,  7.5),   # Praça das Orquídeas
        ( -8.0, -18.0,  8.5),   # Control Zone Plaza
        ( 27.8,  23.0,  8.0),   # Portaria / Entrada
    ]
    # Add stream path clearance circles
    for sx, sy in [(-20, -43), (-10, -48), (0, -54), (12, -58), (24, -61), (36, -63), (47, -67)]:
        clear_zones.append((sx, sy, 4.5))

    trees_obj = bpy.data.objects.get("Árvores simplificadas")
    if trees_obj:
        prune_obstructing_trees(trees_obj, all_road_chains, clear_zones)

    # Create AAA Forte do Golf collection
    aaa_col = bpy.data.collections.new("08  Forte do Golf AAA")
    bpy.context.scene.collection.children.link(aaa_col)

    # 3. Drape ALL 18 exact FDG_NOVO roads & walkways onto the high-res terrain!
    # Lift pedra portuguesa walkways cleanly (+0.22m) right where they cross over the Riacho (stone culvert crossing — NO wooden bridge!)
    roads_gb = GeoBuilder("Vias_e_Caminhos_FDG_Exatos", aaa_col)
    for r in fdg_roads:
        name = r["name"]
        for ch in r["chains"]:
            if name in ALAMEDA_ROADS:
                roads_gb.add_ribbon(ch, 6.2, terrain_bvh, "Via", lift_z=0.06, curb_mat="Meio Fio", curb_w=0.95)
            elif name in SANDSTONE_PATHS:
                roads_gb.add_ribbon(ch, 3.0, terrain_bvh, "Piso Areia", lift_z=0.07)
            else:
                roads_gb.add_ribbon(ch, 2.7, terrain_bvh, "Piso", lift_z=0.09)
    roads_obj = roads_gb.finalize()
    # Gently raise walkway vertices that cross directly over the Riacho stream so pedra portuguesa sits cleanly OVER the water!
    me_r = roads_obj.data
    for v in me_r.vertices:
        vx, vy = v.co.x, v.co.y
        min_d = 999.0
        for i in range(len(STREAM_PTS) - 1):
            ax, ay = STREAM_PTS[i]; bx, by = STREAM_PTS[i + 1]
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((vx - ax) * dx + (vy - ay) * dy) / max(l2, 1e-6)))
            d = math.hypot(vx - (ax + dx * t), vy - (ay + dy * t))
            if d < min_d:
                min_d = d
        if min_d < 2.2:
            t_lift = max(0.0, min(1.0, (2.2 - min_d) / 1.4))
            v.co.z += 0.22 * (t_lift * t_lift * (3.0 - 2.0 * t_lift))
    me_r.update()

    # Trace Payload route directly along exact FDG_NOVO NE Alameda!
    route_u, route_blender = trace_alameda_payload_route(fdg_roads, terrain_bvh)

    # 4. Place 7 realistic Forte do Golf Towers (linked instances of cleaned apartment building 3d model!)
    tower_col_gb = GeoBuilder("Torres_Colisores_AAA", aaa_col)
    tower_mesh = None
    if CLEAN_TOWER_BLEND.exists():
        with bpy.data.libraries.load(str(CLEAN_TOWER_BLEND), link=False) as (data_from, data_to):
            data_to.meshes = [m for m in data_from.meshes if "Torre_ForteDoGolf_Real" in m][:1]
        if data_to.meshes:
            tower_mesh = data_to.meshes[0]
            print(f"Loaded cleaned realistic tower mesh '{tower_mesh.name}' ({len(tower_mesh.vertices)} verts, {len(tower_mesh.polygons)} tris)")

    tower_instances = []  # flat Unity floats: x, y, z, yawDeg, sx, sy, sz
    for letter in "ABCDEFG":
        ref_obj = bpy.data.objects.get(f"Bloco {letter}")
        if not ref_obj:
            continue
        origin, W, L, yaw = estimate_object_frame(ref_obj, terrain_bvh)
        # Align tower long facade (local X, 28.83m) along Bloco's long axis (yaw + pi/2), facing INWARD toward courtyard (0, 0)!
        rot_z = yaw + math.pi * 0.5
        front_x, front_y = math.sin(rot_z), -math.cos(rot_z)
        if front_x * (-origin[0]) + front_y * (-origin[1]) < 0.0:
            rot_z += math.pi
        # Scale cleanly to match each tower's exact plaza footprint (with natural 22-story height 62m!)
        fit_L = max(23.0, min(27.5, L * 1.06))
        fit_W = max(11.0, min(13.8, W * 1.02))
        sx = fit_L / 28.83
        sy = fit_W / 11.35
        sz = 1.0
        ground_z = origin[2] - 0.65  # embed 0.65m cleanly into plaza so zero floating edge on slopes!

        if tower_mesh is not None:
            t_obj = bpy.data.objects.new(f"Torre_Bloco_{letter}", tower_mesh)
            t_obj.location = (origin[0], origin[1], ground_z)
            t_obj.rotation_euler = (0.0, 0.0, rot_z)
            t_obj.scale = (sx, sy, sz)
            aaa_col.objects.link(t_obj)
        # Clean solid rectangular collision volume for exact Unity & Server collision/raycast
        tower_col_gb.add_box((origin[0], origin[1], ground_z + 31.0), (fit_L, fit_W, 62.0), "Volume", rot_z)

        u = blender_to_unity((origin[0], origin[1], ground_z))
        yaw_unity = round(-math.degrees(rot_z), 2)
        tower_instances.extend((u[0], u[1], u[2], yaw_unity, round(sx, 4), round(sz, 4), round(sy, 4)))
        ref_obj.hide_viewport = True
        ref_obj.hide_render = True
    towers_col_obj = tower_col_gb.finalize()
    towers_col_obj.hide_viewport = True
    towers_col_obj.hide_render = True

    # 5. Build Casa Clube + Academia Externa + White Gazebo
    clube_ref = bpy.data.objects["Clube"]
    apoio_ref = bpy.data.objects["Apoio do clube"]
    clube_gb = GeoBuilder("CasaClube_e_Academia", aaa_col)
    build_casa_clube(clube_gb, clube_ref, apoio_ref, fdg_b, terrain_bvh)
    clube_ref.hide_viewport = True; clube_ref.hide_render = True
    apoio_ref.hide_viewport = True; apoio_ref.hide_render = True
    clube_obj = clube_gb.finalize()

    # 6. Build Pool Resort Props
    pool_gb = GeoBuilder("Piscinas_Resort_Props", aaa_col)
    build_pool_resort_details(pool_gb, terrain_bvh)
    pool_props_obj = pool_gb.finalize()

    # 7. Build REAL Koi Lake + Winding Stream (Riacho) + Red-Brick Quiosque!
    lago_gb = GeoBuilder("Lago_Riacho_e_Quiosque_Real", aaa_col)
    fountain_blender, pond_z = build_real_koi_lake_stream_and_quiosque(lago_gb, fdg_b, terrain_bvh)
    lago_props_obj = lago_gb.finalize()

    # 8. Build Separated Sports Courts (Tennis, Campo Society + Skate Bowl, Poliesportiva)!
    sports_gb = GeoBuilder("Quadras_Society_Skate_AAA", aaa_col)
    build_sports_courts_separated(sports_gb, fdg_b, terrain_bvh)
    sports_obj = sports_gb.finalize()

    # 9. Build Plazas, Playgrounds, Portaria & Alameda markings
    plaza_gb = GeoBuilder("Pracas_Parquinhos_Alameda_AAA", aaa_col)
    build_plazas_playgrounds_portaria_and_markings(plaza_gb, fdg_b, terrain_bvh, route_blender)
    plaza_obj = plaza_gb.finalize()

    # 10. Build Tropical Palms (ringed bark trunks + exported crowns for Unity feathery curved fronds!)
    palm_gb = GeoBuilder("Palmeiras_Tropicais_AAA", aaa_col)
    palm_crowns = build_tropical_palms(palm_gb, terrain_bvh)
    palms_obj = palm_gb.finalize()

    # 11. Generate curated tropical garden vegetation (shrubs, strappy clumps, agaves, bromeliads!)
    garden_shrubs = build_garden_vegetation(terrain_bvh, all_road_chains, clear_zones)

    # Refresh Blender material textures on base-blend objects too (Terreno, Árvores, Piscinas) so .blend looks textured!
    for m in bpy.data.materials:
        if m.name in MATERIAL_SPEC:
            get_or_create_blender_mat(m.name)

    # Also hide misaligned old Linhas das quadras & Muro baixo da praça in saved .blend so it stays super clean!
    for old_name in ("Linhas das quadras", "Muro baixo da praça"):
        old_o = bpy.data.objects.get(old_name)
        if old_o:
            bpy.data.objects.remove(old_o, do_unlink=True)
    # Remove hidden giant reference collection before saving clean AAA .blend
    ref_col = bpy.data.collections.get("99  Referência original")
    if ref_col:
        for obj in list(ref_col.all_objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(ref_col)
    blend_out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out.resolve()))
    print(f"Saved faithful AAA Blender scene: {blend_out}")

    # Extract tree canopy crowns into Unity alpha-cutout foliage cards & strip faceted low-poly blobs from Unity export!
    tree_crowns = extract_tree_crowns_and_keep_trunks(trees_obj) if trees_obj else []

    # =========================================================================
    # EXPORT COMPACT GAME-READY JSON FOR UNITY WEBGL & NODE SERVER
    # =========================================================================
    tiles, tile_index, tile_surfaces, tile_colors = [], {}, [], []

    def ensure_tile(mat_name):
        if mat_name not in tile_index:
            surf, rgb = MATERIAL_SPEC.get(mat_name, (0, (205, 205, 200)))
            tile_index[mat_name] = len(tiles)
            tiles.append(mat_name)
            tile_surfaces.append(surf)
            tile_colors.append((rgb[0] << 16) | (rgb[1] << 8) | rgb[2])
        return tile_index[mat_name]

    positions, vis_indices, vis_tiles, col_indices = [], [], [], []

    def add_mesh(obj, smooth_indexed=False, invisible_collider=False, lift_z=0.0, decimate_trees=False, no_collide_all=False):
        me = obj.data
        mw = obj.matrix_world
        if decimate_trees:
            temp_me = me.copy()
            temp_obj = bpy.data.objects.new("_tmp_trees", temp_me)
            bpy.context.scene.collection.objects.link(temp_obj)
            temp_obj.matrix_world = mw
            mod = temp_obj.modifiers.new("Dec", "DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = 0.30
            mod.use_collapse_triangulate = True
            eval_obj = temp_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            eval_me = eval_obj.to_mesh()
            bm = bmesh.new()
            bm.from_mesh(eval_me)
            bm.transform(mw)
            eval_obj.to_mesh_clear()
            bpy.data.objects.remove(temp_obj, do_unlink=True)
            bpy.data.meshes.remove(temp_me, do_unlink=True)
        else:
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.transform(mw)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])

        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        mats = [m.name if m else "Volume" for m in me.materials]

        if smooth_indexed:
            base = len(positions) // 3
            for v in bm.verts:
                positions.extend(blender_to_unity((v.co.x, v.co.y, v.co.z + lift_z)))
            for f in bm.faces:
                if len(f.verts) != 3:
                    continue
                tri = (f.verts[0].index + base, f.verts[2].index + base, f.verts[1].index + base)
                if invisible_collider:
                    col_indices.extend(tri)
                else:
                    mname = mats[f.material_index] if f.material_index < len(mats) else "Volume"
                    tidx = ensure_tile(mname)
                    vis_indices.extend(tri)
                    vis_tiles.append(tidx)
                    if not no_collide_all and mname not in NO_COLLIDE_MATERIALS:
                        if obj.name == "Árvores simplificadas":
                            c = f.calc_center_median()
                            if c.x < -175 or c.x > 185 or c.y < -138 or c.y > 145:
                                continue
                        col_indices.extend(tri)
        else:
            vert_map = {}
            for f in bm.faces:
                if len(f.verts) != 3:
                    continue
                n = f.normal
                qn = (round(n.x, 1), round(n.y, 1), round(n.z, 1))
                idxs = []
                for v in f.verts:
                    u = blender_to_unity((v.co.x, v.co.y, v.co.z + lift_z))
                    key = (u, qn)
                    vi = vert_map.get(key)
                    if vi is None:
                        vi = len(positions) // 3
                        positions.extend(u)
                        vert_map[key] = vi
                    idxs.append(vi)
                tri = (idxs[0], idxs[2], idxs[1])
                if invisible_collider:
                    col_indices.extend(tri)
                else:
                    mname = mats[f.material_index] if f.material_index < len(mats) else "Volume"
                    tidx = ensure_tile(mname)
                    vis_indices.extend(tri)
                    vis_tiles.append(tidx)
                    if not no_collide_all and mname not in NO_COLLIDE_MATERIALS:
                        col_indices.extend(tri)
        bm.free()

    for cname in ["01  Terreno e circulação", "02  Piscinas e lago", "03  Muros", "04  Vegetação", "06  Navegação"]:
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        for obj in col.objects:
            if obj.type != "MESH":
                continue
            if obj.name == "Terreno contínuo com vias e pisos":
                add_mesh(obj, smooth_indexed=True)
            elif obj.name == "Linhas das quadras":
                continue  # Replaced by exact aligned tennis/society/poliesportiva markings!
            elif obj.name == "Limite de navegação":
                add_mesh(obj, smooth_indexed=False, invisible_collider=True)
            elif obj.name == "Árvores simplificadas":
                add_mesh(obj, smooth_indexed=True, decimate_trees=True)
            else:
                add_mesh(obj, smooth_indexed=False)

    # Export exact FDG_NOVO roads & all AAA Forte do Golf structures!
    add_mesh(roads_obj, smooth_indexed=True, no_collide_all=True)  # draped flush on colliding terrain!
    add_mesh(towers_col_obj, smooth_indexed=False, invisible_collider=True)  # exact colliders for the 7 realistic FBX towers!
    add_mesh(clube_obj, smooth_indexed=False)
    add_mesh(pool_props_obj, smooth_indexed=False)
    add_mesh(lago_props_obj, smooth_indexed=False)
    add_mesh(sports_obj, smooth_indexed=False)
    add_mesh(plaza_obj, smooth_indexed=False)
    add_mesh(palms_obj, smooth_indexed=True)

    # Spawns along exact Alameda (Payload) & Central Plaza (Control)
    squad_offsets = [
        (0.0, 0.0), (0.0, -2.0), (0.0, 2.0),
        (-2.4, -1.2), (-2.4, 1.2), (-2.4, -3.2), (-2.4, 3.2), (-4.8, 0.0),
    ]
    # Place Blue Stage 0 cleanly behind route_blender[0] along Alameda!
    r0, r1 = route_blender[0], route_blender[4]
    al_dx, al_dy = r1[0] - r0[0], r1[1] - r0[1]
    al_l = math.hypot(al_dx, al_dy) or 1.0
    b0_center = (r0[0] - al_dx / al_l * 24.0, r0[1] - al_dy / al_l * 24.0)
    blue_s0 = make_spawn_cluster(terrain_bvh, b0_center, (r0[0], r0[1]), squad_offsets)
    blue_s1 = make_spawn_cluster(terrain_bvh, (-46.0, 96.0), (-14.0, 62.0), squad_offsets)
    blue_s2 = make_spawn_cluster(terrain_bvh, (18.0, 16.0), (45.0, -12.0), squad_offsets)

    red_s0 = make_spawn_cluster(terrain_bvh, (12.0, 30.0), (-20.0, 68.0), squad_offsets)
    red_s1 = make_spawn_cluster(terrain_bvh, (72.0, -31.0), (35.0, -4.0), squad_offsets)
    red_s2 = make_spawn_cluster(terrain_bvh, (158.0, -90.0), (133.5, -68.8), squad_offsets)

    # Control Zone at central paved plaza junction (-8, -18) between Casa Clube, Quiosque/Lago & Campo Society!
    zone_loc, _, _, _ = terrain_bvh.ray_cast((-8.0, -18.0, 200.0), (0, 0, -1), 400.0)
    zone_u = vec_dict(blender_to_unity((-8.0, -18.0, zone_loc.z if zone_loc else 21.5)))
    blue_ctrl = make_spawn_cluster(terrain_bvh, (-72.5, -12.0), (-8.0, -18.0), squad_offsets)
    red_ctrl = make_spawn_cluster(terrain_bvh, (40.0, -58.0), (-8.0, -18.0), squad_offsets)

    grass_tufts = sample_grass_tufts(terrain, all_road_chains, clear_zones)

    pond_unity_y = round(pond_z - ANCHOR_BLENDER[2], 3)
    water_zones = [
        {"name": "Piscina Adulta", "x": -62.0, "y": 0.72, "z": 19.2, "rx": 14.5, "rz": 16.5, "depth": 1.15},
        {"name": "Piscina Infantil", "x": -38.8, "y": 0.72, "z": 7.2, "rx": 6.5, "rz": 5.5, "depth": 0.55},
        {"name": "Lago das Carpas", "x": -31.5, "y": pond_unity_y + 0.05, "z": -35.5, "rx": 7.6, "rz": 5.4, "depth": 0.24},
        {"name": "Riacho Centro", "x": 8.0, "y": pond_unity_y + 0.45, "z": -58.0, "rx": 24.0, "rz": 4.2, "depth": 0.22},
    ]
    fountain_u = vec_dict(blender_to_unity(fountain_blender))

    xs, ys, zs = positions[0::3], positions[1::3], positions[2::3]
    bounds = [round(min(xs), 2), round(min(ys), 2), round(min(zs), 2),
              round(max(xs), 2), round(max(ys), 2), round(max(zs), 2)]

    meta = {
        "source": "Forte do Golf AAA",
        "mode": "alpha",
        "alpha": True,
        "bounds": bounds,
        "tiles": tiles,
        "tileSurfaces": tile_surfaces,
        "tileColors": tile_colors,
        "positions": positions,
        "visIndices": vis_indices,
        "visTiles": vis_tiles,
        "colIndices": col_indices,
        "grassTufts": grass_tufts,
        "treeCrowns": tree_crowns,
        "palms": palm_crowns,
        "shrubs": garden_shrubs,
        "towers": tower_instances,
        "waterZones": water_zones,
        "fountain": fountain_u,
        "route": route_u,
        "checkpoints": [0.3333, 0.6667, 1.0],
        "blue": blue_s0,
        "red": red_s0,
        "blueStages": [blue_s0, blue_s1, blue_s2],
        "redStages": [red_s0, red_s1, red_s2],
        "zone": zone_u,
        "zoneRadius": 7.0,
        "blueControle": blue_ctrl,
        "redControle": red_ctrl,
    }
    json_out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(meta, separators=(",", ":"))
    json_out.write_text(text, encoding="utf-8")
    print(
        f"Exported faithful Forte do Golf AAA JSON: {len(positions)//3} verts, {len(vis_tiles)} vis tris, "
        f"{len(col_indices)//3} col tris, {len(grass_tufts)//3} grass tufts, "
        f"route={len(route_u)} pts, size={len(text)/1e6:.2f} MB"
    )


if __name__ == "__main__":
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    j_out = Path(args[0]) if len(args) > 0 else Path("Assets/Resources/TheDrs/Maps/reconstruido.json")
    b_out = Path(args[1]) if len(args) > 1 else Path("Builds/ForteDoGolf_AAA.blend")
    run_build(j_out, b_out)

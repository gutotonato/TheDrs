r"""Build the AAA Forte do Golf 3D scene combining:
  - Mapa reconstruído.blend (high-res terrain relief, pools, retaining walls, nav boundary)
  - FDG_NOVO.blend exact surveyed road/walkway network & building anchors (via Procrustes fit)
  - Faithful Forte do Golf architectural landmarks from the 14 real photos & aerial references

Run inside Blender:
  blender --background --factory-startup "C:\Users\gusta\Downloads\Mapa reconstruído.blend" \
    --python Tools/build_fortedogolf_aaa.py -- Assets/Resources/TheDrs/Maps/reconstruido.json Builds/ForteDoGolf_AAA.blend

Refresh ClubShade and ClubProbe after changing the pool, furniture or architecture:
  blender --background --factory-startup --python-exit-code 1 --python Tools/bake_club.py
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
# 18=RoadPaint, 19=Pond, 20=ClubGlass, 21=ClayRoof, 22=Concrete, 23=Mosaic, 24=Terrace, 25=Thatch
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
    "Faixa Amarela":      (18, (212, 214, 212)),  # Yellow road lane markings
    "Piso":               (10, (244, 240, 232)),  # Cream/white pedra portuguesa walkways
    "Piso Placa":         ( 1, (238, 232, 222)),  # Large beige stone lobby slabs
    "Deck":               ( 2, (176, 126,  84)),  # Rich warm timber wood deck
    "Borda piscina":      ( 1, (236, 230, 214)),  # Cream sandstone pool coping
    "Piscina":            ( 7, ( 38, 168, 228)),  # Vibrant turquoise mosaic pool water
    "Lago":               (19, ( 42, 138, 126)),  # Clear emerald koi pond & stream water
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
    "Vidro Clube":        (20, (112, 153, 164)),
    "Telha Clube":        (21, (213, 124, 81)),
    "Junta":              (15, (144, 139, 130)),
    "Marfim":             (22, (215, 214, 207)),
    "Pastilha":           (23, (64, 149, 174)),
    "Grade Clube":        ( 3, ( 29,  32,  33)),
    "Ilha Clube":         ( 2, (220, 175, 135)),
    "Solario":            (24, (227, 215, 193)),
    "Coroamento":         (24, (246, 234, 210)),
    "Caixilho":           (22, (252, 250, 241)),
    "Freijo":             ( 2, (224, 139,  81)),
    "Porcelanato":        ( 1, (153, 147, 136)),
    "Deck Clube":         ( 2, (209, 164, 136)),
    "Deck Claro":         ( 2, (225, 183, 149)),
    "Deck Mel":           ( 2, (188, 145, 121)),
    "Raia":               (15, (211, 221, 221)),
    "Boia":               (15, (194, 70, 48)),
    "Trama":              (15, ( 92,  75,  62)),
    "Clube":              ( 0, (232, 230, 224)),
    "Faixa Clube":        ( 4, (176,  72,  48)),
    "Cobertura":          ( 3, (186, 190, 194)),
    "Telhado":            ( 4, (192,  94,  58)),
    "Palha":              ( 2, (196, 166, 112)),
    "Palha Escura":       (25, (174, 136, 94)),  # Dark Hawaiian piaçava thatch (Pool Wet-Bar!)
    "Lona Branca":        ( 0, (240, 242, 246)),  # Bright white tensile canvas tent
    "Tijolo":             ( 4, (188,  98,  68)),
    "Pedra":              ( 4, (148, 146, 134)),
    "Topo do muro":       ( 0, (192, 188, 172)),
    "Madeira Escura":     ( 2, (108,  74,  50)),
    "Metal Escuro":       ( 3, ( 52,  60,  64)),
    "Metal Branco":       ( 3, (238, 240, 242)),
    "Luz Quente":         ( 9, (255, 228, 162)),
    "Luz Fonte":          ( 9, (124, 246, 232)),
    "Seixo":              (15, (159, 147, 121)),
    "Granito":            (15, (111, 113, 104)),
    "Ninfeia":            (14, (150, 182, 108)),
    "Leito":              (16, (118, 141, 112)),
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
    "Raia", "Boia", "Deck Clube", "Deck Claro", "Deck Mel", "Luz Quente", "Luz Fonte", "Seixo", "Granito", "Ninfeia", "Lago", "Piscina",
}

# Road classification from FDG_NOVO.blend:
ALAMEDA_ROADS = {"TPX_Roads_12", "TPX_Roads_28"}
WIDE_PATHS = {"TPX_Roads_18", "TPX_Roads_20", "TPX_Roads_5", "TPX_Roads_11"}
SKIP_ROADS = {"TPX_Roads_9"}  # tiny 3.8m stub outside perimeter


PLAZA = (65.0, -43.5)
FIELD = (31.5, -38.5)
FIELD_YAW = math.radians(2)
TENNIS = (-89, 102)
PLAYGROUNDS = [(-74, 52), (-111, 87), (112, -78)]
GYM, TENT = (-23, 14.5), (-23, 2.5)
POND, POND_ANGLE = (-31.5, -35.5), math.radians(-32)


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
        for v in verts:
            for f in v.link_faces:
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
        for v in verts:
            for f in v.link_faces:
                f.material_index = m_idx

    def add_icosphere(self, center, radius, mat_name, subdivisions=1, scale=(1.0, 1.0, 1.0)):
        m_idx = self.mat(mat_name)
        xform = mathutils.Matrix.Translation(center) @ mathutils.Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
        res = bmesh.ops.create_icosphere(self.bm, subdivisions=subdivisions, radius=radius, matrix=xform)
        verts = set(res["verts"])
        for v in verts:
            for f in v.link_faces:
                f.material_index = m_idx

    def add_ribbon(self, pts_xy, width, terrain_bvh, mat_name, lift_z=0.06, curb_mat=None, curb_w=0.45):
        """Drape a crisp multi-segment 3D road/path/stream ribbon seamlessly onto terrain relief!"""
        if len(pts_xy) < 2:
            return
        # Subdivide polyline every ~0.75m so it follows every hill & curve cleanly without clipping
        dense = [pts_xy[0]]
        for i in range(1, len(pts_xy)):
            ax, ay = pts_xy[i - 1]; bx, by = pts_xy[i]
            d = math.hypot(bx - ax, by - ay)
            steps = max(1, math.ceil(d / 0.75))
            for s in range(1, steps + 1):
                t = s / steps
                dense.append((ax + (bx - ax) * t, ay + (by - ay) * t))

        def sample_z(x, y):
            loc, _, _, _ = terrain_bvh.ray_cast((x, y, 200.0), (0, 0, -1), 400.0)
            return loc.z if loc else 20.0

        m_main = self.mat(mat_name)
        m_curb = self.mat(curb_mat) if curb_mat else None
        half = width * 0.5

        previous = None
        distance = 0.0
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
            if mat_name == "Via":
                # Separate horizontal and vertical strips share edges. The paint
                # replaces the centre of the paving, including on banked turns.
                section = []
                for offset, rise in ((half + curb_w, -.28), (half + curb_w, .11),
                                     (half + .04, .14), (half, .11), (half, 0),
                                     (1.55, 0), (.085, 0), (-.085, 0), (-1.55, 0),
                                     (-half, 0), (-half, .11), (-half - .04, .14),
                                     (-half - curb_w, .11), (-half - curb_w, -.28)):
                    px, py = x + nx * offset, y + ny * offset
                    section.append(self.bm.verts.new((px, py, sample_z(px, py) + lift_z + rise)))
                if previous:
                    length = math.dist(dense[i-1], dense[i])
                    for k in range(len(section)-1):
                        face = self.bm.faces.new((previous[k], previous[k+1], section[k+1], section[k]))
                        paint = k == 6 and (distance + length * .5) % 6 < 3.8
                        face.material_index = (m_curb if k < 4 or k >= 9 else
                                               self.mat("Faixa Amarela") if paint else m_main)
                    distance += length
                previous = section
                continue
            lz = max(sample_z(lx, ly), cz - 0.15) + lift_z
            rz = max(sample_z(rx, ry), cz - 0.15) + lift_z
            left_vs.append(self.bm.verts.new((lx, ly, lz)))
            right_vs.append(self.bm.verts.new((rx, ry, rz)))

            if m_curb is not None:
                clx, cly = x + nx * (half + curb_w), y + ny * (half + curb_w)
                crx, cry = x - nx * (half + curb_w), y - ny * (half + curb_w)
                c_left_vs.append(self.bm.verts.new((clx, cly, sample_z(clx, cly) + lift_z + 0.03)))
                c_right_vs.append(self.bm.verts.new((crx, cry, sample_z(crx, cry) + lift_z + 0.03)))

        if previous:
            return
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


def repair_old_lake(terrain):
    """Triangulate only the missing terrain inside the old lake boundary."""
    bm = bmesh.new()
    bm.from_mesh(terrain.data)
    mw = terrain.matrix_world
    rim = [e for e in bm.edges if e.is_boundary and
           all(math.dist((mw @ v.co).xy, FIELD) < 26 for v in e.verts)]
    if not rim:
        raise ValueError("Missing old lake boundary")
    result = bmesh.ops.triangle_fill(bm, edges=rim, use_beauty=True)
    lawn = terrain.data.materials.find("Grama 2")
    for face in result["geom"]:
        if isinstance(face, bmesh.types.BMFace):
            face.material_index = lawn
            face.normal_update()
            if face.normal.z < 0:
                face.normal_flip()
    if any(e.is_boundary for e in rim):
        raise ValueError("Incomplete terrain at society")
    # Refine long diagonals before grading. Keep the existing rim welded.
    for _ in range(5):
        edges = [e for e in bm.edges if e.calc_length() > 2.5 and
                 math.dist((mw @ e.verts[0].co).xy, FIELD) < 26]
        if not edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(terrain.data)
    bm.free()
    terrain.data.update()


def peanut_lip_r(theta):
    return (4.95 - .65*math.sin(theta)) * (1 - .44*abs(math.cos(theta))**2.7)


def skate_distance(x,y):
    u,v = rot2d(x-FIELD[0], y-FIELD[1], -FIELD_YAW)
    u -= 14.5
    v += 3.5
    return math.hypot(u,v) - peanut_lip_r(math.atan2(v,u))


def carve_skate_bowl_cavity(terrain):
    # The transition is wholly inside the 2.05 m concrete apron.
    bm = bmesh.new()
    bm.from_mesh(terrain.data)
    mw = terrain.matrix_world
    inv = mw.inverted()
    for _ in range(4):
        edges = [e for e in bm.edges if e.calc_length() > .48 and
                 skate_distance(*(mw @ e.verts[0].co).xy) < 3]
        if not edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    for vert in bm.verts:
        w = mw @ vert.co
        d = skate_distance(w.x,w.y)
        if d < 1.45:
            w.z -= 1.45 * min(1., (1.45-d)/.9)
            vert.co = inv @ w
    bm.to_mesh(terrain.data)
    bm.free()
    terrain.data.update()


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


def prune_obstructing_trees(trees_obj, road_polylines, keep_clear_zones, paving):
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
        if club_footprint(cx,cy) or paving.contains(cx, cy, .8):
            return True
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


CLUB_ORIGIN = (-30.5, 27., 21.10)
CLUB_YAW = math.radians(-38)


def club_footprint(x,y):
    u,v = rot2d(x-CLUB_ORIGIN[0], y-CLUB_ORIGIN[1], -CLUB_YAW)
    return ((-1<u<15.5 and -30<v<-11) or (abs(u)<7.3 and -13.3<v<22.8) or
            (-21.6<u<-6 and -14.6<v<17.8) or
            (6<u<15.9 and 1.6<v<22.8) or (6<u<17.1 and -11.9<v<2.7))


# Survey coordinates in the club frame. The long side runs along the
# heated-pool facade and the short return tapers towards the bridge.
KIDS_RIM = [(-1.45,-19.3), (1.2,-16.65), (11.45,-16.65), (11.45,-25.55),
            (1.2,-25.55), (-1.45,-23.45)]
KIDS_CUT = [(-2.35,-19.3), (-2.35,-15.8), (12.42,-15.8), (12.42,-26.65),
            (-2.35,-26.65), (-2.35,-23.45)]


def kids_world(x,y):
    return local_to_world(CLUB_ORIGIN, CLUB_YAW, x,y,0)[:2]


def replace_kids_basin(terrain):
    # Cut out the complete old hexagonal opening and its surrounding triangles.
    bm = bmesh.new()
    bm.from_mesh(terrain.data)
    frame = mathutils.Matrix.Translation(CLUB_ORIGIN) @ mathutils.Matrix.Rotation(CLUB_YAW,4,'Z')
    local = frame.inverted() @ terrain.matrix_world
    bm.transform(local)
    for axis, value in [(0,-2.35),(0,12.42),(1,-15.8),(1,-26.65)]:
        faces = [f for f in bm.faces if any(-12<v.co.x<22 and -36<v.co.y<-6 for v in f.verts)]
        edges = {e for f in faces for e in f.edges}
        normal = mathutils.Vector((1,0,0) if axis==0 else (0,1,0))
        bmesh.ops.bisect_plane(bm, geom=faces+list(edges)+list({v for e in edges for v in e.verts}),
                               plane_co=normal*value,plane_no=normal,dist=.00001)
    inside = [f for f in bm.faces if -2.35 < (c:=f.calc_center_median()).x < 12.42 and -26.65<c.y<-15.8]
    bmesh.ops.delete(bm,geom=inside,context='FACES')
    bm.transform(local.inverted())
    bm.to_mesh(terrain.data)
    bm.free()
    terrain.data.update()

    obj = bpy.data.objects["Piscina menor"]
    me = bpy.data.meshes.new("Piscina infantil alinhada ao clube")
    for name in ("Piscina","Pastilha","Coroamento","Solario"):
        me.materials.append(get_or_create_blender_mat(name))
    verts, faces, materials = [], [], []
    for i,(x,y) in enumerate(KIDS_RIM):
        # Miter each slab at the bisector of its two walls.
        def outward(a,b):
            dx,dy=b[0]-a[0],b[1]-a[1]
            return mathutils.Vector((-dy,dx)).normalized()
        a=outward(KIDS_RIM[i-1],(x,y))
        b=outward((x,y),KIDS_RIM[(i+1)%len(KIDS_RIM)])
        u,v=(a+b)*(.32/(1+a.dot(b)))
        for xy,h in [((x,y),20.15),((x,y),20.70),((x,y),21.075),
                     ((x+u,y+v),21.075),(KIDS_CUT[i],21.05),(KIDS_CUT[i],20.45)]:
            verts.append((*kids_world(*xy),h))
        for k,mat in enumerate((1,1,2,3,3)):
            j,l=6*i+k,6*((i+1)%len(KIDS_RIM))+k
            faces.append((j,l,l+1,j+1))
            materials.append(mat)
    for i in range(1,len(KIDS_RIM)-1):
        faces.append((1,6*(i+1)+1,6*i+1))
        materials.append(0)
    me.from_pydata(verts,[],faces)
    for face,mat in zip(me.polygons,materials):
        face.material_index=mat
    me.update()
    obj.data=me
    obj.matrix_world=mathutils.Matrix.Identity(4)


def grade_club(terrain):
    # Match the pool deck on the south front and grade the descending
    # north lawn gently up to the rear entrances of all three wings.
    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    for vertex in me.vertices:
        p = mw @ vertex.co
        x,y = rot2d(p.x-CLUB_ORIGIN[0],p.y-CLUB_ORIGIN[1],-CLUB_YAW)
        d = max(0,abs(x+2.7)-19.8,abs(y-9.8)-13.6)
        if d < 7:
            t = d/7
            p.z += (21.0-p.z)*(1-t*t*(3-2*t))
            vertex.co = inv @ p
    # Carry the stone terrace right to the irregular adult pool lip.
    # Reuse the deck triangles to keep the original opening and height.
    stone = me.materials.find("Solario")
    if stone < 0:
        stone = len(me.materials)
        me.materials.append(get_or_create_blender_mat("Solario"))
    for f in me.polygons:
        p = mw @ f.center
        x,y = rot2d(p.x-CLUB_ORIGIN[0],p.y-CLUB_ORIGIN[1],-CLUB_YAW)
        if -90 < p.x < -25 and -12 < p.y < 52 and me.materials[f.material_index].name in ("Piso Placa","Deck","Borda piscina"):
            f.material_index = stone
        if -22 < x < 0 and -16 < y < 1 and me.materials[f.material_index].name.startswith("Grama"):
            f.material_index = stone
    me.update()


def build_casa_clube(gb):
    # Local +Y runs from the children's pool to the rear entrance.
    # The west terrace and the long glazing face the adult pool.
    def pt(x,y,z):
        return local_to_world(CLUB_ORIGIN, CLUB_YAW, x,y,z)

    def box(x,y,z,w,d,h,mat,turn=0,pitch=0):
        gb.add_box(pt(x,y,z),(w,d,h),mat,CLUB_YAW+turn,pitch)

    def post(x,y,z,r,h,mat):
        gb.add_cylinder(pt(x,y,z),r,r,h,12,mat)

    plaster, trim, glass = "Marfim", "Caixilho", "Vidro Clube"
    timber, steel = "Freijo", "Metal Escuro"

    # Independent slabs stop at the shared walls. No solid proxy volume.
    for x,y,w,d in [(-4.9,0,2.2,17),(4.9,0,2.2,17),(0,-10.25,12,3.5),(0,14.75,12,12.5),
                     (-12.9,9.5,13.8,14),(10.45,11.75,8.9,18.5)]:
        box(x,y,-.32,w,d,.64,"Porcelanato")
    # Recessed heated pool with a continuous low step around the water.
    box(0,0,-.63,7.6,17,.18,"Borda piscina")
    box(0,0,-.104,7.6,17,.012,"Piscina")
    for k in (-1,1):
        box(k*3.61,0,-.39,.38,17,.29,"Borda piscina")
        box(0,k*8.31,-.39,6.84,.38,.29,"Borda piscina")
        box(k*3.98,0,.015,.36,17.7,.03,"Borda piscina")
        box(0,k*8.68,.015,7.6,.36,.03,"Borda piscina")
    for x in (-1.25,1.25):
        box(x,0,-.071,.055,16.9,.057,"Raia")
        for i in range(17):
            box(x,i-8,-.067,.069,.42,.069,"Boia")

    def planks(x0,x1,y0,y1):
        rng = random.Random(83)
        rows = math.ceil((y1-y0)/.235)
        depth = (y1-y0)/rows
        box((x0+x1)/2,(y0+y1)/2,-.207,x1-x0,y1-y0,.37,"Madeira Escura")
        for row in range(rows):
            x = x0
            while x < x1-.01:
                w = min(x1-x, rng.uniform(.7,2) if x == x0 else rng.uniform(1.8,2.8))
                box(x+w/2,y0+(row+.5)*depth,-.015,max(.002,w-.005),depth-.005,.03,
                    rng.choice(("Deck Clube","Deck Claro","Deck Mel")))
                x += w
    planks(-22,-6,-5.95,2.5)
    box(0,-13.38,-.19,13.5,2.76,.38,"Piso Placa")
    box(0,21.95,-.19,7.5,1.9,.38,"Piso Placa")


    # A continuous L-shaped timber apron, flush with the coping and the gate.
    planks(12.42,15,-26.65,-13.7)
    planks(-.15,15,-29.55,-26.65)
    box(9.585,-14.75,-.19,5.67,2.1,.38,"Piso Placa")
    # The gap between the two southern sections is the walk-through gate.
    def railing(x,y,length,turn):
        def piece(offset,z,width,depth,height,material=steel,outer=0):
            dx,dy = rot2d(offset,outer,turn)
            box(x+dx,y+dy,z,width,depth,height,material,turn)
        for z in (.13,1.02):
            piece(0,z,length,.055,.05)
        count = math.ceil(length/.145)
        for i in range(count+1):
            w = .065 if i%12==0 or i==count else .022
            piece(length*(i/count-.5),.5,w,w,1.09)
        piece(0,.16,length,.42,.66,"Sebe",-.27)
    railing(14.96,-21.6,15.9,math.pi/2)
    railing(3,-29.5,5.7,0)
    railing(11.58,-29.5,6.76,0)
    railing(11.2,-13.68,7.5,0)
    for x in (5.51,8.54):
        gb.add_cylinder(pt(x,-29,0),.16,.26,.51,10,"Granito")
        for i in range(7):
            a = i*math.tau/7
            gb.add_icosphere(pt(x+.18*math.cos(a),-29+.18*math.sin(a),.61),
                             .15,"Trepadeira",1,(1,1,1.65))
    box(7.03,-30.8,-.17,2.33,2.5,.30,"Piso Placa")

    def glazing(x,y,span,side=False,door=False,upper=False):
        # Local X along facade, Y perpendicular. The central bay stays open.
        def part(u,z,w,depth,h,mat):
            if side:
                box(x,y+u,z,depth,w,h,mat)
            else:
                box(x+u,y,z,w,depth,h,mat)
        for k in (-1,1):
            part(k*(span/2-.18),1.71,.36,.4,3.42,plaster)
        part(0,3.12,span-.3,.32,.59,timber)
        part(0,2.79,span-.32,.2,.07,steel)
        part(0,3.48,span,.35,.16,plaster)
        def windows(lo,hi,base,top):
            bays = max(1,round((hi-lo)/1.32))
            width = (hi-lo)/bays
            part((lo+hi)/2,(base+top)/2,hi-lo,.042,top-base,glass)
            for i in range(bays+1):
                part(lo+i*width,(base+top)/2,.065,.113,top-base,trim)
            for level in (base,top):
                part((lo+hi)/2,level,hi-lo,.12,.07,trim)
            if base < 1:
                part((lo+hi)/2,1.12,hi-lo,.106,.06,trim)
                part((lo+hi)/2,.082,hi-lo,.19,.164,plaster)
        ext = span/2-.35
        if door:
            for lo,hi in ((-ext,-1.45),(1.45,ext)):
                windows(lo,hi,.18,2.78)
            for sign in (-1,1):
                part(sign*1.46,1.4,.10,.18,2.8,trim)
                part(sign*1.58,1.14,.048,.23,.44,steel)
        else:
            windows(-ext,ext,.18,2.78)
        if upper:
            windows(-ext,ext,3.58,4.33)

    glazing(0,-11.72,12,upper=True)
    for i in range(3):
        box(0,-11.98,3.72+.21*i,11.46,.25,.066,trim)
    for x in (-5.55,5.55):
        box(x,-11.84,1.75,.89,.39,3.5,plaster)
        for i in range(1,7):
            box(x,-12.04,.48*i,.89,.012,.012,steel)
    post(5.55,-12.16,.81,.108,.44,"Boia")
    post(5.55,-12.16,1.25,.048,.09,steel)
    box(5.51,-12.16,1.35,.22,.052,.033,steel)
    box(5.55,-12.265,1.08,.13,.01,.103,trim)
    glazing(-5.85,-4.5,14.45,side=True,door=True,upper=True)
    glazing(5.85,-4.5,14.45,side=True,door=True,upper=True)
    glazing(-12.85,2.7,13.75,door=True)
    # Recessed gym entrance and two windows above a stone sill.
    box(10.45,2.68,3.11,8.9,.39,.63,timber)
    for x,w in [(6.23,.46),(9.38,.65),(12.52,.73),(14.66,.48)]:
        box(x,2.68,1.39,w,.35,2.78,plaster)
        for i in range(1,7):
            box(x,2.496,i*.4,w,.019,.012,"Junta")
    for x,w in [(10.93,2.46),(13.65,1.54)]:
        box(x,2.7,.305,w,.26,.61,"Borda piscina")
        box(x,2.7,1.68,w,.055,2.13,glass)
        for k in range(4):
            box(x+w*(k/3-.5),2.7,1.68,.065,.12,2.18,trim)
        for z in (.62,2.76):
            box(x,2.7,z,w,.14,.068,trim)
    for k in (-1,1):
        x = 7.76+k*1.25
        box(x,2.06,1.37,.052,1.21,2.61,glass)
        for y in (1.45,2.67):
            box(x,y,1.37,.085,.074,2.73,trim)
        for z in (.062,2.69):
            box(x,2.06,z,.084,1.23,.09,trim)
        box(x-.09*k,1.63,1.17,.05,.055,.43,trim)
    box(7.76,1.88,.016,2.38,1.41,.032,steel)
    glazing(-19.55,9.6,13.65,side=True)
    glazing(-12.8,16.28,13.8)
    glazing(14.67,11.78,18.25,side=True,door=True)
    glazing(4.4,20.79,20.9,door=True)
    box(-5.85,18.6,1.84,.3,4.64,3.68,plaster)

    # Sloping walls close each gable up to the underside of the roof.
    def spandrel(x,ya,yb,bottom,za,zb,material=plaster):
        verts = [gb.bm.verts.new(pt(x+dx,y,z)) for dx in (-.105,.105)
                 for y,z in ((ya,bottom),(yb,bottom),(yb,zb),(ya,za))]
        for face in [(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]:
            gb.bm.faces.new([verts[i] for i in face]).material_index=gb.mat(material)

    def roof(left,right,profile):
        cx = (left+right)/2
        for (ya,za),(yb,zb) in zip(profile,profile[1:]):
            slope = math.atan2(zb-za,yb-ya)
            length = math.hypot(yb-ya,zb-za)
            y,z = (ya+yb)/2,(za+zb)/2
            box(cx,y,z,right-left,length,.20,plaster,pitch=slope)
            box(cx,y,z+.14,right-left-.20,length,.10,"Telha Clube",pitch=slope)
            for x in (left,right):
                box(x,y,z-.025,.19,length+.04,.45,trim,pitch=slope)
            for i in range(1,math.ceil((yb-ya)/4)):
                t = i/math.ceil((yb-ya)/4)
                box(cx,ya+t*(yb-ya),za+t*(zb-za)+.216,right-left,.082,.072,trim)
        for y,z in (profile[0],profile[-1]):
            box(cx,y,z-.04,right-left+.16,.19,.47,trim)
        y,z=profile[1]
        box(cx,y,z+.2,right-left,.25,.15,trim)

    # Three roof heights and the short rear return follow the aerial photo.
    roof(-6.8,6.8,[(-12.8,4.68),(8.9,7.02),(15.5,5.78)])
    roof(-20.25,-6.,[(2.,3.75),(12.,4.94),(17.,3.76)])
    roof(6.,15.38,[(1.98,3.75),(12.,5.13),(21.55,3.82)])
    roof(-6.,6.,[(15.05,4.93),(15.65,5.02),(21.55,3.82)])
    for side in (-5.85,5.85):
        spandrel(side,-11.75,2.7,4.33,4.78,6.35,glass)
        for k in range(12):
            y = -11.72+1.31*k
            height = .46+.141*k
            box(side,y,4.32+height/2,.26,.078,height,trim)
        for y in (-7.79,-2.55):
            box(side,y,2.78,.37,.34,5.56,plaster)
        for k in range(12):
            box(side,.04,3.63+k*.063,.25,3.6,.03,"Marfim")
        spandrel(side,2.7,8.9,3.48,6.35,7.)
        spandrel(side,8.9,15.4,3.48,7.,5.78)
    for x in (-19.55,14.67):
        west = x<0
        peak = 4.91 if west else 5.1
        spandrel(x,2.65,12.,3.54,3.82,peak)
        spandrel(x,12.,16.32 if west else 20.88,3.54,peak,3.91)
    spandrel(-5.85,15.35,20.85,3.62,4.94,3.9)
    for x,y,w,z,top in [(0,-11.72,12,4.33,4.76),(-12.8,2.7,13.8,3.55,3.8),
                         (10.38,2.7,8.75,3.55,3.8),(-12.8,16.28,13.8,3.55,3.9),
                         (4.4,20.79,20.9,3.55,3.91),(0,15.3,12,4.86,5.81)]:
        box(x,y,(z+top)/2,w,.2,top-z,plaster)
    for x in (-5.8,5.8):
        for y in (2.8,8.8,15.28):
            box(x,y,1.8,.47,.49,3.6,plaster)
    for y in (-8,-2,4,10,14):
        z = 4.35 + min(y+12,20)*.096
        if y>9: z -= (y-9)*.22
        box(0,y,z,11.8,.16,.21,trim)
        for x in (-3.4,3.4):
            post(x,y,3.23,.018,z-3.23,steel)
            gb.add_cylinder(pt(x,y,3.12),.29,.10,.19,12,steel)
            post(x,y,3.10,.23,.03,"Luz Quente")

    # White brise-soleil frames cast a rhythm of bays along the terrace.
    def canopy(x,y,w,d,h,steps):
        for side in (-1,1):
            box(x,y+side*d/2,h,w,.16,.24,trim)
            box(x+side*w/2,y,h,.16,d,.24,trim)
        for i in range(1,steps):
            box(x+w*(i/steps-.5),y,h,.105,d,.15,trim)
        for u in (x-w/2+.24,x+w/2-.24):
            box(u,y-d/2+.18,h/2,.34,.34,h,plaster)
    canopy(-13.14,.94,14.1,2.38,3.49,17)
    canopy(-13.14,17.97,14.1,2.45,3.58,17)
    canopy(12.85,22.85,5.15,2.84,3.48,7)
    # Furnished social wing and a clear through route between doorways.
    box(-15.6,14.95,1.35,6.25,.48,2.7,timber)
    box(-15.6,12.9,.49,5.8,.77,.98,timber)
    box(-15.6,12.9,1.04,6.08,.95,.12,"Borda piscina")
    for z in (1.35,1.98,2.56):
        box(-15.6,14.52,z,5.8,.42,.072,trim)
    for x in (-17.6,-16.3,-15.,-13.7):
        post(x,11.89,.02,.059,.63,steel)
        post(x,11.89,.64,.25,.092,timber)
    def cafe(x,y):
        post(x,y,.025,.29,.05,steel)
        post(x,y,.06,.055,.64,steel)
        post(x,y,.70,.53,.075,steel)
        for k in (-1,1):
            box(x+k*.83,y,.44,.45,.50,.08,"Trama")
            box(x+k*1.03,y,.73,.055,.49,.55,"Trama")
            for dx in (-.17,.17):
                for dy in (-.2,.2):
                    box(x+k*.83+dx,y+dy,.21,.038,.038,.42,steel)
    for x,y in [(-17.9,5.1),(-14.6,8.8),(-9.3,5.2),(-17.6,.95),(-8.6,1.0),
                (9.7,16.2),(10.3,12.8),(0,11.6),(-3.3,16.5)]:
        cafe(x,y)

    # White reclining slatted loungers facing the main pool.
    for x in (-19.4,-18.36,-17.32,-16.28,-15.24,-14.2,-11.08,-10.04,-9.0):
        for offset in (-.307,.307):
            box(x+offset,-2.8,.34,.06,1.78,.082,trim)
            for y in (-3.48,-2.16):
                box(x+offset,y,.16,.064,.08,.32,trim)
        for i in range(9):
            box(x,-3.58+i*.14,.39,.65,.116,.055,trim)
        for i in range(6):
            box(x,-2.4+i*.098,.43+i*.094,.65,.116,.058,trim,pitch=.765)
        for offset in (-.297,.297):
            box(x+offset,-2.13,.62,.054,.84,.068,trim,pitch=.765)

    # Fitness wing, behind the glazed bays next to the outdoor pergola.
    for x in (9.5,10.95,12.4,13.85):
        box(x,6.1,.17,.94,2.02,.30,steel)
        box(x,6.1,.33,.72,1.92,.04,"Trama")
        for sign in (-1,1):
            box(x+sign*.398,5.33,.8,.066,.09,1.2,trim,pitch=-.15)
            box(x+sign*.398,5.77,1.05,.065,.81,.075,steel)
        box(x,5.25,1.43,.87,.31,.09,steel,pitch=.34)
    for x,y in [(-18.99,2.14),(-14.86,2.14),(-10.84,2.14),(-6.36,-7.3),(-6.36,-1.7),(2.35,21.42),(6.45,21.42)]:
        gb.add_cylinder(pt(x,y,0),.22,.32,.68,10,"Trama")
        for i in range(8):
            a = i*math.pi/4
            box(x+.16*math.sin(a),y-.16*math.cos(a),.94,.084,.038,.77,"Folha Palmeira",a,.48)

    # The open exercise deck shares the club axes and gym threshold.
    planks(6.,16.7,-10.1,2.5)
    box(10.5,1.37,3.53,9.44,2.78,.26,trim)
    box(10.5,.18,3.38,9.44,.18,.25,plaster)
    for x in (9.18,16.3):
        for y in (-9.68,-4.67,.43):
            post(x,y,0,.115,3.16,"Madeira Escura")
        box(x,-4.61,3.1,.154,11.69,.18,"Madeira Escura")
    for i in range(18):
        box(12.76,-10.05+i*.65,3.23,9.12,.078,.085,"Madeira Escura")
    box(14.99,1.95,2.78,.09,1.45,.105,steel)
    post(14.99,1.32,1.99,.018,.8,steel)
    post(14.99,1.32,.61,.235,1.41,"Trama")
    for y in (-7.84,-1.75):
        box(16.74,y,.48,.49,4.02,.98,"Sebe")
    for y in (-8.62,-1.78):
        box(6.69,y,.105,1.25,2.88,.21,"Terra")
        for k in range(5):
            gb.add_icosphere(pt(6.7,y-1.08+k*.54,.43),.36,"Trepadeira",2,(1.22,1,.94))
    for x in (7.83,12.2):
        box(x,-10.24,.45,4.22,.5,.91,"Sebe")
    # Low path and opening towards the tensile tent.
    gzo = (*TENT, CLUB_ORIGIN[2])
    start = pt(15.43,-10.1,0)
    direction = math.atan2(gzo[1]-start[1],gzo[0]-start[0])
    length = math.dist(start,gzo)-4.8
    gb.add_box(local_to_world(start,direction,length/2,0,-.065),(length+.35,1.68,.18),"Deck",direction)

    # Large R=5.5m octagonal stone/wood platform + continuous octagonal dark-wood perimeter bench on concrete supports!
    R_TENT = 5.45
    gb.add_cylinder((gzo[0], gzo[1], gzo[2] - 0.23), R_TENT + 0.45, R_TENT + 0.45, 0.33, 8, "Piso")
    gb.add_cylinder((gzo[0], gzo[1], gzo[2] + 0.10), R_TENT - 0.05, R_TENT - 0.05, 0.10, 8, "Deck")
    for i in range(8):
        a0 = i * (math.pi / 4.0)
        a1 = (i + 1) * (math.pi / 4.0)
        # Leave entry opening on side facing Academia Externa (i == 1)
        if i not in (1, 2):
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


def rebuild_adult_pool():
    # Surveyed deck boundary, clockwise. Fillet the inside of the coping and
    # retain the exact outer lip so the adjoining terrain has no open seams.
    outer = [mathutils.Vector(v) for v in [
        (-75.5,23),(-69,28),(-61.5,29.5),(-59.5,37),(-53.5,36),(-46.5,30.5),
        (-48.5,23),(-55,19.5),(-56.5,13.5),(-52,9),(-54.5,3.5),(-60.5,1.5),
        (-64.5,6.5),(-66,12),(-73,12),(-77.5,16.5)]]
    def inward(a,b):
        d = (b-a).normalized()
        return mathutils.Vector((d.y,-d.x))
    controls = []
    for i,p in enumerate(outer):
        a,b = inward(outer[i-1],p),inward(p,outer[(i+1)%len(outer)])
        controls.append(p + (a+b) * (.65 / (1+a.dot(b))))
    rim = []
    for i,p in enumerate(controls):
        a,b = controls[i-1],controls[(i+1)%len(outer)]
        radius = .40 if (p-a).cross(b-p)<0 else .12
        for j in range(14):
            t=j/14
            q=p.lerp(a,radius)*(1-t)**2 + p*(2*t*(1-t)) + p.lerp(b,radius)*t*t
            edge=outer[i].lerp(outer[i-1] if t<.5 else outer[(i+1)%len(outer)],radius*abs(2*t-1))
            rim.append((q,edge))
        for j in range(1,5):
            t=radius+(.5-radius)*j/4
            rim.append((p.lerp(b,t),outer[i].lerp(outer[(i+1)%len(outer)],t)))
    obj = bpy.data.objects["Piscina principal"]
    me = bpy.data.meshes.new("Piscina curva")
    for name in ("Piscina","Pastilha","Coroamento","Solario"):
        me.materials.append(get_or_create_blender_mat(name))
    vertices, faces, materials = [], [], []
    for i,(q,edge) in enumerate(rim):
        normal = inward(rim[i-1][0],rim[(i+1)%len(rim)][0])
        for xy,z in [(q,19.55),(q,20.70),(q,20.986),(q-normal*.035,21.017),
                     (q-normal*.31,21.017),(edge,20.985)]:
            vertices.append((*xy,z))
        for k,mat in enumerate((1,1,2,2,3)):
            a,b = 6*i+k,6*((i+1)%len(rim))+k
            faces.append((a,b,b+1,a+1))
            materials.append(mat)
    # Close the small height difference to the original sloping terrace.
    start = len(vertices)
    for i,(_,edge) in enumerate(rim):
        j=(i+1)%len(rim)
        vertices.append((*edge,20.70))
        faces.append((6*i+5,6*j+5,start+j,start+i))
        materials.append(3)
    # Tessellate the concave surface once. The solid bed uses these exact triangles.
    poly=[mathutils.Vector((*q,0)) for q,_ in reversed(rim)]
    for tri in mathutils.geometry.tessellate_polygon([poly]):
        faces.append(tuple(6*(len(rim)-1-j)+1 for j in tri))
        materials.append(0)
    me.from_pydata(vertices,[],faces)
    for face,mat in zip(me.polygons,materials):
        face.material_index=mat
    me.update()
    obj.data=me
    obj.matrix_world=mathutils.Matrix.Identity(4)


def build_pool_resort_details(gb, terrain_bvh):
    """Bridge, furnished sun terrace and shaded island between the pools."""
    # Both source basins are open underneath. Reuse the triangulated
    # surface outline for a solid bed, preserving every concave corner.
    for name,depth in (("Piscina menor",.55),("Piscina principal",1.15)):
        basin = bpy.data.objects[name]
        for face in basin.data.polygons:
            if basin.data.materials[face.material_index].name != "Piscina":
                continue
            floor = []
            for i in face.vertices:
                p = basin.matrix_world @ basin.data.vertices[i].co
                floor.append(gb.bm.verts.new((p.x,p.y,p.z-depth)))
            # Give each triangle thickness so Blender's normal repair
            # cannot flip an isolated floor away from downward casts.
            bed = gb.mat("Pastilha")
            under = [gb.bm.verts.new((v.co.x,v.co.y,v.co.z-.08)) for v in floor]
            gb.bm.faces.new(floor).material_index = bed
            gb.bm.faces.new(under[::-1]).material_index = bed
            for i in range(len(floor)):
                gb.bm.faces.new((floor[i],floor[i-1],under[i-1],under[i])).material_index = bed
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

    # Circular timber peninsula with open seating below one thatched parasol.
    tk_o = (-53.8, 14.3, 20.98)
    tk_yaw = math.radians(15.0)
    gb.add_cylinder(local_to_world(tk_o, tk_yaw, -.95, 0., -.06), .144, .117, 3., 16, "Madeira Escura")
    # Lush multi-tiered dark Hawaiian thatched piaçava roof (Palha Escura — thick flared shaggy eaves!)
    rc = local_to_world(tk_o, tk_yaw, -0.95, 0.0, 2.38)
    gb.add_cylinder((rc[0], rc[1], rc[2] - 0.12), 3.35, 3.15, 0.36, 16, "Palha Escura")  # thick shaggy overhanging fringe!
    gb.add_cylinder((rc[0], rc[1], rc[2] + 0.18), 3.22, 1.55, 0.98, 16, "Palha Escura")  # broad curved mid-tier
    gb.add_cylinder((rc[0], rc[1], rc[2] + 1.10), 1.60, 0.14, 0.95, 14, "Palha Escura")  # pointed Hawaiian peak

    for j in range(56):
        a = math.tau*j/56
        gb.add_box((-53.65+3.65*math.cos(a),14.45+3.65*math.sin(a),21.045),
                   (.145,.417,.048),"Coroamento",a)
    # Low planting rings around the pool palms, clear of the paths.
    for x,y in [(-69.7,29.8),(-64.,32.8),(-73.5,10.),(-50.7,18.)]:
        h=terrain_bvh.ray_cast((x,y,100.),(0,0,-1))[0].z
        gb.add_cylinder((x,y,h-.07),.94,.94,.16,28,"Coroamento")
        gb.add_cylinder((x,y,h+.09),.85,.85,.025,28,"Terra")
        for k in range(14):
            a=math.tau*k/14
            gb.add_icosphere((x+.58*math.cos(a),y+.58*math.sin(a),h+.21),.26,
                             "Trepadeira",2,(1.,1.,.65+.28*math.sin(k*2.4)))
    # Powder-coated fence follows the outside of the pool terrace.
    # Separate runs preserve access from the promenade and the clubhouse.
    for run in [[kids_world(.15,-29.5),(-50.,1.),(-56.,-1.6),(-62.,-1.4),
                 (-67.,3.2),(-71.,6.2),(-76.,8.2),(-80.5,13.),(-81.,19.)],
                [(-81.,21.6),(-79.8,26.),(-75.,31.),(-69.,34.),(-64.,36.),
                 (-61.5,39.5),(-55.,41.),(-51.,40.5)],
                [(-48.5,41.3),kids_world(-22.,2.45),kids_world(-19.8,2.45)]]:
        for a,b in zip(run,run[1:]):
            length=math.dist(a,b)
            yaw=math.atan2(b[1]-a[1],b[0]-a[0])
            panels=math.ceil(length/1.9)
            span=length/panels
            def height(t):
                x,y=a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
                hit=terrain_bvh.ray_cast((x,y,80),(0,0,-1))[0]
                return hit.z if hit else 21.
            for j in range(panels):
                z0,z1=height(j/panels),height((j+1)/panels)
                start=local_to_world((*a,z0),yaw,j*span,0,0)
                for k in range(13):
                    t=k/13
                    width=.062 if k==0 else .022
                    gb.add_box(local_to_world(start,yaw,t*span,0,.55+(z1-z0)*t),
                               (width,width,1.23 if k==0 else 1.14),"Grade Clube",yaw)
                for h in (.12,1.08):
                    gb.add_box(local_to_world(start,yaw,span*.5,0,h+(z1-z0)*.5),
                               (.048,math.hypot(span,z1-z0)+.015,.046), "Grade Clube",
                               yaw-math.pi/2,math.atan2(z1-z0,span))
    # Furniture follows the dry perimeter of the basin.
    for x,y,yaw,count in [(-73.,28.8,-.55,4),(-67.,31.3,-.22,4),(-69.,9.8,3.14,3)]:
        def part(u,v,z,w,d,h,mat,pitch=0):
            gb.add_box(local_to_world((x,y,21.),yaw,u,v,z),(w,d,h),mat,yaw,pitch)
        for j in range(count):
            u=(j-(count-1)/2)*1.16
            for side in (-.31,.31):
                part(u+side,0,.32,.055,1.87,.068,"Caixilho")
                for v in (-.72,.72):
                    part(u+side,v,.15,.055,.085,.33,"Caixilho")
                part(u+side,.68,.63,.05,.92,.065,"Caixilho",.83)
            for k in range(11):
                part(u,-.91+k*.12,.374,.65,.107,.048,"Caixilho")
            for k in range(7):
                part(u,.36+k*.098,.43+k*.107,.65,.121,.05,"Caixilho",.83)
    # Rounded timber apron at the bar, integrated into the bridge landing.
    gb.add_cylinder((-53.65,14.45,20.57),3.68,3.68,.474,56,"Ilha Clube")
    for x,y in [(-55.65,15.8),(-52.8,16.5),(-70.2,31.1),(-66.1,9.2)]:
        for r,z,h in ((.26,21.,.05),(.05,21.04,.66),(.48,21.69,.065)):
            gb.add_cylinder((x,y,z),r,r,h,20,"Trama")
        for side in (-1,1):
            gb.add_box((x+side*.78,y,21.44),(.42,.47,.064),"Trama")
            gb.add_box((x+side*.97,y,21.69),(.046,.47,.49),"Trama")
            for dx in (-.17,.17):
                for dy in (-.19,.19):
                    gb.add_box((x+side*.78+dx,y+dy,21.21),(.032,.032,.42),"Metal Escuro")


# The channel crosses paths 2 and 25 transversely, then winds between
# the south fence and the promenade. Cross path 25 again before the pool.
STREAM_PTS = [
    (-25.65,-39.46), (-22,-41.7), (-17,-43.2), (-12,-48.3),
    (-8,-50.3), (-3,-50.4), (2,-51.5), (7,-55.1), (11,-55.9),
    (16,-55.5), (20,-56.8), (25,-58.5), (30,-58.1), (35,-56.4),
    (37.8,-57.1), (39.4,-59.7), (39.6,-63), (39.6,-66.3),
    (39.6,-69.5), (39.6,-72.8)
]


def stream_sections(bvh):
    # Sample a Catmull-Rom centreline with variable width and a rounded end.
    samples = []
    pts = [STREAM_PTS[0], *STREAM_PTS, STREAM_PTS[-1]]
    for a,b,c,d in zip(pts,pts[1:],pts[2:],pts[3:]):
        count = math.ceil(math.dist(b,c)/.31)
        for i in range(count):
            t = i/count
            x,y = [.5*(2*q+(r-p)*t+(2*p-5*q+4*r-s)*t*t+
                       (-p+3*q-3*r+s)*t**3) for p,q,r,s in zip(a,b,c,d)]
            width = 1.12 + .12*math.sin(x*.63) + .08*math.sin(x*.24)
            # The terminal pool is on the southern lawn beyond the walk.
            if y < -66.3:
                width = max(width if y > -69.5 else 0,
                            2.58*math.sqrt(max(0,1-((y+69.5)/3.3)**2)))
            hit = bvh.ray_cast((x,y,200),(0,0,-1))[0]
            z = 21.58 if x < -24 else hit.z+.025
            if y < -59:
                # Lower the channel through the crossing, then blend into
                # a single horizontal water plane for the rounded pool.
                z -= .08*max(0.,1-abs(y+63)/4)
                z += (23.94-z)*max(0.,min(1.,(-y-64.8)/2.4))
            samples.append((x,y,z,width))
    samples.append((*STREAM_PTS[-1],23.94,.04))
    return samples


def carve_stream(terrain, sections, paving):
    # Grade the channel and banks. Keep the existing walkable surface
    # at each crossing so both physics engines see solid ground there.
    tree = mathutils.kdtree.KDTree(len(sections))
    for i,(x,y,z,w) in enumerate(sections):
        tree.insert((x,y,0),i)
    tree.balance()
    def nearest(point):
        _,idx,_ = tree.find((point.x,point.y,0))
        x,y,z,w = sections[idx]
        return math.hypot(point.x-x,point.y-y)-w, z

    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(me)
    # Split longest edges first and connect every midpoint to the opposite
    # vertex. Generic ngon triangulation may skip collinear bank samples.
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    for _ in range(7):
        edges = [e for e in bm.edges if e.calc_length() > .45 and
                 nearest(mw @ ((e.verts[0].co + e.verts[1].co)*.5))[0] < 2.8]
        if not edges:
            break
        for e in sorted(edges,key=lambda edge: edge.calc_length(),reverse=True):
            opposite = [(face,next(v for v in face.verts if v not in e.verts))
                        for face in e.link_faces]
            _,mid = bmesh.utils.edge_split(e,e.verts[0],.5)
            for face,v in opposite:
                bmesh.utils.face_split(face,mid,v)
    for v in bm.verts:
        p = mw @ v.co
        dist,z = nearest(p)
        if dist > .85 or p.x < -25.9 or paving.contains(p.x,p.y,-.32):
            continue
        bank = z-.34+.37*min(1,max(0,(dist+.71)/.81))
        t = max(0,min(1,(dist-.1)/.75))
        p.z = bank*(1-t)+p.z*t
        v.co = inv @ p
    bed = me.materials.find("Leito")
    for face in bm.faces:
        p = mw @ face.calc_center_median()
        if nearest(p)[0] < .1 and not paving.contains(p.x,p.y,-.32):
            face.material_index = bed
    bm.to_mesh(me)
    bm.free()
    me.update()


def build_stream(gb, sections, paving):
    rng = random.Random(310)
    rows = []
    banks = []
    water_zones = []
    for i,(x,y,z,width) in enumerate(sections):
        ax,ay = sections[max(i-1,0)][:2]
        bx,by = sections[min(i+1,len(sections)-1)][:2]
        length = math.hypot(bx-ax,by-ay)
        nx,ny = (ay-by)/length,(bx-ax)/length
        row = []
        for side in (1,-1):
            u,v = x+nx*side*width,y+ny*side*width
            row.append(gb.bm.verts.new((u,v,z)))
            if i >= 2 and not paving.contains(u,v,.61):
                banks.append((u,v,z,side*nx,side*ny))
        rows.append(row)
        if i%2 == 0 and width > .4 and not paving.contains(x,y,width):
            water_zones.append(dict(name="Riacho",x=round(x,3),z=round(y,3),y=round(z-20,3),
                                    rx=round(width,3),rz=round(width,3),depth=.35))
    for a,b in zip(rows,rows[1:]):
        gb.bm.faces.new((a[0],a[1],b[1],b[0])).material_index = gb.mat("Lago")
    for i,(x,y,z,nx,ny) in enumerate(banks):
        r = rng.uniform(.17,.34)
        offset = rng.uniform(-.065,.07)
        gb.add_icosphere((x+nx*offset,y+ny*offset,z-.024),r,
                         rng.choice(("Granito","Seixo")),2 if r>.235 else 1,(1.17,1,.72))
        if i%3 == 0:
            gb.add_icosphere((x-nx*.29,y-ny*.29,z-.13),.105,"Seixo",1,(1.25,1,.73))
        if rng.random() < .055:
            for j in range(3):
                off = .53+j*.165
                gb.add_cylinder((x-nx*off,y-ny*off,z+.012+j*.002),.122,.12,.006,12,"Ninfeia")
    return water_zones


def bank_radius(a):
    return 1 + .07*math.sin(2*a+.4) - .055*math.cos(3*a)


def carve_pond(terrain):
    me = terrain.data
    mw = terrain.matrix_world
    inv = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(me)
    near = [e for e in bm.edges if math.dist((mw @ e.verts[0].co).xy, POND) < 10 and e.calc_length() > .55]
    if near:
        bmesh.ops.subdivide_edges(bm, edges=near, cuts=3, use_grid_fill=True)
    for v in bm.verts:
        w = mw @ v.co
        x,y = rot2d(w.x-POND[0], w.y-POND[1], -POND_ANGLE)
        u,vv = x/7.4, y/5
        r = math.hypot(u,vv)/bank_radius(math.atan2(vv,u))
        if r < 1.05:
            t = min(1,max(0,(r-.55)/.5))
            w.z = 21.12 + .41*t*t*(3-2*t)
            v.co = inv @ w
    bed = len(me.materials)
    me.materials.append(get_or_create_blender_mat("Leito"))
    for face in bm.faces:
        w = mw @ face.calc_center_median()
        x,y = rot2d(w.x-POND[0], w.y-POND[1], -POND_ANGLE)
        if math.hypot(x/7.4,y/5) < bank_radius(math.atan2(y/5,x/7.4)):
            face.material_index = bed
    bm.to_mesh(me)
    bm.free()
    me.update()


def build_real_koi_lake_stream_and_quiosque(gb, fdg_b, terrain_bvh):
    pz = 21.58
    rng = random.Random(42)
    m_water = gb.mat("Lago")
    def point(x,y,z):
        return local_to_world((*POND,pz), POND_ANGLE, x,y,z)

    rim = []
    for i in range(144):
        a = math.tau*i/144
        x,y = 7.4*math.cos(a)*bank_radius(a), 5*math.sin(a)*bank_radius(a)
        rim.append(point(x,y,0))
        if x > 0 and abs(y+.28) < 1.24:
            continue
        for offset in (rng.uniform(.935,.982),rng.uniform(1.005,1.063)):
            r = rng.uniform(.125,.235) if offset < 1 else rng.uniform(.155,.461)
            gb.add_icosphere(point(x*offset,y*offset,rng.uniform(-.105,-.025)),r,
                             rng.choice(["Seixo","Granito"]),2,(rng.uniform(.96,1.4),1,rng.uniform(.56,.91)))
        for j in range(3):
            k = rng.uniform(.68,1.1)
            sx,sy,_ = point(x*k+rng.uniform(-.15,.15),y*k,0)
            hit = terrain_bvh.ray_cast((sx,sy,200),(0,0,-1))[0]
            if hit:
                gb.add_icosphere(hit,rng.uniform(.065,.16),"Seixo",1,(1.35,1,.7))
    center = gb.bm.verts.new((*POND,pz))
    rim = [gb.bm.verts.new(v) for v in rim]
    for a,b in zip(rim,rim[1:]+rim[:1]):
        gb.bm.faces.new((center,a,b)).material_index = m_water

    # Planked platforms with recessed joists and submerged supports.
    for x,y,w,n in [(-7,0,3,21),(0,4.65,3.9,13)]:
        for side in (-1,1):
            gb.add_box(point(x+side*w*.38,y,.176),(.13,n*.19,.15),"Madeira Escura",POND_ANGLE)
            for end in (-1,1):
                gb.add_cylinder(point(x+side*w*.38,y+end*n*.075,-.48),.105,.105,.64,10,"Madeira Escura")
        for k in range(n):
            gb.add_box(point(x,y+(k-(n-1)*.5)*.19,.285),(w,.181,.07),"Deck",POND_ANGLE)
    for k in range(10):
        a = math.tau*k/10
        gb.add_icosphere(point(.43*math.cos(a),.43*math.sin(a),.015),rng.uniform(.21,.35),"Granito",2,(1,1,.8))
    gb.add_cylinder((*POND,pz-.24),.42,.22,.42,16,"Granito")
    for x,y in [(-3.5,-2.8),(3.5,2.45),(1,-3.85)]:
        for k in range(9):
            gb.add_cylinder(point(x+rng.uniform(-.64,.64),y+rng.uniform(-.52,.52),.012+k*.0015),.135,.131,.006,14,"Ninfeia")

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

    return (*POND, pz + .18), pz


def build_sports_courts_separated(gb, fdg_b, terrain_bvh):
    """Build all 3 sports areas in their EXACT real-world separated zones (Image 4 & User's Image 5!):
      1) Quadra de Tênis + Pavilhão (TPX_Buildings_28) at the NW plateau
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
            if base_z > .9 and side in gate_sides:
                pts = [(a[0], y) for y in (half_l, 9., 5., 1.5, -1.5, -5., -9., -half_l)]
                n = len(pts)-1
            for k in range(n):
                t_mid = (k + 0.5) / n
                is_gate = side in gate_sides and (k == n//2 if base_z > .9 else abs(t_mid-.5) < .14)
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
    tq_xy = TENNIS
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
    sc_yaw = FIELD_YAW
    sc_o = (*FIELD, 23.23)  # finished turf 6 cm above the graded lawn
    sk_o = local_to_world(sc_o, sc_yaw, 14.5, -3.5, 0.0)
    lobe1_xy = local_to_world(sk_o, sc_yaw, 0.0, -2.35, 0.0)[:2]  # Deep circular main bowl (R1=3.75m)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, 0, -0.50), (18.2, 27.6, 1.25), "Pedra", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, 0, 0.16), (17.5, 27.0, 0.18), "Grama Society", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, 0, 0.27), (15.8, 0.15, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, -7.9, 0, 0.27), (0.15, 25.0, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw,  7.9, 0, 0.27), (0.15, 25.0, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0, -12.5, 0.27), (15.8, 0.15, 0.03), "Marcação", sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw, 0,  12.5, 0.27), (15.8, 0.15, 0.03), "Marcação", sc_yaw)
    # Split the kickboard at the same opening as the mesh. Two sliding
    # leaves are parked against the outside panels, leaving 3 m clear.
    gb.add_box(local_to_world(sc_o, sc_yaw, 8.8, 0, .56), (.24,27.2,.92), "Madeira Escura", sc_yaw)
    for side in (-1,1):
        gb.add_box(local_to_world(sc_o, sc_yaw, -8.8, side*7.55, .56), (.24,12.1,.92), "Madeira Escura", sc_yaw)
        for end in (1.5, 3.):
            gb.add_box(local_to_world(sc_o, sc_yaw, -8.99, side*end, 1.51), (.09,.09,2.52), "Metal Branco", sc_yaw)
        for height in (.32, 1.04, 2.75):
            gb.add_box(local_to_world(sc_o, sc_yaw, -8.99, side*2.25, height), (.09,1.5,.09), "Metal Branco", sc_yaw)
        for k in range(1,10):
            gb.add_cylinder(local_to_world(sc_o, sc_yaw,-8.99,side*(1.5+k*.15),1.04),.018,.018,1.71,6,"Metal Escuro")
    gb.add_box(local_to_world(sc_o, sc_yaw,-8.91,0,2.8),(.16,3.16,.12),"Metal Branco",sc_yaw)
    gb.add_box(local_to_world(sc_o, sc_yaw,-9.16,0,.205),(.86,3.,.09),"Piso",sc_yaw)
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
        for sy in (-4.4, -0.55, 4.4):
            gb.add_cylinder(local_to_world(sp_o, sc_yaw, sx, sy, 0.12), 0.12, 0.12, 2.6, 6, "Madeira Escura")
    gb.add_box(local_to_world(sp_o, sc_yaw, 0, 0, 3.04), (5.6, 11.8, 0.55), "Telhado", sc_yaw)

    # TRUE SUNKEN FIGURE-8 (PEANUT) CONCRETE SKATE BOWL — faithful to real photo (deep circular main bowl + connected pocket + wide deck + coping + hedge!)
    z_deck = 23.47
    bowl_depth = 1.18
    n_ang = 48
    n_curve = 6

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
    pr_o = PLAZA
    loc_pr, _, _, _ = terrain_bvh.ray_cast((pr_o[0], pr_o[1], 200.0), (0, 0, -1), 400.0)
    prz = loc_pr.z if loc_pr else z_deck - 0.12
    gb.add_cylinder((pr_o[0], pr_o[1], prz - 0.18), 4.4, 4.4, 0.24, 40, "Piso")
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
    for px, py in PLAYGROUNDS:
        loc, _, _, _ = terrain_bvh.ray_cast((px, py, 200.0), (0, 0, -1), 400.0)
        pz = loc.z if loc else 20.0
        gb.add_cylinder((px, py, pz - 0.35), 5.2, 5.2, 0.39, 40, "Borracha Parque")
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

    # 4. Pedestrian bollard lights along NE Alameda (Payload Road!)
    for i in range(len(route_blender) - 1):
        if i % 2 == 1:
            continue
        a, b = route_blender[i], route_blender[i + 1]
        mx, my, mz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5
        dx, dy = b[0] - a[0], b[1] - a[1]
        seg = math.hypot(dx, dy)
        ang = math.atan2(dy, dx)
        if i % 4 == 0:
            nx, ny = dy / max(seg, 1e-4), -dx / max(seg, 1e-4)
            bx, by = mx + nx * 4.6, my + ny * 4.6
            loc_b, _, _, _ = terrain_bvh.ray_cast((bx, by, 200.0), (0, 0, -1), 400.0)
            if loc_b:
                gb.add_cylinder((bx, by, loc_b.z), 0.10, 0.09, 0.85, 6, "Metal Escuro")
                gb.add_cylinder((bx, by, loc_b.z + 0.85), 0.09, 0.09, 0.16, 6, "Luz Quente")


def build_tropical_palms(gb, terrain_bvh, paving):
    palm_spots = [
        (-32.5, 15.5, 11.5), (-48.0, 39.0, 12.0), (-78.6, 19., 10.5), (-31.1, 3.6, 11.0),
        (-69.7, 29.8, 9.2), (-64., 32.8, 8.4), (-73.5, 10., 9.6), (-50.7, 18., 9.1),
        (-24.0, 42.0, 12.5), (-5.0, 32.0, 11.0), (-95.5, 43.2, 13.0), (-92.5, 40.8, 12.5),
        (-74.0, 110.0, 11.5), (-56.0, 96.0, 12.0), (-36.0, 76.0, 11.0), (-18.0, 58.0, 12.0),
        (2.0, 35.0, 11.5), (14.0, 11.0, 12.5), (34.0, -12.0, 11.0), (58.0, -28.0, 12.0),
        (78.0, -40.0, 11.5), (104.0, -56.0, 11.0), (126.0, -72.0, 12.0),
        # Around real Koi Pond & Quiosque (-31, -35)!
        (-42.0, -32.0, 11.0), (-18.0, -24.0, 10.5), (-26.0, -48.0, 10.0),
        # Around Tennis, Society & Poliesportiva (clear of Pavilions & Courts!)
        (-67.5, 87.5, 11.5), (-105.0, 104.0, 10.5), (16.0, -24.0, 11.0), (62.0, -52.0, 11.5),
        (106.0, -54.0, 10.5),
        # Flanking Tower Lobbies
        (-125.0, 96.0, 10.5), (-115.0, 32.0, 11.0), (-86.0, -22.0, 11.5), (-40.0, -64.0, 10.5),
        (16.0, -74.0, 11.0), (76.0, -84.0, 10.5), (138.0, -98.0, 11.0),
    ]
    palm_crowns = []  # flat Unity floats: x, y, z, scale (for curved feathery alpha-cutout fronds!)
    for px, py, h in palm_spots:
        if club_footprint(px,py) or paving.contains(px,py,.5):
            continue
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


def build_garden_vegetation(terrain_bvh, all_road_chains, clear_zones, paving):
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
        if club_footprint(x,y) or paving.contains(x,y,1.2*scale) or blocked(x,y) or any(math.hypot(x-u,y-v) < r+.5 for u,v,r in clear_zones):
            return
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


class Paving:
    """Index the full width of each path, including both curbs."""
    def __init__(self, roads):
        self.cells = {}
        for road in roads:
            radius = 4.05 if road["name"] in ALAMEDA_ROADS else 1.5
            for chain in road["chains"]:
                for (x, y), (u, v) in zip(chain, chain[1:]):
                    dx, dy = u-x, v-y
                    for a in range(math.floor((min(x,u)-6)/8), math.floor((max(x,u)+6)/8)+1):
                        for b in range(math.floor((min(y,v)-6)/8), math.floor((max(y,v)+6)/8)+1):
                            self.cells.setdefault((a,b), []).append((x,y,dx,dy,max(dx*dx+dy*dy,1e-9),radius))

    def contains(self, x, y, margin):
        for u,v,dx,dy,length2,r in self.cells.get((x//8,y//8), ()):
            t = min(1, max(0, ((x-u)*dx+(y-v)*dy)/length2))
            if (x-u-t*dx)**2 + (y-v-t*dy)**2 < (r+margin)**2:
                return True
        return False


def sample_grass_tufts(terrain, bvh, paving, clear_zones):
    # Stratified samples stay evenly distributed regardless of mesh density.
    rng = random.Random(2026)
    me = terrain.data
    # Tree clearance is intentionally wider than the low cover along the bank.
    # Replace broad tree exclusions with actual occupied footprints.
    tree_only = {POND, FIELD, (19.6,-40.4), (44.4,-42.5), TENNIS,
                 (-77.1,102.), (-8.,-18.), (92.,-61.5), GYM, (27.8,23.)}
    clear_zones = [zone for zone in clear_zones if zone[:2] not in tree_only]

    def on_structure(x,y):
        sx,sy = rot2d(x-FIELD[0],y-FIELD[1],-FIELD_YAW)
        tx,ty = rot2d(x-TENNIS[0],y-TENNIS[1],-math.radians(17))
        px,py = rot2d(x-92,y+61.5,-math.radians(55))
        ex,ey = rot2d(x-27.8,y-23,-math.radians(-48))
        return ((abs(sx)<9.42 and abs(sy)<14.05) or
                (abs(sx+11.9)<2.7 and abs(sy+1.5)<5.7) or
                skate_distance(x,y)<2.43 or
                (abs(tx)<8.9 and abs(ty)<17.2) or
                (abs(tx-11.4)<2.9 and abs(ty+3.5)<6.9) or
                (abs(px)<9.3 and abs(py)<13.3) or
                (abs(ex)<2.7 and abs(ey)<4.8) or
                (abs(x-GYM[0])<4.1 and abs(y-GYM[1])<5.45))
    lawn = [me.materials[f.material_index].name.startswith("Grama") for f in me.polygons]
    tufts = []
    for a in range(-330, 350):
        for b in range(-260, 280):
            x, y = a*.5+rng.uniform(-.2,.2), b*.5+rng.uniform(-.2,.2)
            hit, n, face, _ = bvh.ray_cast((x, y, 200), (0,0,-1))
            if not hit or not lawn[face] or n.z < .76 or paving.contains(x,y,.45):
                continue
            if club_footprint(x,y) or on_structure(x,y) or any((x-u)**2+(y-v)**2 < r*r for u,v,r in clear_zones):
                continue
            if math.dist((x,y),POND) < 10:
                u,v = rot2d(x-POND[0],y-POND[1],-POND_ANGLE)
                if math.hypot(u/7.4,v/5) < bank_radius(math.atan2(v/5,u/7.4)) + .085:
                    continue
                if (abs(u+7)<1.8 and abs(v)<2.3) or (abs(u)<2.25 and abs(v-4.65)<1.55):
                    continue
            tufts.extend((round(x,2), round(hit.z-20,3), round(y,2)))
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
    paving = Paving(fdg_roads)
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

    repair_old_lake(terrain)
    # Grade dead-flat leveled plateaus in base terrain mesh under all 3 sports courts (ZERO floating, ZERO dirt poking through!)
    flatten_terrain_plateau(terrain, TENNIS, math.radians(17.0), 14.8, 18.2, 16.82, margin=9.5)  # Quadra de Tênis + Pavilhão
    flatten_terrain_plateau(terrain, (34.5,-38.5), FIELD_YAW, 18.5, 15.2, 23.42, margin=8)
    flatten_terrain_plateau(terrain, PLAZA, 0, 4.5, 4.5, 23.82, margin=4)
    flatten_terrain_plateau(terrain, ( 92.0, -61.5), math.radians(55.0),  9.8, 13.8, 25.92, margin=8.0)  # Quadra Poliesportiva
    for xy in PLAYGROUNDS:
        ground = terrain_bvh.ray_cast((*xy, 200), (0, 0, -1))[0]
        flatten_terrain_plateau(terrain, xy, 0, 5.5, 5.5, ground.z, margin=4)
    flatten_terrain_plateau(terrain, (-23, 8.5), 0, 5.8, 11, 21.10, margin=4)
    flatten_terrain_plateau(terrain, POND, POND_ANGLE, 8, 5.5, 21.53, margin=4)
    carve_pond(terrain)
    grade_club(terrain)
    replace_kids_basin(terrain)
    flatten_terrain_plateau(terrain, CLUB_ORIGIN[:2], CLUB_YAW, 3.38, 8.42, 20.36, margin=.62)
    # Carve recessed figure-8 peanut cavity for Pista de Skate bowl so zero grass pokes into either lobe!
    carve_skate_bowl_cavity(terrain)
    bpy.context.view_layer.update()
    # Rebuild terrain BVH after grading plateaus & carving wet-bar/skate cavities so every road, post, pavilion & spawn snaps cleanly!
    terrain_bvh = mathutils.bvhtree.BVHTree.FromObject(terrain, bpy.context.evaluated_depsgraph_get())

    # Use the uncut terrain for paths. Only the grass, water and sports
    # objects sample the finished ground after excavation.
    path_bvh = terrain_bvh
    sections = stream_sections(path_bvh)
    carve_stream(terrain, sections, paving)
    bpy.context.view_layer.update()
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
        (-31.5, -35.5, 8.6),   # Real Koi Pond inside oval
        (-22.4, -30.3,  4.9),   # Red-brick Quiosque
        ( 31.5, -38.5, 18.5),   # Campo Society
        ( 19.6, -40.4,  8.0),   # Pavilhão Campo Society
        (*PLAZA, 5.0),
        ( 44.4, -42.5,  8.5),   # Pista de Skate
        ( 92.0, -61.5, 16.5),   # Quadra Poliesportiva
        (*TENNIS, 19.0),   # Quadra de Tênis
        (-77.1, 102.0,  8.5),   # Pavilhão Quadra de Tênis
        (*GYM, 6.4),   # Academia Externa
        (*TENT, 6.1),   # White Gazebo
        (-94.0,  42.0,  7.5),   # Praça das Orquídeas
        ( -8.0, -18.0,  8.5),   # Control Zone Plaza
        ( 27.8,  23.0,  8.0),   # Portaria / Entrada
    ]
    clear_zones.extend((*xy, 5.5) for xy in PLAYGROUNDS)
    clear_zones.extend((x,y,width+.52) for x,y,z,width in sections[::4])
    clear_zones.append((*STREAM_PTS[-1],1.3))

    trees_obj = bpy.data.objects.get("Árvores simplificadas")
    if trees_obj:
        prune_obstructing_trees(trees_obj, all_road_chains, clear_zones, paving)

    # Create AAA Forte do Golf collection
    aaa_col = bpy.data.collections.new("08  Forte do Golf AAA")
    bpy.context.scene.collection.children.link(aaa_col)

    # 3. Drape ALL 18 exact FDG_NOVO roads & walkways onto the high-res terrain!
    roads_gb = GeoBuilder("Vias_e_Caminhos_FDG_Exatos", aaa_col)
    for road in fdg_roads:
        name = road["name"]
        for chain in road["chains"]:
            if name in ALAMEDA_ROADS:
                roads_gb.add_ribbon(chain,6.2,path_bvh,"Via",lift_z=.06,curb_mat="Meio Fio",curb_w=.95)
            else:
                width = 3.0 if name in WIDE_PATHS else 2.7
                roads_gb.add_ribbon(chain,width,path_bvh,"Piso",lift_z=.09)
    roads_obj = roads_gb.finalize()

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
    build_casa_clube(clube_gb)
    clube_ref.hide_viewport = True; clube_ref.hide_render = True
    apoio_ref.hide_viewport = True; apoio_ref.hide_render = True
    clube_obj = clube_gb.finalize()

    # 6. Build Pool Resort Props
    pool_gb = GeoBuilder("Piscinas_Resort_Props", aaa_col)
    rebuild_adult_pool()
    build_pool_resort_details(pool_gb, terrain_bvh)
    pool_props_obj = pool_gb.finalize()

    # 7. Build REAL Koi Lake + Winding Stream (Riacho) + Red-Brick Quiosque!
    lago_gb = GeoBuilder("Lago_Riacho_e_Quiosque_Real", aaa_col)
    stream_zones = build_stream(lago_gb, sections, paving)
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
    palm_crowns = build_tropical_palms(palm_gb, terrain_bvh, paving)
    palms_obj = palm_gb.finalize()

    # 11. Generate curated tropical garden vegetation (shrubs, strappy clumps, agaves, bromeliads!)
    garden_shrubs = build_garden_vegetation(terrain_bvh, all_road_chains, clear_zones, paving)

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
    red_ctrl = make_spawn_cluster(terrain_bvh, (51.0, -53.0), (-8.0, -18.0), squad_offsets)

    grass_tufts = sample_grass_tufts(terrain, terrain_bvh, paving, clear_zones)

    pond_unity_y = round(pond_z - ANCHOR_BLENDER[2], 3)
    water_zones = [
        {"name": "Piscina Adulta", "x": -62.0, "y": 0.72, "z": 19.2, "rx": 14.5, "rz": 16.5, "depth": 1.15},
        {"name": "Piscina Infantil", "x": -39., "y": .70, "z": 7., "rx": 12., "rz": 12., "depth": .55,
         "outline": [round(c,3) for xy in KIDS_RIM for c in kids_world(*xy)]},
        {"name": "Lago das Carpas", "x": -31.5, "y": pond_unity_y, "z": -35.5, "rx": 7.6, "rz": 5.4, "depth": 0.46},
    ] + stream_zones
    for u in range(-3,4):
        for v in range(-8,9):
            x,y,z = local_to_world(CLUB_ORIGIN,CLUB_YAW,u,v,-.098)
            water_zones.append(dict(name="Piscina aquecida", x=round(x,3),z=round(y,3),
                                    y=round(z-20,3),rx=.72,rz=.72,depth=.44))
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

"""Export Mapa reconstruido.blend (collections 01..06) into TheDrs Alpha map JSON.

Run inside Blender:
  blender --background --factory-startup "Mapa reconstruído.blend" --python Tools/import_blend.py -- Assets/Resources/TheDrs/Maps/reconstruido.json
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import mathutils

PLAYABLE_COLLECTIONS = [
    "01  Terreno e circulação",
    "02  Piscinas e lago",
    "03  Muros",
    "04  Vegetação",
    "05  Volumes de referência",
    "06  Navegação",
]

# Surface enum in SandboxMatchView.cs:
# 0=Wall, 1=Floor, 2=Wood, 3=Metal, 4=Bricks, 5=Tiles, 6=Terrain, 7=Water, 8=Glass
MATERIAL_SURFACE = {
    "Via": 1,               # ConcreteFloor
    "Piso": 5,              # Tiles
    "Deck": 2,              # Wood
    "Quadra verde": 1,      # ConcreteFloor
    "Quadra terracota": 1,  # ConcreteFloor
    "Marcação": 1,          # ConcreteFloor
    "Borda piscina": 5,     # Tiles
    "Piscina": 7,           # Water (animated)
    "Lago": 7,              # Water (animated)
    "Pedra": 4,             # Bricks / stone
    "Topo do muro": 0,      # ConcreteWall
    "Terrapleno": 6,        # Terrain
    "Grama 1": 6,           # Terrain
    "Grama 2": 6,           # Terrain
    "Grama 3": 6,           # Terrain
    "Grama 4": 6,           # Terrain
    "Mata 1": 6,            # Terrain
    "Mata 2": 6,            # Terrain
    "Mata 3": 6,            # Terrain
    "Tronco": 2,            # Wood
    "Folha 1": 6,           # Terrain
    "Folha 2": 6,           # Terrain
    "Folha 3": 6,           # Terrain
    "Folha 4": 6,           # Terrain
    "Folha 5": 6,           # Terrain
    "Folha 6": 6,           # Terrain
    "Volume": 0,            # ConcreteWall (Bloco A..G alpha blockout)
    "Cobertura": 3,         # Metal
    "Faixa": 3,             # Metal / architectural trim
    "Clube": 0,             # ConcreteWall
    "Telhado": 4,           # Bricks / terracotta roof
}

# Materials that render visually but should NOT block players/bullets
NO_COLLIDE_MATERIALS = {
    "Folha 1", "Folha 2", "Folha 3", "Folha 4", "Folha 5", "Folha 6",
    "Marcação",
}

# Anchor in Blender coordinates (center near Central Plaza, ground shifted so main level ~Y=0)
ANCHOR_BLENDER = (0.0, 0.0, 20.0)


def blender_to_unity(v):
    """Map Blender (X, Y, Z_up) -> Unity (X, Y_up, Z)."""
    return (
        round(v[0] - ANCHOR_BLENDER[0], 3),
        round(v[2] - ANCHOR_BLENDER[2], 3),
        round(v[1] - ANCHOR_BLENDER[1], 3),
    )


def vec_dict(u):
    return {"x": round(u[0], 4), "y": round(u[1], 4), "z": round(u[2], 4)}


def linear_to_srgb_byte(c, surface):
    c = max(0.0, min(1.0, float(c)))
    s = pow(c, 1.0 / 2.2)
    # Compensate for MapSurface.shader multiplying albedo texture (~0.55 avg) by vertex color
    if surface != 7:  # Water ignores _MainTex in shader
        s = min(1.0, s * 1.28 + 0.08)
    return max(0, min(255, int(round(s * 255.0))))


def get_material_rgb(mat_name, surface):
    mat = bpy.data.materials.get(mat_name)
    col = (0.65, 0.65, 0.65)
    if mat and mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                inp = n.inputs.get("Base Color")
                if inp:
                    dv = inp.default_value
                    col = (dv[0], dv[1], dv[2])
                    break
    if mat_name == "Marcação":
        return (248, 244, 224)
    if mat_name == "Piscina":
        return (62, 186, 222)
    if mat_name == "Lago":
        return (44, 126, 134)
    if mat_name == "Via":
        # Clean readable asphalt gray
        return (142, 148, 144)
    if mat_name == "Volume":
        # Clean alpha architectural cream/gray blockout
        return (218, 214, 200)
    if mat_name == "Faixa":
        return (118, 136, 144)
    return tuple(linear_to_srgb_byte(c, surface) for c in col)


def build_bvh(obj):
    return mathutils.bvhtree.BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())


def ray_terrain(bvh, x, y):
    loc, norm, idx, dist = bvh.ray_cast((x, y, 200.0), (0.0, 0.0, -1.0), 400.0)
    return loc, norm, idx


def yaw_unity_towards(from_u, to_u):
    dx = to_u[0] - from_u[0]
    dz = to_u[2] - from_u[2]
    return round(math.degrees(math.atan2(dx, dz)), 2)


def make_spawn_cluster(bvh, center_xy, look_target_xy, offsets, min_clearance_bvh=None):
    """Create ground-snapped Unity spawns in a tidy formation facing look_target_xy."""
    spawns = []
    t_loc, _, _ = ray_terrain(bvh, look_target_xy[0], look_target_xy[1])
    target_u = blender_to_unity((look_target_xy[0], look_target_xy[1], t_loc.z if t_loc else 20.0))

    # Forward and right vectors in Blender XY
    fx = look_target_xy[0] - center_xy[0]
    fy = look_target_xy[1] - center_xy[1]
    fl = math.hypot(fx, fy) or 1.0
    fx /= fl
    fy /= fl
    rx, ry = fy, -fx

    for fwd_off, side_off in offsets:
        bx = center_xy[0] + fx * fwd_off + rx * side_off
        by = center_xy[1] + fy * fwd_off + ry * side_off
        loc, _, _ = ray_terrain(bvh, bx, by)
        if loc is None:
            continue
        pos_u = blender_to_unity((bx, by, loc.z + 0.08))
        spawns.append({
            "pos": vec_dict(pos_u),
            "yaw": yaw_unity_towards(pos_u, target_u),
        })
    return spawns


def trace_ne_avenue(terrain, bvh):
    """Snap guide points cleanly along the NE paved Via road from NW Bloco A to SE Bloco G."""
    me = terrain.data
    me.calc_loop_triangles()
    mw = terrain.matrix_world
    via_centers = []
    for tri in me.loop_triangles:
        mname = me.materials[tri.material_index].name
        if mname == "Via":
            pts = [mw @ me.vertices[vi].co for vi in tri.vertices]
            cx = (pts[0].x + pts[1].x + pts[2].x) / 3.0
            cy = (pts[0].y + pts[1].y + pts[2].y) / 3.0
            via_centers.append((cx, cy))

    # Route from NW Avenue (north of Quadra Verde / Bloco A) to SE Avenue (past Quadra Terracota / near Bloco G)
    # ~285m total (~95m per checkpoint) along smooth paved NE Via (0..11 deg slope)
    guides = [
        (-82.0, 123.5),
        (-73.0, 117.5),
        (-64.0, 110.5),
        (-55.0, 103.5),
        (-46.0, 96.0),
        (-38.0, 88.5),
        (-31.0, 80.5),
        (-24.5, 72.5),
        (-17.5, 65.0),
        (-10.5, 58.0),
        (-3.0, 51.0),
        (4.0, 43.5),
        (9.5, 34.5),
        (14.0, 25.0),
        (18.5, 15.5),
        (23.5, 6.5),
        (30.5, -1.0),
        (38.5, -7.5),
        (46.5, -14.0),
        (54.5, -20.0),
        (63.0, -25.8),
        (72.0, -30.8),
        (81.0, -35.2),
        (90.0, -40.5),
        (98.5, -46.2),
        (107.0, -51.8),
        (115.5, -57.2),
        (124.5, -62.8),
        (133.5, -68.8),
        (141.5, -75.5),
    ]

    snapped = []
    for gx, gy in guides:
        near = [(x, y) for x, y in via_centers if math.hypot(x - gx, y - gy) <= 8.5]
        if near:
            mx = sum(p[0] for p in near) / len(near)
            my = sum(p[1] for p in near) / len(near)
        else:
            mx, my = gx, gy
        snapped.append((mx, my))

    # Gentle 2-pass Laplacian smoothing on interior points to eliminate zigzag, then snap Z to exact terrain
    pts2d = list(snapped)
    for _ in range(2):
        nxt = [pts2d[0]]
        for i in range(1, len(pts2d) - 1):
            x = 0.25 * pts2d[i - 1][0] + 0.5 * pts2d[i][0] + 0.25 * pts2d[i + 1][0]
            y = 0.25 * pts2d[i - 1][1] + 0.5 * pts2d[i][1] + 0.25 * pts2d[i + 1][1]
            nxt.append((x, y))
        nxt.append(pts2d[-1])
        pts2d = nxt

    # Subdivide densely (~4.5m spacing) so the payload hugs hills smoothly!
    dense = []
    for i in range(len(pts2d) - 1):
        ax, ay = pts2d[i]
        bx, by = pts2d[i + 1]
        seg_len = math.hypot(bx - ax, by - ay)
        steps = max(1, int(round(seg_len / 4.5)))
        for s in range(steps):
            t = s / steps
            x = ax + (bx - ax) * t
            y = ay + (by - ay) * t
            loc, _, _ = ray_terrain(bvh, x, y)
            z = loc.z if loc else 20.0
            dense.append((x, y, z))
    lx, ly = pts2d[-1]
    loc, _, _ = ray_terrain(bvh, lx, ly)
    dense.append((lx, ly, loc.z if loc else 20.0))

    # Smooth Z slightly (moving average of 3) while keeping wheels on road (max +0.02m lift)
    z_smooth = []
    for i in range(len(dense)):
        lo = max(0, i - 1)
        hi = min(len(dense) - 1, i + 1)
        avg_z = sum(dense[j][2] for j in range(lo, hi + 1)) / (hi - lo + 1)
        # Never sink below actual road surface
        z_smooth.append(max(dense[i][2], avg_z) + 0.02)

    route_u = [vec_dict(blender_to_unity((dense[i][0], dense[i][1], z_smooth[i]))) for i in range(len(dense))]
    total = sum(
        math.dist(
            (route_u[i - 1]["x"], route_u[i - 1]["y"], route_u[i - 1]["z"]),
            (route_u[i]["x"], route_u[i]["y"], route_u[i]["z"]),
        )
        for i in range(1, len(route_u))
    )
    print(f"Route: {len(route_u)} waypoints, total length = {total:.1f}m")
    return route_u, dense


def export_map(output_path: Path):
    terrain = bpy.data.objects["Terreno contínuo com vias e pisos"]
    terrain_bvh = build_bvh(terrain)
    lim_obj = bpy.data.objects["Limite de navegação"]

    # Compute playable boundary XY box for optimizing distant outer-forest trees
    lim_verts = [lim_obj.matrix_world @ v.co for v in lim_obj.data.vertices]
    lim_center = mathutils.Vector((
        sum(v.x for v in lim_verts) / len(lim_verts),
        sum(v.y for v in lim_verts) / len(lim_verts),
        0.0,
    ))

    # Palette tracking
    tiles = []
    tile_index = {}
    tile_surfaces = []
    tile_colors = []

    def ensure_tile(mat_name):
        if mat_name not in tile_index:
            surf = MATERIAL_SURFACE.get(mat_name, 0)
            rgb = get_material_rgb(mat_name, surf)
            tile_index[mat_name] = len(tiles)
            tiles.append(mat_name)
            tile_surfaces.append(surf)
            tile_colors.append((rgb[0] << 16) | (rgb[1] << 8) | rgb[2])
        return tile_index[mat_name]

    positions = []         # flat [x, y, z, ...] in Unity coords
    vis_indices = []       # flat [i0, i1, i2, ...]
    vis_tiles = []         # material tile index per visible triangle
    col_indices = []       # flat [i0, i1, i2, ...] for physics & server raycast

    def add_mesh_object(obj, smooth_indexed=False, invisible_collider=False, lift_z=0.0, decimate_canopy=False):
        me = obj.data
        mw = obj.matrix_world
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(mw)

        if decimate_canopy:
            # Simplify high-poly tree canopies cleanly while keeping trunks intact
            # First triangulate then collapse short canopy edges
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            trunk_idx = None
            for idx, m in enumerate(me.materials):
                if m and m.name == "Tronco":
                    trunk_idx = idx
                    break
            # Keep every tree trunk and decimate foliage via temp mesh modifier for clean silhouettes
            bm.free()
            temp_me = me.copy()
            temp_obj = bpy.data.objects.new("_tmp_trees", temp_me)
            bpy.context.scene.collection.objects.link(temp_obj)
            temp_obj.matrix_world = mw

            # Separate canopy vs trunk? Even simpler: collapse modifier at 0.35 keeps silhouettes super crisp!
            mod = temp_obj.modifiers.new("Dec", "DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = 0.35
            mod.use_collapse_triangulate = True
            deps = bpy.context.evaluated_depsgraph_get()
            eval_obj = temp_obj.evaluated_get(deps)
            eval_me = eval_obj.to_mesh()
            bm = bmesh.new()
            bm.from_mesh(eval_me)
            bm.transform(mw)
            eval_obj.to_mesh_clear()
            bpy.data.objects.remove(temp_obj, do_unlink=True)
            bpy.data.meshes.remove(temp_me, do_unlink=True)
        else:
            bmesh.ops.triangulate(bm, faces=bm.faces[:])

        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        mats = [m.name if m else "Volume" for m in me.materials]

        if smooth_indexed:
            # Share vertex positions (silky smooth hillside terrain!)
            base = len(positions) // 3
            for v in bm.verts:
                u = blender_to_unity((v.co.x, v.co.y, v.co.z + lift_z))
                positions.extend(u)
            for f in bm.faces:
                if len(f.verts) != 3:
                    continue
                v0, v1, v2 = f.verts[0].index + base, f.verts[1].index + base, f.verts[2].index + base
                # Reverse winding (v0, v2, v1) to preserve outward/upward normal under Blender->Unity Y/Z swap!
                tri = (v0, v2, v1)
                if invisible_collider:
                    col_indices.extend(tri)
                else:
                    mname = mats[f.material_index] if f.material_index < len(mats) else "Volume"
                    tidx = ensure_tile(mname)
                    vis_indices.extend(tri)
                    vis_tiles.append(tidx)
                    if mname not in NO_COLLIDE_MATERIALS:
                        col_indices.extend(tri)
        else:
            # Faceted crisp normals (buildings, walls, pools, trees)
            # Deduplicate per (position, quantised normal) or emit cleanly per face
            vert_map = {}
            for f in bm.faces:
                if len(f.verts) != 3:
                    continue
                n = f.normal
                qn = (round(n.x, 2), round(n.y, 2), round(n.z, 2))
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
                # Reverse winding (v0, v2, v1) for Unity left-handed coords
                tri = (idxs[0], idxs[2], idxs[1])
                if invisible_collider:
                    col_indices.extend(tri)
                else:
                    mname = mats[f.material_index] if f.material_index < len(mats) else "Volume"
                    tidx = ensure_tile(mname)
                    vis_indices.extend(tri)
                    vis_tiles.append(tidx)
                    if mname not in NO_COLLIDE_MATERIALS:
                        # Skip tree trunk collision if far outside playable boundary (>195m or outside walls)
                        if obj.name == "Árvores simplificadas":
                            c = f.calc_center_median()
                            if c.x < -175 or c.x > 185 or c.y < -138 or c.y > 145:
                                continue
                        col_indices.extend(tri)

        bm.free()

    # Process all playable collections (01..06)
    for cname in PLAYABLE_COLLECTIONS:
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        for obj in col.objects:
            if obj.type != "MESH":
                continue
            if obj.name == "Terreno contínuo com vias e pisos":
                add_mesh_object(obj, smooth_indexed=True)
            elif obj.name == "Linhas das quadras":
                add_mesh_object(obj, smooth_indexed=False, lift_z=0.03)
            elif obj.name == "Limite de navegação":
                add_mesh_object(obj, smooth_indexed=False, invisible_collider=True)
            elif obj.name == "Árvores simplificadas":
                add_mesh_object(obj, smooth_indexed=True, decimate_canopy=True)
            else:
                add_mesh_object(obj, smooth_indexed=False)

    # Generate Payload route & spawns (Escolta / Carga)
    route_u, _ = trace_ne_avenue(terrain, terrain_bvh)

    # Formation offsets: (forward_m, side_m) — compact 2-row squad formation on wide road/plaza
    squad_offsets = [
        (0.0, 0.0), (0.0, -2.0), (0.0, 2.0),
        (-2.4, -1.2), (-2.4, 1.2), (-2.4, -3.2), (-2.4, 3.2),
        (-4.8, 0.0),
    ]

    # Escolta (Payload) stage-based spawns (Stage 0 -> CP1, Stage 1 -> CP2, Stage 2 -> CP3)
    blue_s0 = make_spawn_cluster(terrain_bvh, (-104.0, 134.0), (-82.0, 123.5), squad_offsets)
    blue_s1 = make_spawn_cluster(terrain_bvh, (-50.0, 99.0), (-14.0, 62.0), squad_offsets)
    blue_s2 = make_spawn_cluster(terrain_bvh, (15.0, 22.0), (45.0, -12.0), squad_offsets)

    red_s0 = make_spawn_cluster(terrain_bvh, (8.0, 37.0), (-20.0, 68.0), squad_offsets)
    red_s1 = make_spawn_cluster(terrain_bvh, (72.0, -31.0), (35.0, -4.0), squad_offsets)
    red_s2 = make_spawn_cluster(terrain_bvh, (158.0, -90.0), (133.5, -68.8), squad_offsets)

    # Zona de Conflito (Control): Grand Central 4-Way Paved Plaza at (-17, -21, z=21.70)
    zone_loc, _, _ = ray_terrain(terrain_bvh, -17.0, -21.0)
    zone_u = vec_dict(blender_to_unity((-17.0, -21.0, zone_loc.z if zone_loc else 21.7)))

    # Symmetrical ~63m spawns on opposite sides of Central Plaza (Bloco C plaza W vs Lago/Bloco E plaza SE)
    blue_ctrl = make_spawn_cluster(terrain_bvh, (-80.0, -18.0), (-17.0, -21.0), squad_offsets)
    red_ctrl = make_spawn_cluster(terrain_bvh, (29.0, -64.0), (-17.0, -21.0), squad_offsets)

    # Compute world bounds
    xs = positions[0::3]
    ys = positions[1::3]
    zs = positions[2::3]
    bounds = [round(min(xs), 2), round(min(ys), 2), round(min(zs), 2),
              round(max(xs), 2), round(max(ys), 2), round(max(zs), 2)]

    meta = {
        "source": "Mapa reconstruído (Alpha)",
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
        # Payload (Escolta / Carga) data
        "route": route_u,
        "checkpoints": [0.3333, 0.6667, 1.0],
        "blue": blue_s0,
        "red": red_s0,
        "blueStages": [blue_s0, blue_s1, blue_s2],
        "redStages": [red_s0, red_s1, red_s2],
        # Conflict Zone (Zona de Conflito) data
        "zone": zone_u,
        "zoneRadius": 7.0,
        "blueControle": blue_ctrl,
        "redControle": red_ctrl,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(meta, separators=(",", ":"))
    output_path.write_text(text, encoding="utf-8")
    print(
        f"Exported {output_path}: {len(positions)//3} verts, {len(vis_tiles)} vis tris, "
        f"{len(col_indices)//3} col tris, {len(route_u)} route pts, "
        f"size={len(text)/1e6:.2f} MB, bounds={bounds}"
    )


if __name__ == "__main__":
    argv = sys.argv
    if "--" in argv:
        out_arg = Path(argv[argv.index("--") + 1])
    else:
        out_arg = Path("Assets/Resources/TheDrs/Maps/reconstruido.json")
    export_map(out_arg)

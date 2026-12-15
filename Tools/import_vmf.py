"""Convert authored Source brushes and objective entities into TheDrs map data."""
import argparse
from itertools import combinations
import json
import math
from pathlib import Path
import re


TOKEN = re.compile(r'//[^\n]*|"((?:\\.|[^"\\])*)"|([{}])|([^\s{}"]+)')
NUMBER = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')
SCALE = 0.0254


def parse(path):
    root = {}
    stack = [root]
    key = None
    for match in TOKEN.finditer(path.read_text(encoding="utf-8-sig", errors="replace")):
        quoted, brace, bare = match.groups()
        quoted = bare if quoted is None else quoted
        if brace == "}":
            stack.pop()
        elif brace == "{":
            child = {}
            stack[-1].setdefault(key, []).append(child)
            stack.append(child)
            key = None
        elif quoted is not None:
            if key is None:
                key = quoted
            else:
                stack[-1].setdefault(key, []).append(quoted)
                key = None
    return root


def get(node, name, default=""):
    return node.get(name, [default])[0]


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(v):
    length = math.sqrt(dot(v, v))
    return tuple(x / length for x in v) if length > 1e-8 else (0, 0, 0)


def coordinates(value):
    return [float(n) for n in NUMBER.findall(value)]


def vector(v):
    return dict(zip(("x", "y", "z"), (round(n, 5) for n in v)))


def convert(source, output, mode):
    data = parse(source)
    entities = data.get("entity", [])
    by_class = {}
    for entity in entities:
        by_class.setdefault(get(entity, "classname"), []).append(entity)
    tracks = by_class.get("path_track", [])
    zone_entity = next(iter(by_class.get("team_control_point", [])), None)
    starts = by_class.get("info_player_teamspawn", [])
    watchers = by_class.get("team_train_watcher", [])
    if not starts:
        raise ValueError(f"{source.name} has no team spawns")

    def origin(entity):
        return coordinates(get(entity, "origin", "0 0 0"))

    layout = []
    if mode == "escolta":
        named = {get(t, "targetname"): t for t in tracks}
        for watcher in watchers:
            cursor = get(watcher, "start_node")
            end = get(watcher, "goal_node")
            route = []
            visited = set()
            while cursor in named and cursor not in visited:
                visited.add(cursor)
                track = named[cursor]
                route.append(origin(track))
                if cursor == end:
                    break
                cursor = get(track, "target")
            if len(route) > len(layout):
                layout = route
        if len(layout) < 4:
            raise ValueError(f"{source.name} has no linked payload route")
    elif zone_entity is None:
        raise ValueError(f"{source.name} has no control point")

    anchor = layout[0] if layout else origin(zone_entity)

    def point(v):
        return ((v[0] - anchor[0]) * SCALE, (v[2] - anchor[2]) * SCALE, (v[1] - anchor[1]) * SCALE)

    vertices = []
    colors = []
    solids = []
    palette = {}
    brush_nodes = list(data["world"][0].get("solid", []))
    for name in ("func_detail", "func_brush", "func_wall"):
        for entity in by_class.get(name, []):
            if get(entity, "Solidity") != "1":
                brush_nodes.extend(entity.get("solid", []))
    for brush in brush_nodes:
        planes = []
        for face in brush.get("side", []):
            numbers = coordinates(get(face, "plane"))
            if len(numbers) != 9:
                continue
            a, b, c = (point(numbers[i:i + 3]) for i in (0, 3, 6))
            normal = unit(cross(subtract(b, a), subtract(c, a)))
            if normal != (0, 0, 0):
                planes.append((normal, dot(normal, a), get(face, "material").lower()))
        if len(planes) < 4 or all("sky" in mat for _, _, mat in planes):
            continue
        if all(mat.startswith("tools/") and "clip" not in mat for _, _, mat in planes):
            continue
        corners = []
        for (a, da, _), (b, db, _), (c, dc, _) in combinations(planes, 3):
            bc, ca, ab = cross(b, c), cross(c, a), cross(a, b)
            determinant = dot(a, bc)
            if abs(determinant) < 1e-7:
                continue
            p = tuple((da * x + db * y + dc * z) / determinant for x, y, z in zip(bc, ca, ab))
            if all(dot(n, p) <= d + 0.002 for n, d, _ in planes):
                rounded = tuple(round(x, 4) for x in p)
                if rounded not in corners:
                    corners.append(rounded)
        if len(corners) < 4:
            continue
        # Sky faces bound the source editor volume and have no gameplay surface.
        if any("toolssky" in mat for _, _, mat in planes):
            continue
        solids.append({
            "bounds": [min(p[i] for p in corners) for i in range(3)] + [max(p[i] for p in corners) for i in range(3)],
            "planes": [round(v, 6) for n, d, _ in planes for v in (*n, d)],
            "triangles": len(vertices) // 9,
            "count": 0,
        })
        for n, d, material in planes:
            ring = [p for p in corners if abs(dot(n, p) - d) < 0.003]
            if len(ring) < 3:
                continue
            center = tuple(sum(p[i] for p in ring) / len(ring) for i in range(3))
            base = unit(subtract(ring[0], center))
            tangent = cross(n, base)
            ring.sort(key=lambda p: math.atan2(dot(subtract(p, center), tangent), dot(subtract(p, center), base)))
            color = -1 if material.startswith("tools/") else palette.setdefault(material, len(palette))
            for i in range(1, len(ring) - 1):
                vertices.extend(v for p in (ring[0], ring[i], ring[i + 1]) for v in p)
                colors.append(color)
        solids[-1]["count"] = len(vertices) // 9 - solids[-1]["triangles"]

    spawns = [[], []]
    for entity in starts:
        team = get(entity, "TeamNum", get(entity, "teamnum"))
        if team not in ("2", "3") or get(entity, "StartDisabled") == "1":
            continue
        p = point(origin(entity))
        spawns[0 if team == "3" else 1].append({"pos": vector(p), "yaw": 90 - coordinates(get(entity, "angles", "0 0 0"))[1]})
    if not all(spawns):
        raise ValueError(f"{source.name} is missing playable spawns on either team")
    meta = {
        "source": source.name, "mode": mode, "tiles": list(palette),
        "vertices": vertices, "colors": colors, "solids": solids,
        "blue": spawns[0], "red": spawns[1],
        "route": [vector(point(p)) for p in layout],
        "zone": vector(point(origin(zone_entity))) if zone_entity is not None else vector((0, 0, 0)),
    }
    output.write_text(json.dumps(meta, separators=(",", ":")), encoding="utf-8")
    print(f"{source.name}: {len(solids)} brushes, {len(colors)} triangles, {len(layout)} path nodes, spawns {[len(s) for s in spawns]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("mode", choices=("escolta", "controle"))
    args = parser.parse_args()
    convert(args.source, args.output, args.mode)

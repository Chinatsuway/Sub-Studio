from math import cos, hypot, radians, sin

from catalog import _csv, _number
from edits import _child, _get
from scene import center

CLIMB_HEIGHT = 75 * 0.8


def flag(value):
    return str(value).strip().lower() in ("true", "1")


def _ref(value):
    try:
        return int(value or 0)
    except (ValueError, TypeError):
        return 0


def _wall(e, prefab):
    if not prefab.get("hasBody") or prefab.get("platform") or prefab.get("stairDirection", "none") != "none":
        return None
    a = {k.lower(): v for k, v in e["attrs"].items()}
    if flag(a.get("disablecollision")):
        return None
    x, y = center(e["rect"])
    scale = float(a.get("scale", prefab.get("scale", 1)))
    w = prefab.get("bodyWidth", 0) * scale or e["rect"][2]
    h = prefab.get("bodyHeight", 0) * scale or e["rect"][3]
    theta = radians(float(a.get("rotation", 0)))
    dx, dy = prefab.get("bodyOffset", (0, 0))
    fx = -1 if flag(a.get("flippedx")) else 1
    fy = -1 if flag(a.get("flippedy")) else 1
    x += fx * (dx * cos(theta) + dy * sin(theta)) * scale
    y += fy * (dy * cos(theta) - dx * sin(theta)) * scale
    angle = -(theta + radians(prefab.get("bodyRotation", 0))) * fx * fy
    c, s = cos(angle), sin(angle)
    return (
        e["id"],
        x,
        y,
        w / 2,
        h / 2,
        c,
        s,
        abs(c) * w / 2 + abs(s) * h / 2,
        abs(s) * w / 2 + abs(c) * h / 2,
    )


def blocked(a, b, walls):
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx, dy = (b[0] - a[0]) / 2, (b[1] - a[1]) / 2
    for _, cx, cy, w, h, c, s, bw, bh in walls:
        if abs(x - cx) >= bw + abs(dx) or abs(y - cy) >= bh + abs(dy):
            continue
        u, v = (x - cx) * c + (y - cy) * s, (y - cy) * c - (x - cx) * s
        du, dv = dx * c + dy * s, dy * c - dx * s
        if abs(u) < w + abs(du) and abs(v) < h + abs(dv) and abs(u * dv - v * du) <= w * abs(dv) + h * abs(du):
            return True
    return False


def _crossing(start, end, barriers):
    x0, y0 = start
    x1, y1 = end
    left, right = sorted((x0, x1))
    low, high = sorted((y0, y1))
    for n, x, y, w, h, c, s, bw, bh in barriers:
        if right < x - bw or left > x + bw or high < y - bh or low > y + bh:
            continue
        ax, ay = (x0 - x) * c + (y0 - y) * s, (y0 - y) * c - (x0 - x) * s
        bx, by = (x1 - x) * c + (y1 - y) * s, (y1 - y) * c - (x1 - x) * s
        if w < h:
            ax, ay, bx, by, w, h = ay, ax, by, bx, h, w
        if ay * by > 0 or abs(ay - by) < 0.0001:
            continue
        hit = ax + (bx - ax) * ay / (ay - by)
        if abs(hit) < w:
            return n
    return None


def _ladder(scene, n):
    e = scene.entities.get(n)
    if not e or e["kind"] != "Item" or e["disabled"] or e["hidden"] or e.get("wire") or e.get("parent"):
        return False
    el = scene.elements[n]
    definition = scene.catalog.definitions.get(e["key"])
    if _child(el, "ladder") is None and _child(definition, "ladder") is None:
        return False
    if any(flag(_get(el, k)) for k in ("noninteractable", "nonplayerteaminteractable", "orderedtobeignored")):
        return False
    if "ignoredbyai" in _csv(_get(el, "tags")):
        return False
    is_door = _child(el, "door") is not None or _child(definition, "door") is not None
    return not is_door or _number(_get(el, "conditionpercentage"), 100) > 0


def door_settings(scene, e):
    prefab = scene.catalog.prefabs.get(e["key"], {}).get("door")
    if prefab:
        return prefab
    door = _child(scene.elements[e["id"]], "door")
    if door is not None:
        return {"horizontal": flag(_get(door, "horizontal")), "autoOrientGap": flag(_get(door, "autoorientgap"))}


def opening_line(rect, horizontal):
    x, y, w, h = rect
    if horizontal:
        return 0, x + w / 2, y - h, y
    return 1, y - h / 2, x, x + w


def _openings(scene):
    for e in scene.entities.values():
        if e["kind"] == "Gap":
            horizontal = e["horizontal"]
        elif e["kind"] == "Item" and not e.get("parent") and not e.get("wire"):
            if "gapId" in e or not (door := door_settings(scene, e)):
                continue
            horizontal = not door["horizontal"]
        else:
            continue
        yield opening_line(e["rect"], horizontal)


def _across(start, end, openings):
    for axis, edge, low, high in openings:
        direction = end[axis] - start[axis]
        if not direction:
            continue
        t = (edge - start[axis]) / direction
        if 0 < t <= 1 and low < start[1 - axis] + (end[1 - axis] - start[1 - axis]) * t < high:
            return True
    return False


def _island_pair(group, main, nodes, positions, gaps, openings, walls):
    candidates = []
    for a in group:
        room = nodes[a].get("room")
        if room is None or a in gaps:
            continue
        x, y = positions[a]
        for b in main:
            if b in gaps or nodes[b].get("room") != room:
                continue
            dx, dy = x - positions[b][0], y - positions[b][1]
            if abs(dy) <= CLIMB_HEIGHT and (distance := hypot(dx, dy)) <= 300:
                candidates.append((distance, a, b))
    for _, a, b in sorted(candidates):
        start, end = positions[a], positions[b]
        if not _across(start, end, openings) and _crossing(start, end, walls) is None:
            return a, b
    return group[0], main[0]


def solid_walls(scene):
    for e in scene.entities.values():
        if e["kind"] == "Structure" and not e["disabled"]:
            wall = _wall(e, scene.catalog.prefabs.get(e["key"], {}))
            if wall:
                yield wall


def check_paths(scene, add, walls):
    nodes = {
        n: e
        for n, e in scene.entities.items()
        if e["kind"] == "WayPoint"
        and not e["disabled"]
        and _get(scene.elements[n], "spawn", "path").lower() == "path"
    }
    positions = {n: center(e["rect"]) for n, e in nodes.items()}
    adjacent = {n: set() for n in nodes}
    gaps = set()
    for n, e in nodes.items():
        for i in e["links"]:
            target = scene.entities.get(i)
            if i in nodes and i != n:
                adjacent[n].add(i)
                adjacent[i].add(n)
            elif target and not (target["kind"] == "WayPoint" and target["disabled"]):
                add("paths", "path-link", f"路径点 #{n} 的连接 #{i} 无效", [n, i])
        ladder = _ref(_get(scene.elements[n], "ladders"))
        if ladder and not _ladder(scene, ladder):
            add("paths", "ladder-missing", f"路径点 #{n} 的梯子 #{ladder} 缺失或已禁用", [n, ladder])
        gap = _ref(_get(scene.elements[n], "gap"))
        if gap:
            if scene.entities.get(gap, {}).get("kind") == "Gap":
                gaps.add(n)
            else:
                add("paths", "gap-missing", f"路径点 #{n} 的间隙 #{gap} 无效", [n, gap])

    groups = []
    seen = set()
    for n, links in adjacent.items():
        if not links:
            add("paths", "path-isolated", f"路径点 #{n} 未接入路网", [n])
            continue
        for other in sorted(links):
            if n < other:
                wall = _crossing(positions[n], positions[other], walls)
                if wall is not None:
                    add("paths", "path-wall", f"路径 #{n} → #{other} 穿过墙体 #{wall}", [n, other, wall])
        if n in seen:
            continue
        queue = [n]
        group = []
        while queue:
            node = queue.pop()
            if node in seen:
                continue
            group.append(node)
            seen.add(node)
            queue.extend(adjacent[node] - seen)
        groups.append(sorted(group))
    if len(groups) > 1:
        groups.sort(key=len, reverse=True)
        openings = list(_openings(scene))
        for group in groups[1:]:
            pair = _island_pair(group, groups[0], nodes, positions, gaps, openings, walls)
            add("paths", "path-island", f"独立路网 · {len(group)} 个节点", pair)

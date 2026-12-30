from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil, floor, radians, sin

from catalog import _csv
from crew_paths import (
    _crossing,
    blocked,
    door_settings,
    flag,
    opening_line,
    solid_walls,
)
from edits import _get
from hull_checks import HALF_GRID, interior_spaces
from scene import center, contains, gap_probes, overlap, union


def _segment(r, vertical):
    return (*opening_line(r, vertical), r[2 if vertical else 3] / 2)


def _cut(segment, pad=HALF_GRID):
    axis, pos, a, b, _ = segment
    a -= pad
    b += pad
    if axis == 0:
        return (pos, a), (pos, b)
    return (a, pos), (b, pos)


@dataclass(slots=True)
class _Geometry:
    walls: list
    edges: tuple[list, list]
    cuts: list
    openings: list
    doors: list
    platforms: list
    marks: list
    machines: list


def _geometry(scene):
    walls = list(solid_walls(scene))
    edges = ([], [])
    cuts, openings, platforms, marks, machines = [], [], [], [], []
    doors = []
    for _, x, y, _, _, c, s, bw, bh in walls:
        if min(abs(c), abs(s)) > 0.01:
            continue
        if bw >= bh:
            edges[1].append((y, x - bw, x + bw, bh, "wall"))
        if bh >= bw:
            edges[0].append((x, y - bh, y + bh, bw, "wall"))
    for room in scene.rooms:
        x, y, w, h = room["rect"]
        for pos in (x, x + w):
            edges[0].append((pos, y - h, y, 0, "room"))
        for pos in (y, y - h):
            edges[1].append((pos, x, x + w, 0, "room"))

    for n, e in scene.entities.items():
        if e["disabled"] or e.get("parent") or e.get("wire"):
            continue
        r = e["rect"]
        kind = e["kind"]
        prefab = scene.catalog.prefabs.get(e["key"], {})
        if kind == "Gap":
            openings.append(e)
            segment = _segment(r, e["horizontal"])
            if not e.get("doorIds"):
                cuts.append(_cut(segment))
        elif kind == "Item" and (door := door_settings(scene, e)):
            doors.append(e)
            if "gapId" in e:
                continue
            segment = _segment(r, not door["horizontal"])
        else:
            if kind == "Structure" and prefab.get("platform"):
                a = {k.lower(): v for k, v in e["attrs"].items()}
                if (
                    not flag(a.get("disablecollision"))
                    and abs(sin(radians(float(a.get("rotation", 0))))) < 0.01
                ):
                    x, y, w, _ = r
                    platforms.append([x, y - 8, w, 16])
            elif kind == "WayPoint":
                node = scene.elements[n]
                if not _get(node, "gap") and _get(node, "spawn", "path").lower() in (
                    "path",
                    "human",
                    "cargo",
                ):
                    marks.append((center(r), "node", n))
            elif kind == "Item":
                roles = {component["name"].lower() for component in e["components"]}
                tags = _csv(_get(scene.elements[n], "tags", ""))
                if "ballast" in tags or "ballast" in _csv(prefab.get("tags", "")):
                    roles.add("ballast")
                if roles.intersection(("reactor", "engine", "steering", "sonar", "ballast")):
                    machines.append((center(r), roles))
                if (
                    not e["hidden"]
                    and not prefab.get("turret")
                    and (
                        "monitorCondition" in e
                        or roles.intersection(("pump", "engine", "reactor", "steering", "oxygengenerator"))
                    )
                ):
                    marks.append((center(r), "device", n))
            continue
        axis, pos, a, b, half = segment
        edges[axis].append((pos, a, b, half, "gap"))
        for p in gap_probes({"rect": r, "horizontal": axis == 0}):
            marks.append((p, "gap", n))

    free = []
    for r in platforms:
        left, top, width, _ = r
        if any(
            -16 <= top - pos - half <= 48 and min(b, left + width) - max(a, left) >= width * 0.5
            for pos, a, b, half, kind in edges[1]
            if kind == "wall"
        ):
            continue
        if any(overlap(r, g["rect"]) for g in openings + doors):
            continue
        free.append(r)
    return _Geometry(walls, edges, cuts, openings, doors, free, marks, machines)


def _snap(edges, value, direction, lo, hi, step, size):
    scores = defaultdict(float)
    gaps = []
    for pos, a, b, half, kind in edges:
        reach = (pos - value) * direction
        span = min(hi, b) - max(lo, a)
        if reach < -min(48, size / 2 - step):
            continue
        if span < step:
            if kind == "wall" and span >= -step and abs(reach) <= step:
                scores[round(pos)] += 0.25
            if kind == "room" and span >= -64 and -step <= reach <= 48:
                scores[round(pos)] += 1.25
            continue
        if kind == "gap":
            if abs(reach) > half + 32:
                continue
            gaps.append((pos, half))
        elif kind == "room":
            if not -step <= reach <= 56:
                continue
        elif not -step <= reach <= half + 1.5 * step:
            continue
        score = span / (hi - lo)
        if kind == "gap":
            score += 1
        elif kind == "room":
            score += 3
        elif kind == "platform":
            score += 0.5
        scores[round(pos)] += score
    if not scores:
        return value
    if gaps:
        mid = round((min(p + h for p, h in gaps) + max(p - h for p, h in gaps)) / 2)
        scores.setdefault(mid, 0)

    def rank(pos):
        clearance = min((half - abs(pos - p) for p, half in gaps), default=0)
        return (
            sum(abs(pos - p) <= half for p, half in gaps),
            scores[pos] + min(16, clearance) / 16,
            -abs(value - pos),
        )

    return max(scores, key=rank)


def _bands(rect, runs, step, edges):
    x, y = rect[:2]
    pending = [runs]
    while pending:
        spans = pending.pop()
        left = x + min(a for _, a, _ in spans) * step
        right = x + max(b for _, _, b in spans) * step
        top = y - min(j for j, _, _ in spans) * step
        bottom = y - (max(j for j, _, _ in spans) + 1) * step
        best, divider = 0, None
        for axis, lo, hi, a, b in ((0, left, right, bottom, top), (1, bottom, top, left, right)):
            for pos, start, end, half, kind in edges[axis]:
                if kind not in ("room", "wall", "gap"):
                    continue
                depth = min(pos - lo, hi - pos)
                length = min(b, end) - max(a, start)
                if depth < max(56, half + 16, step) or length < 56:
                    continue
                if depth * length > best:
                    best, divider = depth * length, (axis, pos)
        if not divider:
            yield [left, top, right - left, top - bottom]
            continue
        axis, pos = divider
        if axis == 0:
            k = round((pos - x) / step)
            pending.append([(j, max(a, k), b) for j, a, b in spans if b > k])
            pending.append([(j, a, min(b, k)) for j, a, b in spans if a < k])
        else:
            k = round((y - pos) / step)
            pending.append([row for row in spans if row[0] >= k])
            pending.append([row for row in spans if row[0] < k])


def _fit(r, edges, occupied, step, anchors):
    x, y, w, h = r
    left = _snap(edges[0], x, -1, y - h, y, step, w)
    right = _snap(edges[0], x + w, 1, y - h, y, step, w)
    top = _snap(edges[1], y, 1, x, x + w, step, h)
    bottom = _snap(edges[1], y - h, -1, x, x + w, step, h)
    for other in occupied:
        if not overlap([left, top, right - left, top - bottom], other):
            continue
        ox, oy, ow, oh = other
        dx = min(right - ox, ox + ow - left)
        dy = min(oy - bottom, top - oy + oh)
        trim_x, trim_y = (
            (left, ox) if ox > left else (ox + ow, right),
            (oy, top) if oy < top else (bottom, oy - oh),
        )
        keep_x = keep_y = 0
        for (px, py), kind, _ in anchors:
            if kind != "gap" or not (left <= px <= right and bottom <= py <= top):
                continue
            keep_x += trim_x[0] <= px <= trim_x[1]
            keep_y += trim_y[0] <= py <= trim_y[1]
        can_x = trim_x[0] <= x + w / 2 <= trim_x[1]
        can_y = trim_y[0] <= y - h / 2 <= trim_y[1]
        if (can_x, keep_x, -dx) > (can_y, keep_y, -dy):
            if ox > left:
                right = ox
            else:
                left = ox + ow
        elif oy < top:
            bottom = oy
        else:
            top = oy - oh
    if min(right - left, top - bottom) >= 16 and left <= x + w / 2 <= right and bottom <= y - h / 2 <= top:
        return [left, top, right - left, top - bottom]


def _inside(r, runs, step, x, y):
    i, j = (x - r[0]) // step, (r[1] - y) // step
    return any(row == j and a <= i < b for row, a, b in runs)


def _chambers(scene, geometry, scope):
    walls, edges = geometry.walls, geometry.edges
    cuts, marks = geometry.cuts, geometry.marks
    occupied = [room["rect"] for room in scene.rooms]
    spaces = list(interior_spaces(scene, walls, marks, dividers=cuts))
    subdivisions = []
    for _, hits, _, _ in spaces:
        for n, count in Counter(hits.get("gap", ())).items():
            if count < 2:
                continue
            e = scene.entities[n]
            if e["kind"] == "Gap":
                subdivisions.append(_cut(_segment(e["rect"], e["horizontal"]), 64))
    for platform in geometry.platforms:
        x, y = center(platform)
        if any(
            contains(r, (x, y)) and _inside(r, runs, step, x, y + 56) and _inside(r, runs, step, x, y - 56)
            for r, _, runs, step in spaces
        ):
            segment = _segment(platform, False)
            subdivisions.append(_cut(segment))
            edges[1].append((*segment[1:], "platform"))
            marks.extend([((x, y + offset), "platform", 0) for offset in (-24, 24)])
    if subdivisions:
        spaces = interior_spaces(scene, walls, marks, dividers=cuts + subdivisions)
    inhabited = any(m[1] == "gap" for m in marks)
    by_size = sorted(spaces, key=lambda space: -(space[0][2] * space[0][3]))
    built = [r for r, hits, _, _ in by_size if hits] + occupied
    for group, (rect, hits, runs, step) in enumerate(by_size):
        w, h = rect[2:]
        if not hits and min(w, h) < 64:
            continue
        needs_anchor = not hits and inhabited and (scope is None or not contains(scope, center(rect)))
        if scene.kind in ("Outpost", "OutpostModule") and step > HALF_GRID:
            coverage = sum(b - a for _, a, b in runs) * step**2 / (w * h)
            if coverage < 0.5 and sum(contains(rect, center(r)) for r in built) > 4:
                continue
        for band in sorted(_bands(rect, runs, step, edges), key=lambda r: -r[2] * r[3]):
            room = _fit(band, edges, occupied, step, marks)
            if room and (not needs_anchor or any(contains(room, p) for p, kind, _ in marks if kind == "gap")):
                occupied.append(room)
                yield room, group
    covered = occupied[len(scene.rooms) :]
    if not covered:
        return
    remainder = [
        mark
        for mark in marks
        if mark[1] in ("gap", "device") and not any(contains(r, mark[0]) for r in occupied)
    ]
    if not remainder:
        return
    spaces = interior_spaces(scene, walls, remainder, dividers=cuts + subdivisions, covered=covered)
    for group, (r, hits, _, step) in enumerate(spaces, len(by_size)):
        if hits:
            room = _fit(r, edges, occupied, step, marks)
            if room and any(contains(room, p) for p, _, _ in remainder):
                occupied.append(room)
                yield room, group


def _separate(chambers, openings):
    probes = [(gap_probes(e), e["horizontal"]) for e in openings]
    for r, group in chambers:
        sections = [r]
        for (a, b), horizontal in probes:
            if not contains(r, a) or not contains(r, b):
                continue
            for i, section in enumerate(sections):
                if not contains(section, a) or not contains(section, b):
                    continue
                x, y, w, h = section
                if horizontal:
                    width = round((a[0] + b[0]) / 2) - x
                    sections[i : i + 1] = [[x, y, width, h], [x + width, y, w - width, h]]
                else:
                    height = y - round((a[1] + b[1]) / 2)
                    sections[i : i + 1] = [[x, y, w, height], [x, y - height, w, h - height]]
                break
        for section in sections:
            yield section, group


def _trim_neighbor(room, expanded, other):
    x, y, w, h = expanded
    a, b, c, d = other
    if x < room[0]:
        return [a, b, x - a, d]
    if y > room[1]:
        return [a, b, c, b - y]
    if w > room[2]:
        return [x + w, b, a + c - x - w, d]
    return [a, y - h, c, y - h - b + d]


def _include_nearby(scene, geometry, candidates):
    if not candidates:
        return []
    rooms = [r for r, _ in candidates]
    boundaries = [r.copy() for r in rooms]
    fixed = [e["rect"] for e in scene.rooms]
    probes = [gap_probes(g) for g in geometry.openings]
    anchors = [p for p, _, _ in geometry.marks]
    anchors.extend(
        center(e["rect"]) for e in scene.entities.values() if e.get("pins") and not e.get("parent")
    )
    conflicts = []
    for e in scene.entities.values():
        if e.get("room") or e["disabled"] or e["hidden"] or e.get("parent") or e.get("wire"):
            continue
        if e["kind"] == "Item":
            if e.get("gapId") or not e.get("pins") or scene.catalog.prefabs.get(e["key"], {}).get("turret"):
                continue
        elif e["kind"] != "WayPoint" or _get(scene.elements[e["id"]], "spawn", "path").lower() not in (
            "human",
            "cargo",
            "path",
        ):
            continue
        point = px, py = center(e["rect"])
        if any(contains(r, point) for r in rooms):
            continue
        nearest = []
        for i, (x, y, w, h) in enumerate(boundaries):
            dx, dy = max(x - px, px - x - w, 0), max(y - h - py, py - y, 0)
            if dx * dy == 0 and dx + dy <= 2 * HALF_GRID:
                nearest.append((dx + dy, i))
        conflict = None
        for distance, i in sorted(nearest):
            room = rooms[i]
            x, y, w, h = room
            foot = min(max(px, x), x + w), min(max(py, y - h), y)
            if foot[0] != px and foot[1] != py:
                continue
            if _crossing(foot, point, geometry.walls) and not blocked(point, point, geometry.walls):
                continue
            expanded = union([room, [floor(px), ceil(py), ceil(px) - floor(px), ceil(py) - floor(py)]])
            if any(overlap(expanded, other) for other in fixed):
                if not conflict and any(pin["wires"] for pin in e.get("pins", ())):
                    conflict = room, e, distance
                continue
            if any(contains(expanded, a) and contains(expanded, b) for a, b in probes):
                continue
            trims = [
                (other, _trim_neighbor(room, expanded, other))
                for other in rooms
                if other is not room and overlap(expanded, other)
            ]
            if any(
                min(trim[2:]) < 32 or any(contains(other, p) and not contains(trim, p) for p in anchors)
                for other, trim in trims
            ):
                continue
            for other, trim in trims:
                other[:] = trim
            room[:] = expanded
            break
        else:
            if conflict:
                conflicts.append(conflict)
    return conflicts


def _name(r, machines, bounds, airlock):
    roles = set()
    for point, kinds in machines:
        if contains(r, point):
            roles.update(kinds)
    if "reactor" in roles:
        return "RoomName.ReactorRoom"
    if "engine" in roles:
        return "RoomName.EngineRoom"
    if "steering" in roles and "sonar" in roles:
        return "RoomName.CommandRoom"
    if "ballast" in roles:
        return "RoomName.Ballast"
    if airlock:
        return "RoomName.Airlock"
    x, y = center(r)
    left, top, w, h = bounds
    row = ("Top", "Center", "Bottom")[int((top - y) * 3 / h)]
    col = ("Left", "Center", "Right")[int((x - left) * 3 / w)]
    return "RoomName.Sub" + (row if row == col else row + col)


def _sides(rooms, r, horizontal):
    pts = gap_probes({"rect": r, "horizontal": horizontal})
    return tuple(next((k for k, box in rooms.items() if contains(box, p)), None) for p in pts)


def _door_axis(rooms, rect, door):
    if not door.get("autoOrientGap"):
        return not door["horizontal"]

    def priority(axis):
        a, b = _sides(rooms, rect, axis)
        return a != b, a is not None and b is not None

    return max((True, False), key=priority)


def _joined(rooms, groups):
    for n, group in groups.items():
        x, y, w, h = rooms[n]
        for m in groups:
            if m <= n or groups[m] != group:
                continue
            a, b, c, d = rooms[m]
            lo, hi = max(x, a), min(x + w, a + c)
            if hi - lo >= 32 and (y == b - d or y - h == b):
                yield n, m, [lo, min(y, b) + 8, hi - lo, 16], False
            lo, hi = max(y - h, b - d), min(y, b)
            if hi - lo >= 32 and (x == a + c or x + w == a):
                yield n, m, [max(x, a) - 8, hi, 16, hi - lo], True


def _clear_sections(rect, horizontal, walls):
    x, y, w, h = rect
    length = h if horizontal else w
    nearby = [
        (n, cx, cy, a, b, c, s, bw, bh)
        for n, cx, cy, a, b, c, s, bw, bh in walls
        if cx + bw > x and cx - bw < x + w and cy + bh > y - h and cy - bh < y
    ]
    if not nearby:
        yield rect
        return
    start = 0
    step = max(HALF_GRID, ceil(length / 1536))
    for i in range(0, length, step):
        end = min(i + step, length)
        mid = (i + end) / 2
        if horizontal:
            a, b = (x, y - mid), (x + w, y - mid)
        else:
            a, b = (x + mid, y), (x + mid, y - h)
        if blocked(a, b, nearby):
            if i - start >= 32:
                yield [x, y - start, w, i - start] if horizontal else [x + start, y, i - start, h]
            start = end
    if length - start >= 32:
        yield [x, y - start, w, length - start] if horizontal else [x + start, y, length - start, h]


def _add_gaps(batch, scene, rect, geometry, rooms, groups):
    walls, openings = geometry.walls, geometry.openings
    existing = [e["rect"] for e in openings]
    available = {e["id"]: e for e in openings if not e.get("doorIds")}
    links = []

    def intersects(r):
        return any(overlap(r, other) for other in existing)

    def scoped(r):
        return rect is None or contains(rect, center(r))

    def add(r, horizontal, layer=""):
        existing.append(r)
        return batch.add(dict(kind="Gap", rect=r, attrs={"horizontal": horizontal, "Layer": layer}))

    for e in geometry.doors:
        r = e["rect"]
        if "gapId" in e or not scoped(r):
            continue
        horizontal = _door_axis(rooms, r, door_settings(scene, e))
        a, b = _sides(rooms, r, horizontal)
        if a == b:
            continue
        gap = next(
            (
                g["id"]
                for g in available.values()
                if horizontal == g["horizontal"]
                and contains(g["rect"], center(r))
                and contains(r, center(g["rect"]))
            ),
            None,
        )
        if gap is None:
            if any(contains(other, center(r)) or contains(r, center(other)) for other in existing):
                continue
            gap = add(r, horizontal, e["layer"])
        else:
            del available[gap]
        batch.link({"from": e["id"], "to": gap})
        links.append([e["id"], gap])

    for opening in available.values():
        if not opening["horizontal"] or not scoped(opening["rect"]):
            continue
        a, b = _sides(rooms, opening["rect"], True)
        if a is None or b is None or a == b or not (a in groups or b in groups):
            continue
        if not blocked(*gap_probes(opening), walls):
            batch.link({"from": a, "to": b})

    for platform in geometry.platforms:
        if not scoped(platform) or intersects(platform):
            continue
        for r in _clear_sections(platform, False, walls):
            a, b = _sides(rooms, r, False)
            if a is not None and b is not None and a != b:
                add(r, False)

    for a, b, seam, horizontal in _joined(rooms, groups):
        for r in _clear_sections(seam, horizontal, walls):
            if not intersects(r) and set(_sides(rooms, r, horizontal)) == {a, b}:
                add(r, horizontal)
                batch.link({"from": a, "to": b})
    return links


def generate_hulls(batch, scene, *, rect=None, gaps=True, exclude=()):
    geometry = _geometry(scene)
    excluded, pending, warnings = [], [], []
    chambers = _chambers(scene, geometry, rect)
    candidates = list(_separate(chambers, geometry.openings))
    conflicts = _include_nearby(scene, geometry, candidates)
    for room, group in candidates:
        if rect is not None and not contains(rect, center(room)):
            continue
        if tuple(room) in exclude:
            excluded.append(room)
        else:
            pending.append((room, group))

    rooms = {r["id"]: r["rect"] for r in scene.rooms}
    groups = {}
    if pending:
        regions = list(rooms.values()) + [r for r, _ in candidates]
        bounds = union(regions)
        airlocks = set()
        layout = {tuple(r): r for r in regions}
        flags = _csv(_get(scene.root, "flags"))
        name_airlocks = scene.kind not in ("Outpost", "OutpostModule") or not flags or "airlock" in flags
        for door in geometry.doors if name_airlocks else ():
            opening = scene.entities.get(door.get("gapId"))
            if opening:
                sides = _sides(layout, opening["rect"], opening["horizontal"])
            else:
                axis = _door_axis(layout, door["rect"], door_settings(scene, door))
                sides = _sides(layout, door["rect"], axis)
            if None in sides:
                airlocks.update(sides)
        for r, group in pending:
            name = _name(r, geometry.machines, bounds, tuple(r) in airlocks)
            n = batch.add(dict(kind="Hull", rect=r, attrs={"RoomName": name}))
            rooms[n] = r
            groups[n] = group
        for room, e, distance in conflicts:
            if any(r is room for r, _ in pending) and not contains(room, center(e["rect"])):
                warnings.append(
                    f"{e['name']} #{e['id']} 位于舱室外 {distance:g} px，扩大范围会与相邻舱室重叠。"
                )
    links = []
    if gaps and rooms:
        links = _add_gaps(batch, scene, rect, geometry, rooms, groups)
    if not rooms and not candidates:
        warnings.append("未找到封闭舱室，请检查船壳和舱门。")
    return {"warnings": warnings, "excludedHulls": excluded, "doorLinks": links}

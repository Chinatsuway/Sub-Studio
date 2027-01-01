from dataclasses import dataclass
from itertools import pairwise
from math import ceil, dist

from crew_paths import (
    CLIMB_HEIGHT,
    _across,
    _ladder,
    _ref,
    blocked,
    door_settings,
    flag,
    opening_line,
    solid_walls,
)
from edits import _WAY_LINK, _child, _get
from scene import center, contains, overlap, rotated_bounds

HEIGHT = 110
LADDER_STEP = 75
DOOR_REACH = 70


def _gap_height(rect):
    return rect[1] - rect[3] + min(HEIGHT, rect[3] - 10)


def _samples(left, right, step, margin=0):
    width = right - left - 2 * margin
    if width < step / 2:
        return [round((left + right) / 2)]
    count = max(1, round(width / step))
    return [round(left + margin + width * i / count) for i in range(count + 1)]


def _ordinary(e):
    return not any(
        value
        and key.lower() not in {"id", "x", "y", "spawn", "isdisabled", "gap", "ladders"}
        and not _WAY_LINK.fullmatch(key)
        for key, value in e["attrs"].items()
    )


def _outline(rectangles, stern):
    corners = sorted(
        {
            (px, py)
            for x, y, w, h in rectangles
            for px in (x - stern, x + w + 100)
            for py in (y - h - 100, y + 100)
        }
    )
    outline = []
    for points in (corners, reversed(corners)):
        side = []
        for x, y in points:
            while len(side) > 1:
                (a, b), (c, d) = side[-2:]
                if (c - a) * (y - b) > (d - b) * (x - a):
                    break
                side.pop()
            side.append((x, y))
        outline.extend(side[:-1])
    return outline


@dataclass(eq=False, slots=True)
class _Point:
    pos: tuple
    gap: int = 0
    ladder: int = 0
    id: int = 0


class _Network:
    def __init__(self, scene, rect, spacing, exterior, rebuild, retain=()):
        self.scene = scene
        self.rebuild = rebuild
        self.rect = rect
        self.spacing = spacing
        self.ruin = scene.kind == "Ruin" or (
            scene.kind == "OutpostModule"
            and any(f.strip().lower().startswith("ruin") for f in _get(scene.root, "flags").split(","))
        )
        self.exterior = exterior and not self.ruin and scene.kind != "OutpostModule"
        self.rooms = {r["id"]: r["rect"] for r in scene.rooms if not r["disabled"] and min(r["rect"][2:]) > 0}
        self.walls = list(solid_walls(scene))
        self.gaps = {}
        self.ladders = {}
        self.stairs = []
        self.stair_mids = set()
        self.platforms = []
        self.points = []
        self.edges = []
        self.bindings = []
        self.deleted = set()
        self.warnings = []
        self.doors = {}
        self.exits = []
        self.ring = set()
        self.equipment = []
        self.rows = []
        self.parents = {}
        existing = {}
        for n, e in scene.entities.items():
            if e["disabled"] or e.get("parent") or e.get("wire"):
                continue
            el = scene.elements[n]
            x, y, w, h = e["rect"]
            if e["kind"] == "Gap":
                if e.get("doorIds"):
                    self.doors[n] = opening_line(e["rect"], e["horizontal"])
                size = h if e["horizontal"] else w
                minimum = 100 if e["horizontal"] and not self.ruin else 50
                if size >= minimum and any(i in self.rooms for i in e["sides"]):
                    self.gaps[n] = e
            elif e["kind"] == "Item":
                if _ladder(scene, n):
                    self.ladders[n] = e["rect"]
                if not e.get("gapId") and (door := door_settings(scene, e)):
                    self.doors[n] = opening_line(e["rect"], not door["horizontal"])
                if self.exterior and e.get("room") is None:
                    prefab = scene.catalog.prefabs.get(e["key"], {})
                    if _child(scene.catalog.definitions.get(e["key"]), "staticbody") is not None:
                        self.equipment.append(e["rect"])
                    if turret := e.get("turret"):
                        parts = prefab["turret"]
                        sprites = (parts["barrel"], parts["rail"], *parts["spinning"])
                        radius = max((max(s["src"][2:]) for s in sprites if s), default=0) * turret["scale"]
                        cx, cy = turret["pivot"]
                        self.equipment.append((cx - radius, cy + radius, 2 * radius, 2 * radius))
            elif e["kind"] == "Structure" and not flag(_get(el, "disablecollision")):
                prefab = scene.catalog.prefabs.get(e["key"], {})
                if prefab.get("platform") and w >= 50:
                    self.platforms.append((x, x + w, y))
                direction = prefab.get("stairDirection", "none")
                if direction != "none":
                    flipped = flag(_get(el, "flippedx")) != flag(_get(el, "flippedy"))
                    self.stairs.append((e["rect"], (direction == "left") != flipped))
            elif e["kind"] == "WayPoint" and _get(el, "spawn", "Path").lower() == "path":
                p = _Point(tuple(center(e["rect"])), _ref(_get(el, "gap")), _ref(_get(el, "ladders")), n)
                existing[n] = p
                if (
                    rebuild
                    and n not in retain
                    and self.inside(p.pos)
                    and _ordinary(e)
                    and (self.exterior or e.get("room") in self.rooms or p.gap in self.gaps)
                ):
                    self.deleted.add(n)
        if self.deleted:
            keep = set()
            for n, e in scene.entities.items():
                for other in e["links"]:
                    if (n in self.deleted) != (other in self.deleted):
                        keep.update((n, other))
            self.deleted.difference_update(keep)
        self.old = {n: p for n, p in existing.items() if n not in self.deleted}
        self.points.extend(self.old.values())
        for n, p in self.old.items():
            for other in scene.entities[n]["links"]:
                if other in self.old:
                    self.parents[self.group(p)] = self.group(self.old[other])

    def group(self, p):
        while p in self.parents and p != self.parents[p]:
            self.parents[p] = self.parents.get(self.parents[p], self.parents[p])
            p = self.parents[p]
        return p

    def inside(self, pos):
        return self.rect is None or contains(self.rect, pos)

    def clear(self, a, b):
        if blocked(a.pos, b.pos, self.walls):
            return False
        doors = (opening for n, opening in self.doors.items() if n != a.gap and n != b.gap)
        return not _across(a.pos, b.pos, doors)

    def point(self, x, y, gap=0, ladder=0, tolerance=16):
        pos = round(x), round(y)
        nearby = None
        anchor = None
        for p in self.points:
            if (not gap or p.gap == gap) and (not ladder or p.ladder == ladder):
                limit = min(12, tolerance) if not gap and not ladder and (p.gap or p.ladder) else tolerance
                if (distance := dist(pos, p.pos)) <= limit:
                    nearby, tolerance = p, distance
            elif gap and p.gap == gap and ladder and p.ladder and dist(pos, p.pos) <= 25:
                return p
            elif (
                (gap and not p.gap or ladder and not p.ladder)
                and dist(pos, p.pos) <= 12
                and self.inside(p.pos)
                and (not gap or p.gap in (0, gap) and contains(self.gaps[gap]["rect"], p.pos))
                and (not ladder or p.ladder in (0, ladder))
                and (not p.id or _ordinary(self.scene.entities[p.id]))
            ):
                anchor = p
        if nearby:
            return nearby
        if anchor:
            if anchor.id:
                if gap and not anchor.gap:
                    self.bindings.append((anchor.id, gap))
                if ladder and not anchor.ladder:
                    self.bindings.append((anchor.id, ladder))
            anchor.gap = gap or anchor.gap
            anchor.ladder = ladder or anchor.ladder
            return anchor
        if not self.inside(pos) or blocked(pos, pos, self.walls):
            return None
        candidate = _Point(pos, gap, ladder)
        self.points.append(candidate)
        return candidate

    def skip_link(self, a, b):
        return a.id and b.id and (
            self.group(a) is self.group(b) or not (self.inside(a.pos) or self.inside(b.pos))
        )

    def connect(self, a, b):
        if a is None or b is None or a is b or a.pos == b.pos or self.skip_link(a, b):
            return
        if not self.clear(a, b):
            return
        self.parents[self.group(a)] = self.group(b)
        self.edges.append((a, b))

    def floors(self):
        ground = [wall for wall in self.walls if wall[7] >= wall[8]]
        decks = [
            (x - bw, x + bw, y + bh)
            for _, x, y, _, _, c, s, bw, bh in ground
            if bw > bh and min(abs(c), abs(s)) < 0.01
        ] + self.platforms
        for n, (x, top, w, h) in self.rooms.items():
            if h < 100 or w < 32:
                continue
            if (
                self.gaps
                and self.rect is None
                and len(self.rooms) > 1
                and not any(n in e["sides"] for e in self.gaps.values())
                and not any(overlap(self.rooms[n], rect) for rect in self.ladders.values())
                and not any(overlap(self.rooms[n], rect) for rect, _ in self.stairs)
            ):
                continue
            bottom = top - h
            spans = [(a, b, y) for a, b, y in decks if min(x + w, b) - max(x, a) >= min(32, w / 2)]
            levels = []
            height = min(HEIGHT, h // 2)
            if (
                not ground
                or any(bottom - 50 <= y <= bottom + height for _, _, y in spans)
                or any(
                    blocked((u, bottom - 50), (u, bottom + height), ground)
                    for u in (x + w * f for f in (0.5, 0.3, 0.7, 0.1, 0.9))
                )
            ):
                levels.append((x, x + w, bottom + height))
            for a, b, y in spans:
                if bottom + HEIGHT < y <= top - 130 and min(b, x + w) - max(a, x) >= 80:
                    levels.append((max(a, x), min(b, x + w), y + min(HEIGHT, (top - y) // 2)))
            merged = []
            for a, b, y in sorted(levels):
                for i, (l, r, z) in enumerate(merged):
                    if a <= r + 32 and abs(z - y) <= 24:
                        merged[i] = l, max(r, b), z
                        break
                else:
                    merged.append((a, b, y))
            for a, b, y in merged:
                if h < 128 and not any(
                    not blocked((u, bottom + 8), (u, bottom + 100), self.walls)
                    for u in _samples(a, b, 50, 24)
                ):
                    continue
                landings = []
                for gap in self.gaps.values():
                    if not gap["horizontal"] or not gap.get("doorIds") or n not in gap["sides"]:
                        continue
                    gx, gy, gw, gh = gap["rect"]
                    level = _gap_height(gap["rect"])
                    if (
                        a - 40 <= gx + gw // 2 <= b + 40
                        and bottom + 40 <= level <= top - 50
                        and abs(level - y) <= DOOR_REACH
                        and any(abs(z - (gy - gh)) <= CLIMB_HEIGHT for _, _, z in spans)
                    ):
                        landings.append(level)
                self.rows.append((n, a, b, min(landings, key=lambda z: abs(z - y), default=y)))

    def open_below(self, room, x):
        return (
            not self.rebuild
            and room in self.rooms
            and any(
                not e["horizontal"]
                and not e.get("doorIds")
                and e["sides"][0] == room
                and e["sides"][1] in self.scene.entities[room]["links"]
                and e["rect"][0] <= x <= e["rect"][0] + e["rect"][2]
                for e in self.gaps.values()
            )
        )

    def covered(self):
        if self.deleted or len(self.old) < 2 or len({self.group(p) for p in self.points}) != 1:
            return False
        if self.exterior and not any(
            not self.scene.entities[n].get("room") and not p.gap for n, p in self.old.items()
        ):
            return False
        if self.ladders.keys() - {p.ladder for p in self.points}:
            return False
        if (self.doors.keys() & self.gaps.keys()) - {p.gap for p in self.points}:
            return False
        for n, left, right, y in self.rows:
            if right - left < 100 or self.rooms[n][3] < 144:
                continue
            for x in _samples(left, right, self.spacing, 50):
                if (
                    self.inside((x, y))
                    and not self.open_below(n, x)
                    and not any(
                        abs(p.pos[0] - x) <= max(160, self.spacing)
                        and abs(p.pos[1] - y) <= 80
                        and (
                            self.scene.entities[p.id].get("room") == n
                            or p.gap in self.gaps
                            and n in self.gaps[p.gap]["sides"]
                        )
                        for p in self.points
                    )
                ):
                    return False
        return True

    def add_stairs(self):
        for rect, left in self.stairs:
            if not any(overlap(rect, room) for room in self.rooms.values()):
                continue
            x, y, w, h = rect
            top, bottom = y + 32, y - h + 100
            a = self.point(x + 5, top if left else bottom, tolerance=40)
            b = self.point(x + w - 5, bottom if left else top, tolerance=40)
            mid = self.point(x + w / 2, (top + bottom) / 2, tolerance=40)
            if mid and mid not in (a, b):
                self.stair_mids.add(mid)
            self.connect(a, mid)
            self.connect(mid, b)

    def add_ladders(self):
        ends = []
        for n, (left, top, width, height) in self.ladders.items():
            x = left + width // 2
            bottom = top - height
            stops = {}
            for g, e in self.gaps.items():
                gx, gy, w, h = e["rect"]
                y = gy - h // 2
                if not e["horizontal"] and gx < x < gx + w and bottom - 12 <= y <= top + 12:
                    stops[y] = g
            for room, a, b, y in self.rows:
                if (
                    a - 100 <= x <= b + 100
                    and contains(self.rooms[room], (x, y))
                    and bottom - 40 <= y <= top + 40
                    and all(abs(t - y) > 36 for t in stops)
                ):
                    stops[y] = 0
            current = [p for p in self.old.values() if p.ladder == n]
            if (
                len(current) > 1
                and len({self.group(p) for p in current}) == 1
                and all(
                    any(p.gap == g for p in current)
                    if g in self.doors
                    else any(not p.gap and abs(p.pos[1] - y) <= CLIMB_HEIGHT for p in current)
                    for y, g in stops.items()
                )
            ):
                ends.extend((min(current, key=lambda p: p.pos[1]), max(current, key=lambda p: p.pos[1])))
                continue
            for y, margin in ((bottom + 10, 130), (top - 1, 45)):
                if all(abs(t - y) > (35 if g else margin) for t, g in stops.items()) and any(
                    contains(r, (x, y)) for r in self.rooms.values()
                ):
                    stops[y] = 0
            chain = set(current)
            last = None
            for y, g in sorted(stops.items()):
                if last is not None:
                    count = ceil((y - last) / LADDER_STEP)
                    for i in range(1, count):
                        if p := self.point(x, last + (y - last) * i / count, ladder=n, tolerance=32):
                            chain.add(p)
                if p := self.point(x, y, g, n, 36):
                    chain.add(p)
                last = y
            ordered = sorted(chain, key=lambda p: (p.pos[1], p.pos[0], p.id))
            for a, b in pairwise(ordered):
                if b.pos[1] - a.pos[1] <= LADDER_STEP * 2:
                    self.connect(a, b)
            if chain:
                ends.extend((ordered[0], ordered[-1]))
        for i, a in enumerate(ends):
            for b in ends[:i]:
                if a.ladder != b.ladder and abs(a.pos[0] - b.pos[0]) <= 25 and abs(a.pos[1] - b.pos[1]) <= 50:
                    self.connect(a, b)

    def add_gaps(self):
        for g, e in self.gaps.items():
            x, y, w, h = e["rect"]
            p = next((p for p in self.points if p.gap == g), None)
            if e["horizontal"] and not e.get("doorIds") and not self.ruin:
                if self.old and self.open_below(e["sides"][0], x + w // 2 - 1):
                    continue
                opening = opening_line(e["rect"], True)
                if any(
                    q in self.old and _across(a.pos, self.old[q].pos, (opening,))
                    for i, a in self.old.items()
                    for q in self.scene.entities[i]["links"]
                ):
                    continue
                for room, _, _, level in self.rows:
                    if room in e["sides"] and y - h + 40 <= level <= y - 20:
                        p = self.point(x + w // 2, level, g, tolerance=CLIMB_HEIGHT) or p
            if p is None and e["horizontal"]:
                p = self.point(x + w // 2, y - h + h // 2 if self.ruin else _gap_height(e["rect"]), g)
            if p is None and (self.ruin or None in e["sides"]):
                p = self.point(x + w // 2, y - h // 2, g)
            if p and None in e["sides"]:
                self.exits.append((p, e))

    def add_rows(self):
        fixed = tuple(self.points)
        for n, left, right, y in self.rows:
            row = []
            landings = {}
            for p in fixed:
                x, py = p.pos
                if abs(y - py) > CLIMB_HEIGHT or p in self.stair_mids:
                    continue
                if p.gap:
                    e = self.gaps.get(p.gap)
                    if not (e and e["horizontal"] and n in e["sides"] and left - 40 <= x <= right + 40):
                        continue
                elif not left <= x <= right and not (
                    p.ladder and left - 100 <= x <= right + 100 and contains(self.rooms[n], (x, y))
                ):
                    continue
                if p.ladder:
                    other = landings.get(p.ladder)
                    if other is None or abs(py - y) < abs(other.pos[1] - y):
                        landings[p.ladder] = p
                else:
                    row.append(p)
            row.extend(landings.values())
            tolerance = max(32, min(self.spacing * 0.7, (right - left) * 0.4))
            for x in _samples(left, right, self.spacing, 50):
                if any(abs(p.pos[0] - x) < (tolerance if p.id else 32) for p in row):
                    continue
                if self.old and self.open_below(n, x):
                    continue
                if (p := self.point(x, y)) and p not in self.stair_mids:
                    row.append(p)
            for a, b in pairwise(sorted(row, key=lambda p: p.pos)):
                self.walk(a, b)

    def walk(self, a, b):
        if self.skip_link(a, b):
            return
        if b.ladder and not a.ladder:
            a, b = b, a
        ax, ay = a.pos
        bx, by = b.pos
        capacity = abs(bx - ax) // 16 - 1
        levels = []
        if capacity > 0 and abs(ay - by) > CLIMB_HEIGHT:
            levels.append(round((ay + by) / 2))
        if ay != by:
            if len(levels) < capacity and (a.ladder or a.gap in self.doors):
                levels.insert(0, ay)
            if len(levels) < capacity and (b.ladder or b.gap in self.doors):
                levels.append(by)
        elif capacity > 0 and a.ladder and (b.ladder or b.gap):
            levels.append(ay)
        if not levels:
            self.join_span(a, b)
            return
        steps = [
            _Point((round(ax + (bx - ax) * i / (len(levels) + 1)), level))
            for i, level in enumerate(levels, 1)
        ]
        if any(not self.inside(p.pos) for p in steps) or any(
            not self.clear(u, v) for u, v in pairwise([a, *steps, b])
        ):
            self.join_span(a, b)
            return
        points = [self.point(*step.pos, tolerance=0) for step in steps]
        for start, end in pairwise([a, *points, b]):
            self.join_span(start, end)

    def join_span(self, a, b):
        length = dist(a.pos, b.pos)
        limit = max(150, self.spacing * 1.5)
        if length <= limit:
            self.connect(a, b)
            return
        if self.skip_link(a, b) or not self.clear(a, b):
            return
        previous = a
        count = max(2, round(length / self.spacing))
        for i in range(1, count):
            p = self.point(*(x + (y - x) * i / count for x, y in zip(a.pos, b.pos)))
            if p:
                if dist(previous.pos, p.pos) <= limit:
                    self.connect(previous, p)
                previous = p
        if dist(previous.pos, b.pos) <= limit:
            self.connect(previous, b)

    def add_ruin(self):
        for x, y, w, h in self.rooms.values():
            xs = [x + w // 2] if w < 300 and w <= h else _samples(x, x + w, self.spacing, 75)
            ys = [y - h // 2] if h < 300 and h < w else _samples(y - h, y, self.spacing, 75)
            previous = []
            for px in xs:
                column = [self.point(px, py) for py in ys]
                for a, b in pairwise(column):
                    self.connect(a, b)
                for a, b in zip(previous, column):
                    self.connect(a, b)
                previous = column

    def join_gaps(self):
        for p in self.points:
            e = self.gaps.get(p.gap)
            if not e or p.ladder:
                continue
            axis = 0 if e["horizontal"] else 1
            for i, room in enumerate(e["sides"]):
                if room not in self.rooms:
                    continue
                direction = -1 if axis == i else 1
                options = []
                rooms = [self.rooms[room]]
                if e["horizontal"] and not e.get("doorIds") and not self.ruin:
                    rooms.extend(self.rooms[k] for k in self.scene.entities[room]["links"] if k in self.rooms)
                for q in self.points:
                    if q is p or q in self.stair_mids or not any(contains(r, q.pos) for r in rooms):
                        continue
                    d = (q.pos[axis] - p.pos[axis]) * direction
                    side = abs(q.pos[1 - axis] - p.pos[1 - axis])
                    if 0 < d <= (500 if self.ruin else max(self.spacing * 1.7, 170)) and side <= (
                        500 if self.ruin else DOOR_REACH
                    ):
                        options.append((d * d + side * side if self.ruin else d + side / 5, q))
                for _, q in sorted(options, key=lambda opt: opt[0]):
                    if self.clear(p, q):
                        if e["horizontal"] and not self.ruin:
                            self.walk(p, q)
                        else:
                            self.connect(p, q)
                        break

    def exterior_ring(self):
        existing = [
            p
            for n, p in self.old.items()
            if self.scene.entities[n].get("room") is None and not p.gap and not p.ladder
        ]
        if not self.exterior or len(existing) >= 4:
            return existing
        if not self.exits:
            self.warnings.append("没有可通往艇外的开口，艇外路径将独立成环。")
        rects = [*self.rooms.values(), *self.equipment]
        for n, x, y, _, _, _, _, bw, bh in self.walls:
            rects.append((x - bw, y + bh, bw * 2, bh * 2))
            wall = self.scene.entities[n]
            if not wall["hidden"]:
                rotation = float(_get(self.scene.elements[n], "rotation", 0))
                rects.append(rotated_bounds(wall["rect"], rotation))
        corners = _outline(rects, 100 if self.scene.kind == "Shuttle" else 200)
        ring = []
        for a, b in pairwise(corners + corners[:1]):
            count = max(1, round(dist(a, b) / self.spacing))
            for i in range(count):
                p = self.point(*(x + (y - x) * i / count for x, y in zip(a, b)), tolerance=32)
                if p and (not ring or p is not ring[-1]):
                    ring.append(p)
        for a, b in pairwise(ring + ring[:1]):
            self.connect(a, b)
        self.ring.update(ring)
        return ring

    def turn_outside(self, start, ring, axis, direction, hulls):
        for offset in range(48, 500, 32):
            pos = list(start.pos)
            pos[axis] += direction * offset
            corner = _Point(tuple(pos))
            if blocked(start.pos, corner.pos, hulls) or not self.clear(start, corner):
                return False
            for end in ring:
                if (end.pos[axis] - start.pos[axis]) * direction < offset:
                    continue
                if blocked(corner.pos, end.pos, hulls) or not self.clear(corner, end):
                    continue
                bend = self.point(*corner.pos, tolerance=0)
                self.join_span(start, bend)
                self.join_span(bend, end)
                return True
        return False

    def add_exterior(self):
        ring = self.exterior_ring()
        if not ring:
            return
        for p, e in self.exits:
            axis = 0 if e["horizontal"] else 1
            direction = -1 if e["sides"].index(None) == axis else 1
            hulls = [
                (n, x + w / 2, y - h / 2, w / 2, h / 2, 1, 0, w / 2, h / 2)
                for n, (x, y, w, h) in self.rooms.items()
                if n not in e["sides"]
            ]
            nearest = sorted(ring, key=lambda q: dist(p.pos, q.pos))
            for q in nearest:
                if (
                    (q.pos[axis] - p.pos[axis]) * direction > 0
                    and self.clear(p, q)
                    and not blocked(p.pos, q.pos, hulls)
                ):
                    if self.exterior:
                        self.join_span(p, q)
                    elif dist(p.pos, q.pos) <= 500:
                        self.connect(p, q)
                    break
            else:
                if self.exterior and not self.turn_outside(p, nearest, axis, direction, hulls):
                    self.warnings.append(f"间隙 #{e['id']} 到艇外路径之间有遮挡，请检查开口。")

    def uncovered(self):
        replacements = {p for edge in self.edges for p in edge if not p.id}
        gaps = {p.gap for p in replacements if p.gap}
        outside = not self.ring.isdisjoint(replacements)
        keep = set()
        rooms = set()
        for n in self.deleted:
            e = self.scene.entities[n]
            room = self.rooms.get(e.get("room"))
            gap = _ref(_get(self.scene.elements[n], "gap"))
            if gap in gaps or e.get("room") in rooms:
                continue
            if room is None:
                if not outside or gap in self.gaps:
                    keep.add(n)
                continue
            x, y = center(e["rect"])
            ladder = _ref(_get(self.scene.elements[n], "ladders"))
            if not any(
                abs(p.pos[0] - x) <= max(180, self.spacing * 1.5)
                and abs(p.pos[1] - y) <= HEIGHT
                and contains(room, p.pos)
                and (ladder and ladder == p.ladder or not blocked((x, y), p.pos, self.walls))
                for p in replacements
            ):
                rooms.add(e["room"])
        keep.update(n for n in self.deleted if self.scene.entities[n].get("room") in rooms)
        return keep

    def generate(self):
        self.add_stairs()
        self.add_ladders()
        self.add_gaps()
        if self.ruin:
            self.add_ruin()
        else:
            self.add_rows()
        self.join_gaps()
        if self.rect is None and not self.ruin and self.scene.kind != "OutpostModule":
            self.add_exterior()

    def write(self, batch):
        used = {p for edge in self.edges for p in edge}
        if not used and not self.bindings:
            self.warnings.append("所选范围没有可安全连接的路径点。")
            return 0
        if self.deleted and used:
            batch.remove({"ids": sorted(self.deleted)})
        for n, target in self.bindings:
            batch.link({"from": n, "to": target})
        for p in self.points:
            if p.id or p not in used:
                continue
            p.id = batch.add({"kind": "WayPoint", "x": p.pos[0] - 8, "y": p.pos[1] + 8})
            for target in (p.gap, p.ladder):
                if target:
                    batch.link({"from": p.id, "to": target})
        links = {tuple(sorted((a.id, b.id))) for a, b in self.edges}
        for a, b in sorted(links):
            batch.link({"from": a, "to": b})
        return len(links)


def generate_waypoints(batch, scene, *, rect=None, spacing=100, exterior=False, rebuild=False):
    retain = set()
    while True:
        net = _Network(scene, rect, spacing, exterior, rebuild, retain)
        if not net.rooms:
            return {"links": 0, "warnings": ["请先划分舱室（Hull），再生成路径点。"]}
        net.floors()
        if not rebuild and net.covered():
            return {"links": 0, "warnings": []}
        net.generate()
        if not net.deleted or not (uncovered := net.uncovered()):
            break
        retain.update(uncovered)
    if retain:
        net.warnings.append(f"部分区域缺少替代路线，已保留 {len(retain)} 个旧路径点。")
    return {"links": net.write(batch), "warnings": net.warnings}

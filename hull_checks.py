from collections import Counter, defaultdict
from itertools import chain
from math import ceil, sqrt

from PIL import Image, ImageDraw

from crew_paths import door_settings
from scene import center, gap_probes

HALF_GRID = 8


def _boundaries(scene, walls):
    for _, x, y, w, h, c, s, _, _ in walls:
        if w > h:
            w += HALF_GRID
        else:
            h += HALF_GRID
        yield [(x + u * c - v * s, y + u * s + v * c) for u, v in ((-w, -h), (w, -h), (w, h), (-w, h))]

    for e in scene.entities.values():
        if e["kind"] != "Item" or e["disabled"] or e.get("parent"):
            continue
        door = door_settings(scene, e)
        if not door:
            continue
        gap = scene.entities.get(e.get("gapId"))
        x, y, w, h = (gap or e)["rect"]
        vertical = gap["horizontal"] if gap else not door["horizontal"]
        if not vertical:
            yield [(x - HALF_GRID, y - h / 2), (x + w + HALF_GRID, y - h / 2)]
        else:
            yield [(x + w / 2, y + HALF_GRID), (x + w / 2, y - h - HALF_GRID)]


def _regions(mask, samples, scan_all):
    width, height = mask.size
    data = bytearray(mask.tobytes())

    def seeds():
        if scan_all:
            pos = 0
            while (pos := data.find(b"\0", pos)) >= 0:
                yield pos
        else:
            for row, points in samples.items():
                for col, _, _ in points:
                    yield row * width + col

    for start in seeds():
        if data[start]:
            continue
        hits = defaultdict(list)
        spans = [start]
        runs = []
        left, top, right, bottom = width, height, 0, 0
        while spans:
            p = spans.pop()
            if data[p]:
                continue
            lo = data.rfind(b"\1", 0, p) + 1
            hi = data.find(b"\1", p)
            data[lo:hi] = b"\1" * (hi - lo)
            y, x = divmod(lo, width)
            end = x + hi - lo
            if scan_all:
                runs.append((y, x, end))
            left, top, right, bottom = min(left, x), min(top, y), max(right, end), max(bottom, y + 1)
            for sx, kind, n in samples.get(y, ()):
                if x <= sx < end:
                    hits[kind].append(n)
            for delta in (-width, width):
                cursor = lo + delta
                while (cursor := data.find(b"\0", cursor, hi + delta)) >= 0:
                    spans.append(cursor)
                    cursor = data.find(b"\1", cursor)
        if left <= 1 or top <= 1 or right >= width - 1 or bottom >= height - 1:
            continue
        if min(right - left, bottom - top) >= 2:
            yield (left, top, right - left, bottom - top), hits, runs


def interior_spaces(scene, walls, anchors, *, dividers=None, covered=()):
    shapes = list(_boundaries(scene, walls))
    if not shapes:
        return
    xs, ys = zip(*(point for shape in shapes for point in shape))
    left, top = min(xs), max(ys)
    width, height = max(xs) - left, top - min(ys)
    step = max(HALF_GRID, ceil(sqrt(width*height)/4096),ceil(max(width, height) / 16384))
    w, h = ceil(width / step) + 5, ceil(height / step) + 5

    def cell(x, y):
        return round((x - left) / step) + 2, round((top - y) / step) + 2

    samples = defaultdict(list)
    for pos, kind, n in anchors:
        x, y = cell(*pos)
        if 0 < x < w - 1 and 0 < y < h - 1:
            samples[y].append((x, kind, n))
    if not samples and dividers is None:
        return
    mask = Image.new("L", (w, h))
    draw = ImageDraw.Draw(mask)
    draw.rectangle((0, 0, w - 1, h - 1), outline=1)
    for shape in shapes:
        path = [cell(*point) for point in shape]
        if len(shape) == 2:
            draw.line(path, fill=1)
        else:
            draw.polygon(path, fill=1)
    for a, b in dividers or ():
        draw.line([cell(*a), cell(*b)], fill=1)
    for x, y, rw, rh in chain((r["rect"] for r in scene.rooms), covered):
        if min(rw, rh) > 0:
            draw.rectangle([cell(x, y), cell(x + rw, y - rh)], fill=1)
    for (x, y, rw, rh), hits, runs in _regions(mask, samples, dividers is not None):
        rect = [round(left + (x - 2.5) * step), round(top - (y - 2.5) * step), rw * step, rh * step]
        yield rect, hits, [(j - y, a - x, b - x) for j, a, b in runs], step


def check_coverage(scene, walls, add):
    anchors = []
    machines = {}
    for n, e in scene.entities.items():
        if e["disabled"] or e.get("parent") or e.get("wire"):
            continue
        if e["kind"] == "Gap":
            sides = e["sides"]
            if sides.count(None) == 1:
                anchors.append((gap_probes(e)[sides.index(None)], "gap", n))
        elif e.get("room") is None:
            if e["kind"] == "WayPoint":
                spawn = e["attrs"].get("spawn", "Path").lower()
                if not e["attrs"].get("gap") and spawn in ("path", "human", "cargo"):
                    anchors.append((center(e["rect"]), "node", n))
            elif e["kind"] == "Item" and not e["hidden"]:
                if any(c["name"].lower() in ("pump", "oxygengenerator") for c in e["components"]):
                    machines[n] = e
                    anchors.append((center(e["rect"]), "machine", n))
    if not anchors:
        return

    for rect, hits, _, _ in interior_spaces(scene, walls, anchors):
        gaps, devices, nodes = sorted(hits["gap"]), sorted(hits["machine"]), sorted(hits["node"])
        counts = Counter(machines.pop(n)["name"] for n in devices)
        equipment = "、".join(f"{count} 台{name}" for name, count in counts.items())
        if gaps:
            gap = scene.entities[gaps[0]]
            side = gap["sides"].index(None)
            probes = gap_probes(gap)
            direction = ("左侧", "右侧") if probes[0][0] != probes[1][0] else ("上方", "下方")
            text = f"间隙 #{gaps[0]} {direction[side]}缺少舱室（Hull）"
            if equipment:
                text += f"，影响 {equipment}"
        elif devices:
            text = f"{equipment}所在区域缺少舱室（Hull）"
        else:
            text = f"路径点 #{nodes[0]} 附近缺少舱室（Hull）"
        add("hull", "missing-hull", text, (gaps + devices) or nodes[:1], rect=rect)

    for n, e in machines.items():
        add("hull", "missing-hull", f"{e['name']} #{n} 位于舱室范围（Hull）外", [n])

from collections import defaultdict, deque
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil, dist, floor, inf

import edits
from catalog import _number, _yes
from preferences import DEFAULTS
from scene import Scene, center, overlap, rotated_bounds, union
from survey import SYSTEM_TAGS, Survey


@dataclass(frozen=True, slots=True)
class _Edge:
    start: tuple[int, str]
    end: tuple[int, str]
    wire: int | None
    box: int | None = None
    local: str | None = None
    wireless: bool = False

    def record(self, candidate, control):
        a, output = self.start
        b, input_name = self.end
        row = {"from": a, "output": output, "to": b, "input": input_name, "wire": self.wire}
        if self.box is not None:
            row.update(box=self.box, local=self.local)
        if self.wireless:
            row["wireless"] = True
        if candidate:
            row["candidate"] = True
        if control:
            row["control"] = True
        return row


def _components(graph):
    reverse = defaultdict(list)
    for v, others in graph.items():
        for w in others:
            reverse[w].append(v)
    seen, order = set(), []
    for root in sorted(graph):
        stack = [(root, False)]
        while stack:
            node, done = stack.pop()
            if done:
                order.append(node)
            elif node not in seen:
                seen.add(node)
                stack.append((node, True))
                stack.extend((n, False) for n in sorted(graph.get(node, ())) if n not in seen)
    while order:
        node = order.pop()
        if node not in seen:
            continue
        group = [node]
        seen.remove(node)
        for v in group:
            for w in reverse[v]:
                if w in seen:
                    seen.remove(w)
                    group.append(w)
        yield sorted(group)


class _Signals:
    def __init__(self, scene):
        self.scene = scene
        self.index = index = Survey(scene)
        self.parts = index.parts
        self.pins = {
            k: v for k, v in index.pins.items() if not v["power"] and not scene.entities[k[0]]["disabled"]
        }
        self.buses = {
            (n, pin)
            for n, pin in self.pins
            if pin.startswith("signal")
            and ("powertransfer" in self.parts[n] or n in index.bus)
            and not self.parts[n].intersection(("relaycomponent", "powerdistributor"))
        }
        self.incoming = defaultdict(list)
        self.inputs = defaultdict(list)
        self.boxes = {}
        self.wires = []
        self.logic = {n for n, e in scene.entities.items() if e.get("circuitComponent")}
        self.radios = defaultdict(list)
        for n, name in self.pins:
            if (n, name) in self.buses or not self.output((n, name)):
                self.inputs[n].append(name)
        for n, parts in self.parts.items():
            item = scene.entities[n]
            if item["disabled"] or not item["pins"]:
                continue
            if "circuitbox" in parts and scene.elements[n].find("CircuitBox") is not None:
                self._box(n)
        for wire, ends in sorted(scene.endpoints.items()):
            cable = scene.entities.get(wire)
            if (
                not cable
                or not cable.get("wire")
                or cable.get("parent")
                or cable["disabled"]
                or len(ends) != 2
            ):
                continue
            a, b = ((ep["id"], ep["pin"]) for ep in ends)
            if a[0] == b[0] or a not in self.pins or b not in self.pins:
                continue
            for start, end in ((a, b), (b, a)):
                if (self.output(start) or start in self.buses) and (
                    not self.output(end) or end in self.buses
                ):
                    edge = _Edge(start, end, wire)
                    self.incoming[end].append(edge)
                    self.wires.append(edge)

    def output(self, key):
        return self.pins[key]["direction"] == "output"

    def _box(self, n):
        circuit = self.scene.circuit(n)
        for c in circuit["components"]:
            if c["id"] in self.scene.entities:
                self.boxes[c["id"]] = n
        for row in circuit["wires"]:
            if not row.get("from") or not row.get("to"):
                continue
            start, end = tuple(row["from"]), tuple(row["to"])
            if start in self.pins and end in self.pins:
                self.incoming[end].append(_Edge(start, end, row["wire"], n, row["local"]))

    def _radio(self, n):
        saved = edits._child(self.scene.elements[n], "wificomponent")
        base = edits._child(
            self.scene.catalog.definitions.get(self.scene.entities[n]["key"]), "wificomponent"
        )

        def field(k, default):
            return edits._get(saved, k, edits._get(base, k, default))

        channel = min(10000, max(0, int(_number(field("channel", "0")))))
        radius = max(0, _number(field("range", "20000")))
        self.radios[channel].append(
            (n, field("teamid", "None").lower(), radius, _yes(field("allowcrossteamcommunication", "false")))
        )

    def link_radios(self):
        for n, parts in self.parts.items():
            e = self.scene.entities[n]
            if "wificomponent" in parts and not e["disabled"] and (not e.get("parent") or n in self.boxes):
                self._radio(n)
        for group in self.radios.values():
            for rx, team, _, cross in group:
                end = (rx, "signal_out")
                if end not in self.pins:
                    continue
                for tx, other, radius, _ in group:
                    start = (tx, "signal_in")
                    if rx == tx or not self.incoming.get(start) or (not cross and team != other):
                        continue
                    if dist(center(self.rect(tx)), center(self.rect(rx))) <= radius:
                        self.incoming[end].append(_Edge(start, end, None, wireless=True))

    def rect(self, n):
        return self.scene.entities[self.boxes.get(n, n)]["rect"]

    def resolve(self, n, pin):
        item = self.scene.get(n)
        if item["kind"] != "Item" or item.get("wire") or not item.get("pins"):
            raise ValueError(f"#{n} 没有接线端口")
        if item["disabled"]:
            raise ValueError(f"#{n} 已禁用")
        if not pin:
            active = [
                (n, p["name"])
                for p in item["pins"]
                if (p["direction"] == "input" or p["name"] == "power" or (n, p["name"]) in self.buses)
                and (p["wires"] or self.incoming.get((n, p["name"])))
            ]
            if active:
                return active
            return [(n, p["name"]) for p in item["pins"] if p["direction"] == "input"] or [
                (n, p["name"]) for p in item["pins"]
            ]
        matches = [p for p in item["pins"] if p["name"].casefold() == pin.casefold()]
        if not matches:
            matches = [
                p
                for p in item["pins"]
                if pin.casefold() in {v.casefold() for v in [p["label"], *p["aliases"]]}
            ]
        if len(matches) != 1:
            raise ValueError(f"请指定 #{n} 的端口名称")
        return [(n, matches[0]["name"])]

    def dependencies(self, key):
        n, name = key
        if not self.output(key) or key in self.buses:
            return
        parts = self.parts[n]
        if "circuitbox" in parts or name in (
            "condition_out",
            "power_value_out",
            "load_value_out",
            "activate_out",
        ):
            return
        wired = [p for p in self.inputs[n] if self.incoming.get((n, p))]
        if "relaycomponent" in parts:
            if name.startswith("signal_out"):
                partner = name.replace("signal_out", "signal_in", 1)
                if partner in wired:
                    yield (n, partner), False, False
            if name == "state_out" or name.startswith("signal_out"):
                for p in wired:
                    if p in ("set_state", "toggle"):
                        yield (n, p), False, True
            return
        if "powerdistributor" in parts:
            target = name.replace("supply_ratio_out_", "set_supply_ratio_", 1)
            if target in wired:
                yield (n, target), False, False
            return
        if "wificomponent" in parts:
            for p in wired:
                if p in ("set_channel", "set_range"):
                    yield (n, p), False, True
            return
        if name in ("state_out", "on_dock", "on_undock") and parts.intersection(
            ("door", "dockingport", "lightcomponent")
        ):
            for p in wired:
                if p in ("set_state", "toggle", "set_docking_state", "toggle_docking"):
                    yield (n, p), False, True
            return
        if parts & SYSTEM_TAGS["sensors"] or parts.intersection(
            ("steering", "reactor", "reactorbase", "powertransfer", "powercontainer", "engine", "pump")
        ):
            return
        selector = parts.intersection(("multiplexercomponent", "demultiplexercomponent"))
        if selector:
            multiplexer = "multiplexercomponent" in selector
            saved = edits._child(
                self.scene.elements[n], "multiplexercomponent" if multiplexer else "demultiplexercomponent"
            )
            channel = max(0, int(_number(edits._get(saved, "selectedconnection", 0))))
            controls = ("set_input", "move_input") if multiplexer else ("set_output", "move_output")
            dynamic = any(p in controls for p in wired)
            for p in wired:
                if p in controls:
                    yield (n, p), False, True
                elif not name.startswith("selected_"):
                    selected = p == f"signal_in{channel}" if multiplexer else name == f"signal_out{channel}"
                    if selected or dynamic:
                        yield (n, p), dynamic, False
            return
        known = bool(parts & SYSTEM_TAGS["logic"])
        for p in wired:
            control = p.startswith(("set_", "move_")) or p in ("toggle", "lock_state")
            yield (n, p), not known, control


def _power_trace(graph, starts):
    index = graph.index
    paths = []
    edges = {}
    depth = {}
    sources = set()
    warnings = []

    def add(path, wires, gates):
        for d, n in enumerate(reversed(path)):
            depth[n] = min(d, depth.get(n, d))
        for a, b, wire in zip(path, path[1:], wires):
            if wire in edges:
                continue
            ends = {ep["id"]: ep["pin"] for ep in graph.scene.endpoints[wire]}
            row = {
                "from": a,
                "output": ends[a],
                "to": b,
                "input": ends[b],
                "wire": wire,
                "power": True,
                "candidate": True,
            }
            if a in index.bus and b in index.bus and ends[a] == ends[b] == "power":
                row["bidirectional"] = True
            for gate in gates:
                if gate["id"] == a:
                    if "isOn" in gate:
                        state = gate["isOn"]
                        row["relay"] = dict(id=a, isOn=None if state is None else _yes(state))
                    else:
                        ratio = max(0, min(1, _number(gate["ratio"], 1)))
                        row["distributor"] = dict(gate, ratio=round(ratio * 100))
            edges[wire] = row

    for n, terminal, wire in starts:
        depth[n] = 0
        branches = []
        routes = index._sources(n, start=terminal, first_wire=wire, branches=branches)
        for route in routes:
            paths.append(dict(route, target=n, pin=terminal))
            sources.add(route["source"]["id"])
            add(route["devices"], route["wires"], route["relays"] + route.get("distributors", []))
        if not routes:
            for path, wires, gates in branches:
                add(path[::-1], wires[::-1], gates)
    if starts and not paths:
        warnings.append("未追踪到可供电的电源。")
    return depth, list(edges.values()), paths, sources, warnings


def _signal_trace(graph, starts, selected):
    queue = deque((key, 0, False, False) for key in starts)
    depths = {n: 0 for n, _ in starts}
    reached = set()
    seen = set()
    visited = defaultdict(set)
    found = {}
    sources = set()
    candidates = set()
    for edge in selected:
        depths[edge.end[0]] = 0
        reached.add(edge.end[0])
        if edge.start in graph.buses and edge.end in graph.buses:
            if _Edge(edge.end, edge.start, edge.wire) in found:
                queue.append((edge.start, 1, False, False))
                continue
        found[edge] = (edge.wireless, False)
        visited[edge.end].add(edge.start)
        queue.append((edge.start, 1, edge.wireless, False))
    while queue:
        key, depth, possible, control = queue.popleft()
        if (key, possible, control) in seen:
            continue
        seen.add((key, possible, control))
        n, name = key
        depths[n] = min(depth, depths.get(n, depth))
        if not possible:
            reached.add(n)
        steps = list(graph.dependencies(key))
        for dep, maybe, setting in steps:
            visited[key].add(dep)
            queue.appendleft((dep, depth, possible or maybe, control or setting))
        incoming = graph.incoming.get(key, ())
        for edge in incoming:
            if (
                key in graph.buses
                and edge.start in graph.buses
                and _Edge(key, edge.start, edge.wire) in found
            ):
                continue
            maybe = possible or edge.wireless
            previous = found.get(edge, (True, True))
            found[edge] = (maybe and previous[0], control and previous[1])
            visited[key].add(edge.start)
            queue.append((edge.start, depth + 1, maybe, control))
        if graph.output(key) and not incoming and not steps and key not in graph.buses:
            parts = graph.parts[n]
            if (
                "circuitbox" in parts
                or "wificomponent" in parts
                or (
                    parts.intersection(("relaycomponent", "multiplexercomponent", "demultiplexercomponent"))
                    and name.startswith("signal_out")
                )
            ):
                continue
            (candidates if possible else sources).add(n)
    cycles = [sorted({n for n, _ in group}) for group in _components(visited) if len(group) > 1]
    edges = []
    for edge, flags in found.items():
        row = edge.record(*flags)
        row["power"] = False
        n, port = edge.start
        if "relaycomponent" in graph.parts[n] and port.startswith("signal_out"):
            state = edits._get(edits._child(graph.scene.elements[n], "relaycomponent"), "ison", None)
            row["relay"] = dict(id=n, isOn=None if state is None else _yes(state))
        if edge.start in graph.buses and edge.end in graph.buses:
            row["bidirectional"] = True
        edges.append(row)
    return depths, edges, sources, candidates - sources, reached, cycles


def trace_signal(scene, ids, *, pin=None):
    if not isinstance(ids, (list, tuple)) or not ids:
        raise ValueError("请选择要追踪的设备或电线")
    ids = list(dict.fromkeys(edits._integer(n, "设备 ID") for n in ids))
    if pin is not None and (len(ids) != 1 or not isinstance(pin, str) or not pin.strip()):
        raise ValueError("指定端口时请选择一台设备")
    graph = _Signals(scene)
    graph.link_radios()
    signal, power, selected, warnings = [], [], [], []
    for n in ids:
        item = scene.get(n)
        if item["disabled"]:
            raise ValueError(f"#{n} 已禁用")
        if item.get("wire"):
            if pin is not None:
                raise ValueError("请选择设备上的端口")
            ends = scene.endpoints.get(n, [])
            if any(ep["power"] for ep in ends):
                if not all(ep["power"] for ep in ends):
                    raise ValueError(f"电线 #{n} 同时连接了供电端和信号端")
                for ep in ends:
                    key = ep["id"], ep["pin"]
                    if len(ends) == 1:
                        power.append((*key, None))
                    elif graph.index.pins[key]["direction"] == "input" or ep["pin"] == "power":
                        power.append((*key, n))
            else:
                match = [e for edges in graph.incoming.values() for e in edges if e.wire == n]
                if match:
                    selected.extend(match)
                elif len(ends) == 1:
                    key = ends[0]["id"], ends[0]["pin"]
                    if key in graph.pins and graph.output(key):
                        signal.append(key)
            if len(ends) < 2:
                warnings.append(f"电线 #{n} 有悬空端点。")
            elif len(ends) > 2:
                warnings.append(f"电线 #{n} 连接了超过两个端口。")
            continue
        terminals = graph.resolve(n, pin)
        for key in terminals:
            if graph.index.pins[key]["power"]:
                power.append((*key, None))
            else:
                signal.append(key)
    sd, se, ss, candidates, reached, cycles = _signal_trace(graph, signal, selected)
    pd, pe, routes, ps, pw = _power_trace(graph, power)
    warnings.extend(pw)
    if any(e.get("candidate") for e in se):
        warnings.append("候选来源包含动态选路、无线传输或未知组件。")
    if not se and not pe and not ss and not ps and not warnings:
        warnings.append("没有接入的信号来源。")
    sources = ss | ps
    nodes = []
    depths = {n: min(sd.get(n, inf), pd.get(n, inf)) for n in sd.keys() | pd.keys()}
    for n in sorted(depths, key=lambda i: (depths[i], i)):
        item = scene.entities[n]
        row = dict(id=n, name=item["name"], rect=graph.rect(n), depth=depths[n], source=n in sources)
        if n in sd and n not in reached and n not in pd:
            row["candidate"] = True
        if n in graph.boxes:
            row["box"] = graph.boxes[n]
        nodes.append(row)
    kind = ("mixed" if signal or selected else "power") if power else "signal"
    return dict(
        ids=ids,
        pin=pin,
        kind=kind,
        nodes=nodes,
        edges=se + pe,
        sources=sorted(sources),
        candidates=sorted(candidates),
        cycles=cycles,
        warnings=warnings,
        powerRoutes=routes,
    )


def _feedback(signals, group):
    starts = [(n, pin) for n in group for pin in signals.inputs[n]]
    *_, loops = _signal_trace(signals, starts, ())
    members = set(group)
    for loop in loops:
        active = members.intersection(signals.boxes.get(n, n) for n in loop)
        if len(active) >= min(2, len(group)):
            yield sorted(active)


def _columns(signals, ids):
    adjacency = {n: set() for n in ids}
    parents = {n: set() for n in ids}
    nearby = defaultdict(set)
    for wire in signals.wires:
        a, b = wire.start[0], wire.end[0]
        if a in ids and b not in ids:
            nearby[a].add(b)
        if b not in ids:
            continue
        queue = [wire.start]
        seen = set()
        for key in queue:
            if key in seen:
                continue
            seen.add(key)
            n = key[0]
            if n in ids:
                adjacency[n].add(b)
                parents[b].add(n)
            elif key in signals.buses:
                queue.extend(e.start for e in signals.incoming[key])
            else:
                nearby[b].add(n)

    groups = list(_components(adjacency))
    depth = {}
    cycles = []
    for group in groups:
        if len(group) > 1 or group[0] in adjacency[group[0]]:
            cycles.extend(_feedback(signals, group))
        layer = 1 + max((depth[src] for n in group for src in parents[n] if src in depth), default=-1)
        depth.update((n, layer) for n in group)
    levels = [[] for _ in range(max(depth.values()) + 1)]
    for n in sorted(ids):
        levels[depth[n]].append(n)

    def key(n):
        external = [center(signals.rect(peer))[1] for peer in sorted(nearby[n] - signals.logic)]
        return (-sum(external) / len(external) if external else 0, n)

    limit = max(2, ceil(len(ids) ** 0.5))
    columns = []
    for level in levels:
        level.sort(key=key)
        columns.extend(level[k : k + limit] for k in range(0, len(level), limit))
    levels = columns
    for columns, neighbors in ((levels, parents), (reversed(levels), adjacency)):
        ranks = {}
        for column in columns:
            scores = {}
            for i, n in enumerate(column):
                related = [ranks[other] for other in sorted(neighbors[n]) if other in ranks]
                scores[n] = sum(related) / len(related) if related else (i + 0.5) / len(column)
            column.sort(key=scores.get)
            ranks.update((n, (i + 0.5) / len(column)) for i, n in enumerate(column))
    return levels, cycles


def _geometry(scene, n):
    r = scene.entities[n]["rect"]
    angle = float(edits._get(scene.elements[n], "rotation", 0))
    if angle:
        outer = union((r, rotated_bounds(r, angle)))
        return [round(v, 7) for v in outer]
    return r


def _grid(columns, rects, hgap, vgap):
    widths = [ceil(max(rects[n][2] for n in col)) for col in columns]
    x = 0
    positions = {}
    for width, column in zip(widths, columns):
        heights = [ceil(rects[n][3]) for n in column]
        y = (sum(heights) + (len(heights) - 1) * vgap) / 2
        for height, n in zip(heights, column):
            a, b, w, h = rects[n]
            positions[n] = [
                a + floor(x + (width - w) / 2 - a + 0.5),
                b + floor(y - (height - h) / 2 - b + 0.5),
                w,
                h,
            ]
            y -= height + vgap
        x += width + hgap
    cx, cy = center(union(rects.values()))
    px, py = center(union(positions.values()))
    dx, dy = floor(cx - px + 0.5), floor(cy - py + 0.5)
    for r in positions.values():
        r[0] += dx
        r[1] += dy
    return positions


def _free_y(dx, target, limits, forbidden):
    ymin, ymax = limits
    y = max(ymin, min(target, ymax))
    below = above = -inf
    for lo, hi, a, b in forbidden:
        if not a < dx < b:
            continue
        if lo >= above:
            if below < y < above or lo >= y:
                break
            below = lo
        above = max(above, hi)
    if not below < y < above:
        return y
    return min((v for v in (below, above) if ymin <= v <= ymax), key=lambda v: abs(v - y), default=None)


def _offsets(plan, rects, columns, obstacles, room):
    left, _, width, height = union(plan.values())
    xmin, xmax = -inf, inf
    if room:
        x, y, w, h = room
        xmin, xmax = ceil(x - left), floor(x + w - left - width)
        if xmin > xmax or height > h:
            return None
    candidates = {max(xmin, min(0, xmax))}
    walls = []
    for n, (x, y, w, h) in plan.items():
        for ox, oy, ow, oh in obstacles:
            a, b = floor(ox - x - w), ceil(ox + ow - x)
            if a >= xmax or b <= xmin:
                continue
            lo, hi = floor(oy - oh - y), ceil(oy - y + h)
            candidates.update(k for k in (a, b) if xmin <= k <= xmax)
            walls.append((lo, hi, a, b, n))
    walls.sort()
    candidates = sorted(candidates, key=lambda dx: (abs(dx), dx))
    for groups in ([list(plan)], columns):
        layers = []
        for layer in groups:
            box = union(plan[n] for n in layer)
            old = union(rects[n] for n in layer)
            target = round(center(old)[1] - center(box)[1])
            if room:
                limits = (ceil(room[1] - room[3] - box[1] + box[3]), floor(room[1] - box[1]))
            else:
                limits = (-inf, inf)
            members = set(layer)
            forbidden = [(lo, hi, a, b) for lo, hi, a, b, n in walls if n in members]
            layers.append((layer, target, limits, forbidden))
        best = inf
        offsets = None
        for dx in candidates:
            score = dx * dx * len(plan)
            if score >= best:
                break
            current = {}
            for layer, target, limits, forbidden in layers:
                dy = _free_y(dx, target, limits, forbidden)
                if dy is None:
                    break
                score += (dy - target) ** 2 * len(layer)
                if score >= best:
                    break
                current.update((n, (dx, dy)) for n in layer)
            else:
                best = score
                offsets = current
        if offsets is not None:
            return offsets
    return None


def _move(batch, columns, rects, obstacles, room, hgap, vgap):
    plan = _grid(columns, rects, hgap, vgap)
    offsets = _offsets(plan, rects, columns, obstacles, room)
    if offsets is None:
        return {}, []
    moved = []
    for n, r in plan.items():
        delta = offsets[n]
        dx, dy = (round(r[i] + delta[i] - rects[n][i]) for i in range(2))
        if dx or dy:
            batch.move(dict(id=n, dx=dx, dy=dy))
            moved.append(n)
        r[0] += delta[0]
        r[1] += delta[1]
    return plan, moved


def _path(start, end, boxes, room):
    if start == end:
        return [list(start)]
    low_x, high_x = sorted((start[0], end[0]))
    low_y, high_y = sorted((start[1], end[1]))
    mid_x = round((low_x + high_x) / 2)
    mid_y = round((low_y + high_y) / 2)
    xmin, xmax = low_x - 96, high_x + 96
    ymin, ymax = low_y - 96, high_y + 96
    if room:
        xmin, xmax = max(xmin, room[0]), min(xmax, room[0] + room[2])
        ymin, ymax = max(ymin, room[1] - room[3]), min(ymax, room[1])
    obstacles = []
    for x, y, w, h in boxes:
        if x + w < xmin or x > xmax or y < ymin or y - h > ymax:
            continue
        gap = min(
            4,
            max(0, max(x - start[0], start[0] - x - w, y - h - start[1], start[1] - y)),
            max(0, max(x - end[0], end[0] - x - w, y - h - end[1], end[1] - y)),
        )
        obstacles.append((x - gap, y - h - gap, x + w + gap, y + gap))

    def clear(a, b):
        l, r = sorted((a[0], b[0]))
        t, u = sorted((a[1], b[1]))
        return not any(x1 < r and l < x2 and y1 < u and t < y2 for x1, y1, x2, y2 in obstacles)

    def simplify(points):
        result = []
        for p in points:
            if result and result[-1] == list(p):
                continue
            if len(result) > 1 and any(result[-2][i] == result[-1][i] == p[i] for i in (0, 1)):
                result.pop()
            result.append(list(p))
        return result

    if (start[0] == end[0] or start[1] == end[1]) and clear(start, end):
        return [list(start), list(end)]
    for a, b in (((mid_x, start[1]), (mid_x, end[1])), ((start[0], mid_y), (end[0], mid_y))):
        if clear(start, a) and clear(a, b) and clear(b, end):
            return simplify((start, a, b, end))
    xs = {low_x, high_x, mid_x}
    ys = {low_y, high_y, mid_y}
    for x1, y1, x2, y2 in obstacles:
        xs.update(v for v in (floor(x1), ceil(x2)) if xmin <= v <= xmax)
        ys.update(v for v in (floor(y1), ceil(y2)) if ymin <= v <= ymax)
    xs, ys = sorted(xs), sorted(ys)
    initial = (xs.index(start[0]), ys.index(start[1]), -1)
    target = xs.index(end[0]), ys.index(end[1])
    queue = [(0, 0, initial)]
    cost = {initial: 0}
    previous = {initial: None}
    while queue:
        _, g, current = heappop(queue)
        if cost[current] < g:
            continue
        x, y, direction = current
        if (x, y) == target:
            result = []
            while current is not None:
                result.append((xs[current[0]], ys[current[1]]))
                current = previous[current]
            return simplify(reversed(result))
        for i, j, axis in ((x + 1, y, 0), (x - 1, y, 0), (x, y + 1, 1), (x, y - 1, 1)):
            if not (0 <= i < len(xs) and 0 <= j < len(ys)):
                continue
            state = i, j, axis
            turn = 12 if direction not in (-1, axis) else 0
            score = g + turn + abs(xs[x] - xs[i]) + abs(ys[y] - ys[j])
            if score >= cost.get(state, inf) or not clear((xs[x], ys[y]), (xs[i], ys[j])):
                continue
            previous[state] = current
            cost[state] = score
            heappush(queue, (score + abs(xs[i] - end[0]) + abs(ys[j] - end[1]), score, state))


def _route(batch, scene, graph, plan, fixed, warnings):
    updated = []
    for edge in graph.wires:
        a, b = edge.start[0], edge.end[0]
        if a not in plan or b not in plan or scene.get(a).get("room") != scene.get(b).get("room"):
            continue
        wid = edge.wire
        wire = edits._child(batch.entities[wid], "wire")
        if wire is None:
            continue
        current = edits._nodes(wire)
        p, q = [edits._center(edits.effective_rect(batch.entities[n], batch.catalog)) for n in (a, b)]
        ends = {ep["id"]: ep["end"] for ep in scene.endpoints[wid]}
        reverse = ends[a] == 1 or ends[b] == 0
        if ends[a] is None and ends[b] is None and current:
            reverse = dist(current[0], q) < dist(current[0], p)
        if reverse:
            p, q = q, p
        boxes = [*fixed.values(), *(r for n, r in plan.items() if n not in (a, b))]
        room = scene.get(a).get("room")
        nodes = _path(p, q, boxes, scene.get(room)["rect"] if room is not None else None)
        if not nodes or len(nodes) > 255:
            warnings.append(f"电线 #{wid} 没有可用的绕行路径，保留原折点。")
        elif current != nodes:
            edits._write_nodes(edits._child(batch._writable(wid), "wire"), nodes)
            batch.changed.add(wid)
            updated.append(wid)
    return updated


def arrange_circuit(batch, op):
    selected = batch._selection(op)
    defaults = DEFAULTS["circuit"]
    column_gap = edits._integer(op.get("columnGap", defaults["columnGap"]), "列间距")
    row_gap = edits._integer(op.get("rowGap", defaults["rowGap"]), "行间距")
    if not (0 <= column_gap <= 1024 and 0 <= row_gap <= 1024):
        raise ValueError("行列间距应为 0 至 1024 像素")
    route = op.get("route", defaults["route"])
    if not isinstance(route, bool):
        raise ValueError("route 应为布尔值")
    scene = Scene(batch.root, batch.catalog, embedded=False)
    graph = _Signals(scene)
    groups = defaultdict(set)
    for n in selected:
        e = scene.get(n)
        if n not in graph.logic:
            continue
        groups[e.get("room")].add(n)
    result = dict(ids=[], fixed=[], moved=[], wires=[], columns=[], cycles=[], groups=[], warnings=[])
    warnings = result["warnings"]
    fixed = {
        n: _geometry(scene, n)
        for n, e in scene.entities.items()
        if e["kind"] == "Item"
        and not e.get("parent")
        and not e.get("wire")
        and not e["disabled"]
        and (
            e.get("pins")
            or e.get("attached")
            or scene.catalog.prefabs.get(e["key"], {}).get("category") not in ("Decorative", "Wrecked")
        )
    }
    plan = {}
    for room_id, ids in sorted(groups.items(), key=lambda item: item[0] or 0):
        if not room_id and scene.rooms:
            warnings.append(f"{len(ids)} 个元件位于舱室外，保留原位。")
            continue
        if len(ids) < 2:
            continue
        room = scene.get(room_id) if room_id is not None else None
        rects = {n: fixed[n] for n in sorted(ids)}
        obstacles = [r for n, r in fixed.items() if n not in ids and (not room or overlap(room["rect"], r))]
        columns, cycles = _columns(graph, ids)
        layout, moved = _move(batch, columns, rects, obstacles, room and room["rect"], column_gap, row_gap)
        if not layout:
            warnings.append(f"{room['name']} #{room_id} 空间不足，请缩小间距或减少元件。")
            continue
        result["groups"].append(dict(room=room_id, ids=sorted(ids), columns=columns))
        result["columns"].extend(columns)
        result["cycles"].extend(cycles)
        result["moved"].extend(moved)
        fixed.update(layout)
        plan.update(layout)
    if not plan and not warnings:
        warnings.append("请在同一舱室内至少选择两个逻辑元件。")
    result["ids"] = sorted(plan)
    result["fixed"] = sorted(set(selected) - plan.keys())
    if route and plan:
        fixed = {n: r for n, r in fixed.items() if n not in plan}
        result["wires"] = _route(batch, scene, graph, plan, fixed, warnings)
    return result

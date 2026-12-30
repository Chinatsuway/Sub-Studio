from __future__ import annotations

from collections import Counter, defaultdict, deque

from edits import _PREFAB_FIELDS, prefab_resets
from scene import LOGIC_COMPONENTS, center, component_types, match, overlap, page, union

SYSTEMS = {
    "pumps": ("Pump",),
    "power": (
        "Reactor",
        "ReactorBase",
        "PowerTransfer",
        "RelayComponent",
        "PowerContainer",
        "PowerDistributor",
    ),
    "navigation": ("Steering", "Sonar", "Engine", "DockingPort", "MiniMap", "SonarTransducer"),
    "air": ("OxygenGenerator", "Vent", "OxygenDetector"),
    "weapons": ("Turret", "TurretAmmo", "ElectricalDischarger"),
    "access": ("Door", "Ladder", "DockingPort"),
    "storage": ("ItemContainer",),
    "sensors": ("WaterDetector", "SmokeDetector", "OxygenDetector", "MotionSensor"),
    "logic": LOGIC_COMPONENTS,
    "lighting": ("LightComponent",),
    "workshop": ("Fabricator", "Deconstructor", "WorkstationComponent"),
}
FIELDS = {
    "Pump": "MaxFlow FlowPercentage IsOn PowerConsumption MinVoltage",
    "Reactor": "MaxPowerOutput FuelConsumptionRate MeltdownDelay",
    "Engine": "MaxForce PowerConsumption MinVoltage",
    "Steering": "NeutralBallastLevel PowerConsumption",
    "OxygenGenerator": "GeneratedAmount PowerConsumption",
    "RelayComponent": "IsOn MaxPower",
    "PowerTransfer": "CanBeOverloaded OverloadVoltage",
    "PowerContainer": "MaxOutput Capacity Charge MaxRechargeSpeed RechargeSpeed",
    "Door": "IsOpen OpeningSpeed ClosingSpeed ToggleWhenClicked",
    "LightComponent": "IsOn Range LightColor",
    "Turret": "RotationLimits Reload PowerConsumption",
    "ItemLabel": "Text",
    "TextDisplay": "Text",
    "MemoryComponent": "Value",
    "SignalCheckComponent": "TargetSignal Output FalseOutput",
    "WifiComponent": "Channel Range",
    "DelayComponent": "Delay",
    "ItemContainer": "AutoFill ExtraStackSize",
    "NotComponent": "ContinuousOutput",
    "OscillatorComponent": "OutputType Frequency",
    "ExponentiationComponent": "Exponent",
    "ModuloComponent": "Modulus",
    "RegExFindComponent": "Expression UseCaptureGroup Output FalseOutput ContinuousOutput",
    "ConcatComponent": "Separator MaxOutputLength",
    "FunctionComponent": "Function",
    "TrigonometricFunctionComponent": "Function UseRadians",
    "ColorComponent": "UseHSV",
    "MotionSensor": "Target RangeX RangeY DetectOffset Output FalseOutput",
    **dict.fromkeys(
        ("MultiplexerComponent", "DemultiplexerComponent"),
        "SelectedConnection WrapAround SkipEmptyConnections",
    ),
    **dict.fromkeys(
        ("AndComponent", "OrComponent", "XorComponent", "EqualsComponent", "GreaterComponent"),
        "Output FalseOutput TimeFrame Value1 Value2",
    ),
    **dict.fromkeys(
        ("AdderComponent", "SubtractComponent", "MultiplyComponent", "DivideComponent"),
        "ClampMin ClampMax TimeFrame",
    ),
    **dict.fromkeys(("SmokeDetector", "WaterDetector"), "Output FalseOutput"),
}
SYSTEM_TAGS = {k: {a.lower() for a in v} for k, v in SYSTEMS.items()}
PARAMS = {k.lower(): {key.lower() for key in v.split()} for k, v in FIELDS.items()}


def _fields(e):
    return {k.lower(): v for k, v in e.attrib.items()}


def _side(items, side):
    if not items or not side:
        return items
    if side not in ("left", "right", "top", "bottom"):
        raise ValueError("side 应为 left、right、top 或 bottom。")
    axis = int(side in {"top", "bottom"})
    key = lambda row: center(row["rect"])[axis]
    value = (max if side in ("right", "top") else min)(map(key, items))
    return [row for row in items if key(row) == value]


def _description(e):
    return dict(id=e["id"], name=e["name"], rect=e["rect"])


def _parameters(element, definition, override_mismatch, compact=True):
    saved = defaultdict(list)
    fallback = defaultdict(list)
    names = {}
    for tree, groups in [(element, saved), (definition, fallback)]:
        if tree is None:
            continue
        for c in tree:
            if not isinstance(c.tag, str):
                continue
            k = c.tag.lower()
            if k not in PARAMS:
                continue
            names.setdefault(k, c.tag)
            groups[k].append(c)
    result = []
    for k, tag in names.items():
        if compact and k == "lightcomponent" and len(names) > 1:
            continue
        for i in range(max(len(saved[k]), len(fallback[k]))):
            values = {}
            inherited = []
            replaced = {}
            if i < len(saved[k]):
                values = {key: v for key, v in saved[k][i].attrib.items() if key.lower() in PARAMS[k]}
                if override_mismatch and i < len(fallback[k]):
                    for key, v in prefab_resets(saved[k][i], fallback[k][i]).items():
                        if key in values:
                            replaced[key] = values[key]
                            values[key] = v
            if i < len(fallback[k]):
                known = {key.lower(): key for key in values}
                for key, v in fallback[k][i].attrib.items():
                    field = key.lower()
                    if field not in PARAMS[k]:
                        continue
                    if field not in known or (override_mismatch and field in _PREFAB_FIELDS.get(k, ())):
                        out = known.get(field, key)
                        values[out] = v
                        inherited.append(out)
            if values:
                row = dict(component=tag, index=i, attrs=values)
                if inherited:
                    row["fromPrefab"] = inherited
                if replaced:
                    row["stored"] = replaced
                result.append(row)
    return result


class Survey:
    def __init__(self, scene):
        self.scene = scene
        self.entities = scene.entities
        self.rooms = {e["id"]: e for e in scene.rooms}
        self.parts = {}
        self.bus = set()
        self.devices = defaultdict(list)
        self.roles = defaultdict(list)
        self.pins = {}
        self.room_members = defaultdict(list)
        self.reverse_links = defaultdict(list)
        self.gap_doors = defaultdict(list)
        self.owners = {}
        for e in self.entities.values():
            n = e["id"]
            if e["kind"] == "Hull":
                for t in e["links"]:
                    self.reverse_links[t].append(n)
                continue
            if e.get("room") and not e.get("parent") and not e.get("wire"):
                self.room_members[e["room"]].append(n)
            for t in e["links"]:
                self.reverse_links[t].append(n)
            if e["kind"] != "Item" or e.get("wire"):
                continue
            el = scene.elements[n]
            base = scene.catalog.definitions.get(e["key"])
            components = component_types(el, base)
            self.parts[n] = components
            tags = _fields(el).get("tags", scene.catalog.prefabs.get(e["key"], {}).get("tags", ""))
            saved_tags = {t.strip().lower() for t in tags.split(",")}
            if saved_tags.intersection({"junctionbox", "dockingport"}):
                self.bus.add(n)
            for pin in e["pins"]:
                self.pins[n, pin["name"]] = pin
            for c in e["containers"]:
                for i, stack in enumerate(c["slots"]):
                    for member in stack:
                        self.owners[member] = dict(id=n, index=c["index"], slot=i)
            if "door" in components and not e.get("parent"):
                for target in e["links"]:
                    if self.entities.get(target, {}).get("kind") == "Gap":
                        self.gap_doors[target].append(n)
            for role, tags in SYSTEM_TAGS.items():
                if not tags.intersection(components) and not (
                    role == "weapons" and "turretammosource" in saved_tags
                ):
                    continue
                if role == "lighting" and len(components.intersection(PARAMS)) > 1:
                    continue
                self.roles[n].append(role)
                if not e.get("parent"):
                    self.devices[role].append(n)

    def _groups(self, rooms):
        eligible = {r["id"] for r in rooms}
        groups = []
        for h in rooms:
            if h["id"] not in eligible:
                continue
            eligible.remove(h["id"])
            group = [h]
            for part in group:
                for other in part["links"] + self.reverse_links[part["id"]]:
                    if other in eligible and self.rooms[other]["name"] == h["name"]:
                        eligible.remove(other)
                        group.append(self.rooms[other])
            groups.append(
                dict(
                    name=h["name"],
                    ids=[part["id"] for part in group],
                    rect=union(part["rect"] for part in group),
                )
            )
        return groups

    def _passages(self, n):
        return [dict(**p, doors=self.gap_doors.get(p["gap"], [])) for p in self.scene.passages.get(n, [])]

    def _ref(self, n):
        e = self.entities.get(n)
        if e is None:
            return dict(id=n, missing=True)
        ref = dict(id=n, name=e["name"])
        if e["identifier"]:
            ref["identifier"] = e["identifier"]
        if e.get("room") in self.rooms:
            ref.update(room=e["room"], roomName=self.rooms[e["room"]]["name"])
        return ref

    def _inventory(self, e):
        path = []
        n = e["id"]
        seen = set()
        while n in self.owners and n not in seen:
            seen.add(n)
            parent = self.owners[n]
            path.append({**self._ref(parent["id"]), "index": parent["index"], "slot": parent["slot"]})
            n = parent["id"]
        return path

    def _circuits(self, n):
        edges = []
        for pin in self.entities[n].get("pins", []):
            for w in pin["wires"]:
                peers = [ep for ep in self.scene.endpoints[w] if (ep["id"], ep["pin"]) != (n, pin["name"])]
                row = dict(
                    wire=w,
                    kind="power" if pin["power"] else "signal",
                    pin=pin["name"],
                    direction=pin["direction"],
                )
                if pin.get("customLabel"):
                    row["label"] = pin["customLabel"]
                wire = self.entities.get(w)
                if wire:
                    row["wireType"] = wire["identifier"]
                if not peers:
                    edges.append(dict(row, peer=None))
                for peer in peers:
                    target = (peer["id"], peer["pin"])
                    opposite = dict(
                        self._ref(peer["id"]), pin=peer["pin"], direction=self.pins[target]["direction"]
                    )
                    if self.pins[target].get("customLabel"):
                        opposite["label"] = self.pins[target]["customLabel"]
                    edges.append(dict(row, peer=opposite))
        return edges

    def _sources(self, n, *, start=None, first_wire=None, branches=None):
        queue = deque()
        seen = set()
        direct_only = bool(self.parts[n].intersection({"turret", "electricaldischarger"}))
        for p in self.entities[n].get("pins", []):
            if not p["power"]:
                continue
            if start is not None:
                if p["name"] == start:
                    queue.append(((n, start), [n], [], []))
            elif p["wires"] and (p["direction"] == "input" or p["name"] == "power"):
                queue.append(((n, p["name"]), [n], [], []))
        found = {}
        while queue:
            terminal, path, wires, gates = queue.popleft()
            if terminal in seen:
                continue
            seen.add(terminal)
            dev, pin = terminal
            data = self.pins[terminal]
            tags = self.parts[dev]
            forwarding = dev != n or (start is not None and first_wire is None)
            if (
                forwarding
                and data["direction"] == "output"
                and tags.intersection({"reactor", "reactorbase", "powercontainer"})
            ):
                if dev not in found:
                    route = dict(
                        source=self._ref(dev),
                        devices=path[::-1],
                        wires=wires[::-1],
                        relays=[r for r in reversed(gates) if "isOn" in r],
                    )
                    distributors = [r for r in reversed(gates) if "pin" in r]
                    if distributors:
                        route["distributors"] = distributors
                    found[dev] = route
                continue
            if direct_only and dev != n:
                continue
            if branches is not None and dev != n and (data["direction"] == "output" or dev in self.bus):
                branches.append((path, wires, gates))
            if forwarding:
                if "powerdistributor" in tags and data["direction"] == "output":
                    incoming = self.pins.get((dev, "power_in"))
                    if not incoming or not incoming["power"]:
                        continue
                    outputs = [
                        p["name"]
                        for p in self.entities[dev]["pins"]
                        if p["power"] and p["direction"] == "output"
                    ]
                    group = outputs.index(pin)
                    saved = self.scene.elements[dev].findall("PowerDistributor/PowerGroup")
                    attrs = _fields(saved[group]) if group < len(saved) else {}
                    label = attrs.get("name", "")
                    gate = dict(
                        id=dev,
                        pin=pin,
                        group=group,
                        name=self.scene.catalog.texts.get(label.lower(), label),
                        ratio=attrs.get("ratio", "1"),
                    )
                    queue.appendleft(((dev, "power_in"), path, wires, [*gates, gate]))
                    continue
                elif "relaycomponent" in tags and pin == "power_out":
                    if (dev, "power_in") not in self.pins:
                        continue
                    rel = next(
                        (c for c in self.scene.elements[dev] if str(c.tag).lower() == "relaycomponent"), None
                    )
                    state = _fields(rel).get("ison") if rel is not None else None
                    queue.appendleft(((dev, "power_in"), path, wires, [*gates, dict(id=dev, isOn=state)]))
                    continue
            for wire in data["wires"]:
                if first_wire is not None and not wires and wire != first_wire:
                    continue
                cable = self.entities.get(wire)
                ends = self.scene.endpoints.get(wire, ())
                if len(ends) != 2 or not cable or cable["disabled"] or not cable.get("wire"):
                    continue
                for peer in ends:
                    other = (peer["id"], peer["pin"])
                    if (
                        not peer["power"]
                        or other in seen
                        or peer["id"] in path
                        or self.entities[peer["id"]]["disabled"]
                    ):
                        continue
                    if direct_only and (
                        "powercontainer" not in self.parts[peer["id"]]
                        or self.pins[other]["direction"] != "output"
                    ):
                        continue
                    if (
                        dev not in self.bus
                        and peer["id"] not in self.bus
                        and data["direction"] == self.pins[other]["direction"]
                    ):
                        continue
                    queue.append((other, [*path, peer["id"]], [*wires, wire], gates))
        return list(found.values())

    def _describe(self, e, details):
        n = e["id"]
        row = dict(
            self._ref(n),
            kind="Wire" if e.get("wire") else e["kind"],
            rect=e["rect"],
            center=center(e["rect"]),
        )
        if e["layer"]:
            row["layer"] = e["layer"]
            if e["layer"] in {
                name.strip() for name in self.scene.meta.get("layerhiddenbydefault", "").split(",")
            }:
                row["layerHiddenByDefault"] = True
        if e["hidden"]:
            row["hiddenInGame"] = True
        if e.get("disabled"):
            row["disabled"] = True
        if e.get("disconnectedWires"):
            row["disconnectedWires"] = e["disconnectedWires"]
        if e.get("looseAt"):
            row["looseAt"] = e["looseAt"]
        if e.get("key") != e["identifier"]:
            row["key"] = e["key"]
        if e.get("parent"):
            row["inside"] = self._inventory(e)
            if e.get("host"):
                row["hostRect"] = self.entities[e["host"]]["rect"]
        if e["kind"] == "Hull":
            members = self.room_members[n]
            row.update(passages=self._passages(n), items=[i for i in members if i in self.parts])
        if e["kind"] == "Gap":
            row.update(sides=e["sides"], doors=self.gap_doors[n])
        elif "sides" in e:
            row["sides"] = e["sides"]
        if e.get("wire"):
            row.update(endpoints=e.get("endpoints"), nodes=e["nodes"])
        if e["kind"] == "WayPoint":
            row["spawn"] = e["attrs"].get("spawn", "Path")
        if n in self.parts:
            row["systems"] = self.roles[n]
            if "turret" in e:
                start, end = e["turret"]["limits"]
                row["turret"] = dict(e["turret"], span=end - start, center=(start + end) / 2)
            element = self.scene.elements[n]
            definition = self.scene.catalog.definitions.get(e["key"])
            active = bool(self.scene.catalog.prefabs.get(e["key"], {}).get("isOverride"))
            mismatch = active != (_fields(element).get("isoverride", "false").lower() == "true")
            params = _parameters(element, definition, mismatch, not details)
            if params:
                row["settings"] = params
            if details and element.find("CircuitBox") is not None:
                row["circuit"] = self.scene.circuit(n)
            if e["containers"]:
                row["inventory"] = [
                    dict(
                        index=c["index"],
                        capacity=c["capacity"],
                        used=sum(bool(stack) for stack in c["slots"]),
                        contents={str(i): stack for i, stack in enumerate(c["slots"]) if stack},
                    )
                    for c in e["containers"]
                ]
            if e["pins"] and details:
                row["connections"] = self._circuits(n)
                sources = self._sources(n)
                if sources:
                    row["powerRoutes"] = sources
                row["freePins"] = [p["name"] for p in e["pins"] if len(p["wires"]) < p["maxWires"]]
        related = set(e["links"]) | set(self.reverse_links[n])
        if related:
            row["linked"] = sorted(related)
            if e.get("sideBySide"):
                row["sideBySide"] = e["sideBySide"]
            if details:
                row["linkedObjects"] = [self._ref(other) for other in sorted(related)]
        issues = [issue for issue in self.scene.issues if n in issue["ids"]]
        if issues:
            row["issues"] = issues
        return row

    def _map(self):
        rooms = []
        for room in self.rooms.values():
            n = room["id"]
            members = self.room_members[n]
            important = {
                role: [i for i in self.devices[role] if self.entities[i].get("room") == n]
                for role in SYSTEMS
                if role not in {"lighting", "logic", "access", "storage"}
            }
            rooms.append(
                dict(
                    _description(room),
                    adjacent=sorted({p["room"] for p in self._passages(n) if p["room"]}),
                    systems={k: v for k, v in important.items() if v},
                    containers=sum("storage" in self.roles[i] for i in members),
                    crewSpawns=sum(
                        "human" in self.entities[i]["attrs"].get("spawn", "").lower() for i in members
                    ),
                )
            )
        return rooms

    def read(self, args):
        room = args.get("room")
        side = args.get("side")
        system = args.get("system")
        if system and system not in SYSTEMS:
            raise ValueError("system 可选 " + "、".join(SYSTEMS))
        q = args.get("q") or ""
        kind = args.get("kind")
        ids = args.get("ids")
        area = args.get("rect")
        if area is not None and (len(area) != 4 or min(area[2:]) <= 0):
            raise ValueError("rect 应为 [左,上,宽,高]，宽高应为正数。")
        if not (room or q or ids or area or system or kind or side or args.get("contained") is not None):
            layout = self._map()
            return dict(
                rooms=layout,
                systems={k: len(v) for k, v in self.devices.items()},
                total=len(layout),
                bounds=self.scene.bounds,
                issues=dict(Counter(i["code"] for i in self.scene.issues)),
                attached=[{k: a[k] for k in ("scope", "name", "pos", "bounds")} for a in self.scene.attached],
            )
        rooms = list(self.rooms.values())
        candidatesByRoom = []
        if room is not None:
            r = str(room).lstrip("#").strip()
            rooms = (
                [h for h in rooms if h["id"] == int(r)]
                if r.isdecimal()
                else [
                    h
                    for h in rooms
                    if match(r, h["name"], _fields(self.scene.elements[h["id"]]).get("roomname", ""))
                ]
            )
            candidatesByRoom = self._groups(rooms)
            rooms = [self.rooms[n] for group in _side(candidatesByRoom, side) for n in group["ids"]]
        room_ids = {h["id"] for h in rooms}
        hits = []
        candidates = [self.scene.get(i) for i in ids] if ids else self.entities.values()
        for e in candidates:
            n = e["id"]
            if system and system not in self.roles[n]:
                continue
            if room is not None and not (
                e.get("room") in room_ids or n in room_ids or room_ids.intersection(e.get("sides", []))
            ):
                continue
            if area and not overlap(area, self.entities[e.get("host", n)]["rect"]):
                continue
            if kind and kind.lower() != ("wire" if e.get("wire") else e["kind"].lower()):
                continue
            if args.get("contained") is not None:
                if bool(e.get("parent")) != args["contained"]:
                    continue
            elif not ids and not q and e.get("parent"):
                continue
            if q and not self.scene.matches(e, q):
                continue
            if not ids and not q and not kind and not system and not args.get("contained"):
                if n not in self.parts:
                    continue
            hits.append(e)
        if room is None:
            hits = _side(hits, side)
        if not ids:
            hits.sort(
                key=lambda e: (
                    -int(q.casefold() in (e["name"].casefold(), e["identifier"])),
                    -int(bool(self.roles[e["id"]])),
                    e["rect"][0],
                    -e["rect"][1],
                    e["id"],
                )
            )
        subset = page(hits, {"limit": 12, **args})
        details = args.get("details", len(subset["items"]) <= 4)
        targets = [self._describe(e, details) for e in subset["items"]]
        subset["items"] = targets
        if side and len(candidatesByRoom) > 1:
            subset["roomCandidates"] = [{**g, "selected": g["ids"][0] in room_ids} for g in candidatesByRoom]
        if room is None:
            relevant = {e.get("room") for e in targets}
            relevant.update(e["id"] for e in targets if e["kind"] == "Hull")
            rooms = [r for r in rooms if r["id"] in relevant]
        subset["rooms"] = [dict(_description(h), passages=self._passages(h["id"])) for h in rooms]
        if not targets and not rooms:
            subset["hint"] = "请核对作用域，可先运行 survey 查看舱室和系统，或移除部分筛选。"
        if any("powerRoutes" in e for e in targets):
            subset["powerNote"] = (
                "按保存的端口和电线追踪的可能供电路径，从电源指向负载。继电器状态可能在运行中变化。"
            )
        return subset

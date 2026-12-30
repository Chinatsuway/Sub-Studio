from collections import defaultdict

from catalog import _number
from crew_paths import check_paths, solid_walls
from hull_checks import check_coverage


def check(scene):
    issues = []

    def add(system, code, text, ids, severity="warning", **details):
        issues.append(
            dict(
                system=system,
                code=code,
                text=text,
                ids=list(dict.fromkeys(i for i in ids if i in scene.entities)),
                severity=severity,
                **details,
            )
        )

    has_paths = has_crew = False
    for n, e in scene.entities.items():
        if e["disabled"]:
            continue
        if e["kind"] == "WayPoint":
            spawn = e["attrs"].get("spawn", "Path").lower()
            has_paths |= spawn == "path"
            has_crew |= "human" in spawn.split(",")
        elif e["kind"] == "Gap" and min(e["rect"][2:]) > 0:
            a, b = e["sides"]
            if a == b:
                if a is None:
                    add("hull", "gap-outside", f"间隙 #{n} 两侧都没有舱室", [n])
                else:
                    add("hull", "gap-in-hull", f"间隙 #{n} 两侧都在舱室 #{a} 内", [n, a])

    walls = list(solid_walls(scene))
    if scene.rooms:
        check_coverage(scene, walls, add)
    if has_paths:
        check_paths(scene, add, walls)
    elif has_crew and scene.rooms and scene.kind in ("Player", "Shuttle"):
        add("paths", "no-path", "已有船员出生点，尚未设置通行路径点", [])

    _wires(scene, add)
    return issues


def _wires(scene, add):
    pins = {}
    buses = set()
    sources = set()
    targets = {}
    graph = defaultdict(list)
    for n, e in scene.entities.items():
        if not e.get("pins") or e["disabled"] or e.get("parent"):
            continue
        components = {c["name"].lower(): c for c in e["components"]}
        parts = components.keys()
        transfer = bool(parts & {"relaycomponent", "powerdistributor"})
        if parts & {"powertransfer", "dockingport"}:
            buses.add(n)
        inputs = []
        outputs = []
        for p in e["pins"]:
            key = n, p["name"]
            pins[key] = p
            if not p["power"]:
                continue
            if p["direction"] == "input":
                inputs.append(key)
            else:
                outputs.append(key)
            if "dockingport" in parts:
                sources.add(key)
        if transfer:
            for key in inputs:
                graph[key].extend(outputs)
        elif n not in buses:
            sources.update(outputs)
        if not inputs:
            continue
        for name in (
            "pump",
            "engine",
            "steering",
            "oxygengenerator",
            "fabricator",
            "deconstructor",
            "minimap",
            "sonar",
        ):
            if name not in parts:
                continue
            c = components[name]
            attrs = {
                k.lower(): v for field in ("defaults", "attrs", "loaded") for k, v in c.get(field, {}).items()
            }
            if _number(attrs.get("powerconsumption"), 0) <= 0:
                continue
            if name == "engine" and _number(attrs.get("maxforce"), 1) <= 0:
                continue
            if not any(p["wires"] for p in e["pins"]) and (e["hidden"] or name == "engine"):
                continue
            targets[n] = inputs
            break

    for wire, ends in scene.endpoints.items():
        if len(ends) != 2 or wire not in scene.elements or scene.elements[wire].find("Wire") is None:
            continue
        a, b = ((ep["id"], ep["pin"]) for ep in ends)
        if a not in pins or b not in pins or scene.entities[wire]["disabled"]:
            continue
        ids = [wire, a[0], b[0]]
        if pins[a]["power"] != pins[b]["power"]:
            add("wires", "wire-type", f"电线 #{wire} 把供电端口接到了信号端口", ids, "error")
            continue
        power = pins[a]["power"]
        if a == b or (power and a[0] == b[0]):
            add("wires", "wire-loop", f"电线 #{wire} 接回了同一设备的端口", ids, "error")
            continue
        if pins[a]["direction"] == pins[b]["direction"] and not any(
            key[0] in buses and (power or key[1].lower().startswith("signal")) for key in (a, b)
        ):
            direction = "输入" if pins[a]["direction"] == "input" else "输出"
            add("wires", "wire-direction", f"电线 #{wire} 两端都是{direction}端口", ids)
            continue
        if power:
            graph[a].append(b)
            graph[b].append(a)

    queue = list(sources)
    while queue:
        for peer in graph.get(queue.pop(), ()):
            if peer not in sources:
                sources.add(peer)
                queue.append(peer)
    for n, inputs in targets.items():
        if not any(p in sources for p in inputs):
            add("wires", "power-disconnected", f"{scene.entities[n]['name']} #{n} 的供电线路未接到电源", [n])

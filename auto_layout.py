from collections import Counter

from edits import _get, _integer, _rect, effective_rect, links
from scene import Scene, union


def check_counts(scene):
    return dict(
        Counter(
            issue["code"]
            for issue in scene.issues
            if issue.get("system") in ("hull", "paths") or issue["code"] == "overlap"
        )
    )


def _edges(paths):
    return {
        (min(n, other), max(n, other))
        for n, row in paths.items()
        for other in row["links"]
        if other in paths and other != n
    }


def _paths(batch):
    return {
        n: dict(
            id=n,
            rect=effective_rect(e, batch.catalog),
            links=links(e),
            gap=_get(e, "gap"),
            ladders=_get(e, "ladders"),
        )
        for n, e in batch.entities.items()
        if e.tag == "WayPoint" and _get(e, "spawn", "Path").lower() == "path"
    }


def _options(op):
    target = op.get("target", "both")
    if target not in ("both", "hulls", "waypoints"):
        raise ValueError("target 应为 hulls、waypoints 或 both")
    for key in ("gaps", "rebuildPaths", "exterior"):
        if key in op and not isinstance(op[key], bool):
            raise ValueError(f"{key} 应为布尔值")
    rect = _rect(op["rect"]) if op.get("rect") is not None else None
    spacing = _integer(op.get("spacing", 100), "spacing")
    if not 60 <= spacing <= 200:
        raise ValueError("路径点间距应为 60 至 200 像素")
    exterior = op.get("exterior", False)
    if exterior and rect is not None and target != "hulls":
        raise ValueError("艇外路径需选择全艇范围")
    excluded = op.get("excludeHulls", [])
    if not isinstance(excluded, list):
        raise ValueError("excludeHulls 应为舱室矩形列表")
    return target, rect, spacing, {tuple(_rect(r)) for r in excluded}


class Generation:
    def __init__(self):
        self.targets = set()
        self.areas = []
        self.created = []
        self.excluded = []
        self.doors = []
        self.warnings = []
        self.original = None

    def run(self, batch, op):
        target, rect, spacing, excluded = _options(op)
        self.targets.add(target)
        self.areas.append(rect)
        offset = len(batch.created)
        scene = Scene(batch.root, batch.catalog, embedded=False)
        if target != "waypoints":
            from auto_hulls import generate_hulls

            detail = generate_hulls(batch, scene, rect=rect, gaps=op.get("gaps", True), exclude=excluded)
            self.warnings.extend(detail["warnings"])
            self.excluded.extend(detail["excludedHulls"])
            self.doors.extend(detail["doorLinks"])
            if target == "both" and (len(batch.created) > offset or detail["doorLinks"]):
                scene = Scene(batch.root, batch.catalog, embedded=False)
        if target != "hulls" and (target == "waypoints" or scene.rooms):
            from auto_waypoints import generate_waypoints

            if self.original is None:
                self.original = _paths(batch)
            detail = generate_waypoints(
                batch,
                scene,
                rect=rect,
                spacing=spacing,
                exterior=op.get("exterior", False),
                rebuild=op.get("rebuildPaths", False),
            )
            self.warnings.extend(detail["warnings"])
        self.created.extend(batch.created[offset:])

    def report(self, batch):
        old = self.original or {}
        new = _paths(batch) if self.original is not None else {}
        removed = [row for n, row in old.items() if n in batch.deleted]
        added = sorted(_edges(new) - _edges(old))
        bindings = [
            [n, int(row[key])]
            for n, row in new.items()
            if n in old
            for key in ("gap", "ladders")
            if row[key] and row[key] != old[n][key]
        ]
        rooms = []
        gaps = waypoints = 0
        for n in self.created:
            e = batch.entities.get(n)
            if e is None:
                continue
            if e.tag == "Hull":
                name = _get(e, "RoomName")
                rooms.append(
                    dict(
                        id=n,
                        rect=effective_rect(e, batch.catalog),
                        name=batch.catalog.texts.get(name.lower(), name),
                    )
                )
            elif e.tag == "Gap":
                gaps += 1
            elif e.tag == "WayPoint":
                waypoints += 1
        doors = [[a, b] for a, b in self.doors if a in batch.entities and b in links(batch.entities[a])]
        report = dict(
            target=next(iter(self.targets)) if len(self.targets) == 1 else "both",
            hulls=len(rooms),
            gaps=gaps,
            waypoints=waypoints,
            links=len(added),
            removedPaths=len(removed),
            rooms=rooms,
            excludedHulls=[r for r in self.excluded if all(room["rect"] != r for room in rooms)],
            doorLinks=doors,
            bindings=bindings,
            addedLinks=added,
            removedWaypoints=removed,
            warnings=list(dict.fromkeys(self.warnings)),
        )
        if all(self.areas):
            report["rect"] = union(self.areas)
        return report

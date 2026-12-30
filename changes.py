from collections import Counter

from scene import metadata


def _values(node, prefix=""):
    for k, v in node.attrib.items():
        yield prefix + k, v
    indexes = Counter()
    for part in node:
        if not isinstance(part.tag, str):
            continue
        key = f"{prefix}{part.tag}[{indexes[part.tag]}]"
        indexes[part.tag] += 1
        if not part.attrib and not len(part):
            yield key, True
        yield from _values(part, key + ".")


def _diff(before, after):
    for key in sorted(before.keys() | after.keys()):
        if before.get(key) != after.get(key):
            yield key, before.get(key), after.get(key)


def _short(value):
    if isinstance(value, str) and len(value) > 192:
        return dict(start=value[:96], end=value[-48:], length=len(value))
    return value


def describe_changes(before, after, result, root, updated, limit=80):
    changes = []
    count = 0

    def note(n, path, old, new):
        nonlocal count
        count += 1
        if len(changes) < limit:
            changes.append(dict(id=n, path=path, before=_short(old), after=_short(new)))

    for key, old, new in _diff(before.meta, after.meta):
        note(None, "meta." + key, old, new)
    if before.root is not root:
        for key, old, new in _diff(metadata(root), metadata(updated)):
            note(None, "main." + key, old, new)
    for i, (a, b) in enumerate(zip(root.findall("LinkedSubmarine"), updated.findall("LinkedSubmarine"))):
        if a is not before.root:
            for key, old, new in _diff(metadata(a), metadata(b)):
                note(None, f"linked[{i}]." + key, old, new)
    changed = []
    for n in result["changed"]:
        old_node, new_node = before.elements[n], after.elements[n]
        previous = count
        for key, a, b in _diff(dict(_values(old_node)), dict(_values(new_node))):
            note(n, key, a, b)
        if count > previous:
            changed.append(n)
    result["changed"] = changed
    result["changes"] = changes
    if count > limit:
        result["omittedChanges"] = count - limit
    removed = []
    for n in result["deleted"][:limit]:
        e = before.entities[n]
        removed.append(
            dict(
                id=n,
                name=e["name"],
                kind="Wire" if e.get("wire") else e["kind"],
                rect=e["rect"],
                **{k: e[k] for k in ("room", "parent", "endpoints") if k in e},
            )
        )
    if removed:
        result["removed"] = removed
    result["noChange"] = not (count or result["created"] or result["deleted"])

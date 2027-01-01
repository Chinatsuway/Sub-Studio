from collections import Counter, defaultdict
from math import cos, radians, sin

import edits
from catalog import _vector, _yes
from scene import center


def _group(batch, op):
    members = batch._expand(batch._selection(op))
    gaps = {
        gap
        for n in members
        if (gap := edits.linked_gap(batch.entities[n], batch.catalog, batch.entities)) is not None
    }
    contained = {item for n in members for item in edits._contents(batch.entities[n])}
    ends = Counter(wire for n in members for wire, _ in edits._wire_ends(batch.entities[n]))
    centers = [
        center(edits.effective_rect(batch.entities[n], batch.catalog))
        for n in members
        if n not in contained
        and n not in gaps
        and n not in ends
        and not edits._get(edits._child(batch.entities[n], "wire"), "nodes")
    ]
    if not centers:
        raise ValueError("请至少选中一个非电线对象作为变换中心")
    pivot = tuple((min(axis) + max(axis)) / 2 for axis in zip(*centers))
    chosen = set(members)
    members.extend(n for n, count in ends.items() if count >= 2 and n in batch.entities and n not in chosen)
    targets = []
    contents = defaultdict(list)
    for n in members:
        owner = batch.circuit_owners.get(n)
        if owner in chosen:
            contents[owner].append(n)
        else:
            targets.append(n)
    return targets, pivot, contents


def _settings(e, catalog):
    kind = e.tag
    if kind not in {"Item", "Structure", "Hull", "Gap", "WayPoint"}:
        raise ValueError(f"不支持对 {kind} 使用选区变换")
    key = catalog.key(kind, edits._get(e, "identifier")) if kind in {"Item", "Structure"} else None
    prefab = catalog.prefabs.get(key, {})
    definition = catalog.definitions.get(key) if key else None
    if kind == "Item" and prefab:
        scale = edits._item_scale(e, definition, prefab)
    else:
        scale = edits._number(edits._get(e, "Scale", prefab.get("scale", 1)), "Scale")
        if kind == "Structure":
            scale = min(10, max(0.1, scale))
    return scale, prefab, definition


def _scale_components(batch, n, prefab, definition, factor):
    e = batch.entities[n]
    use_saved = edits._use_saved_values(e, prefab)
    for component, field, default in (
        ("lightcomponent", "Range", 100),
        ("itemlabel", "TextScale", 1),
        ("wire", "Width", 0.3),
    ):
        saved = edits._children(e, component)
        sources = edits._component_defs(definition, component)
        for index in range(max(len(saved), len(sources))):
            source = sources[index] if index < len(sources) else None
            current = saved[index] if index < len(saved) else None
            if not use_saved and field.lower() in edits._PREFAB_FIELDS.get(component, ()):
                current = None
            value = edits._number(edits._get(current, field, edits._get(source, field, default)), field)
            if component == "lightcomponent":
                value = min(4096, max(0, value))
                updated = min(4096, value * factor)
            else:
                updated = value * factor
            if updated != value:
                batch.set(dict(id=n, component=component, index=index, attrs={field: round(updated, 9)}))


def _resize(e, rect, prefab, factor, attrs):
    core = e.tag in {"Hull", "Gap"}
    axes = [core or prefab.get(key) for key in ("resizeX", "resizeY")]
    if not any(axes):
        return
    raw = edits._get(e, "rect")
    dims = edits._rect(raw, prefab_size=True) if raw else rect.copy()
    if dims[2:] == [0, 0]:
        dims[2:] = [prefab["width"], prefab["height"]]
    for i, resize in enumerate(axes, 2):
        if resize:
            dims[i] = max(1, int(rect[i] * factor))
    attrs["rect"] = dims
    if e.tag == "Structure" and (offset := edits._get(e, "textureoffset")):
        attrs["TextureOffset"] = [edits._number(round(v * factor, 9), "贴图偏移") for v in _vector(offset)]


def _rotate(batch, n, prefab, definition, delta, attrs):
    e = batch.entities[n]
    if e.tag not in {"Item", "Structure"} or not _yes(
        edits._get(definition, "allowrotatingineditor", "true")
    ):
        return
    base = edits._number(edits._get(e, "rotation", 0), "Rotation")
    if e.tag == "Structure":
        flip_x = prefab.get("canFlipX", True) and _yes(edits._get(e, "flippedx"))
        flip_y = prefab.get("canFlipY", True) and _yes(edits._get(e, "flippedy"))
        if flip_x != flip_y:
            delta = -delta
    if "turret" in prefab:
        key = batch.catalog.key(e.tag, edits._get(e, "identifier"))
        turret = edits._turret_settings(e, batch.catalog, key, prefab)
        base = turret["baseRotation"]
        limits = [round(v + delta, 9) for v in turret["limits"]]
        batch.set(dict(id=n, component="Turret", attrs={"RotationLimits": limits}))
    attrs["Rotation"] = round((base + delta + 180) % 360 - 180, 9)


def transform(batch, op):
    if "scale" not in op and "rotation" not in op:
        raise ValueError("选区变换需要 rotation 或 scale")
    factor = edits._number(op.get("scale", 1), "缩放倍率")
    delta = edits._number(op.get("rotation", 0), "旋转角度")
    if factor <= 0:
        raise ValueError("缩放倍率应大于 0")
    members, (px, py), box_contents = _group(batch, op)
    data = {n: _settings(batch.entities[n], batch.catalog) for n in members}
    if factor != 1:
        scales = [settings[0] for settings in data.values()]
        low = 0.01 / max(min(scales), 0.01)
        high = 10 / min(max(scales), 10)
        factor = min(high, max(low, factor))
    if delta % 360 == 0:
        delta = 0
    if not delta and factor == 1:
        return
    c = cos(radians(delta)) * factor
    s = sin(radians(delta)) * factor

    def project(x, y):
        x, y = x - px, y - py
        return round(px + x * c + y * s, 9), round(py - x * s + y * c, 9)

    for n, (scale, prefab, definition) in data.items():
        e = batch._writable(n)
        rect = edits.effective_rect(e, batch.catalog)
        tx, ty = project(*center(rect))
        wire = edits._child(e, "wire")
        nodes = edits._nodes(wire)
        attrs = {}
        if delta:
            _rotate(batch, n, prefab, definition, delta, attrs)
        if factor != 1:
            if e.tag == "Item":
                _scale_components(batch, n, prefab, definition, factor)
            if e.tag in {"Item", "Structure", "Hull"}:
                minimum = 0.1 if e.tag == "Structure" else prefab.get("minScale", 0.01)
                attrs["Scale"] = round(min(prefab.get("maxScale", 10), max(minimum, scale * factor)), 9)
            _resize(e, rect, prefab, factor, attrs)
        if attrs:
            batch.set(dict(id=n, attrs=attrs), move_dependents=False)
        resized = edits.effective_rect(e, batch.catalog)
        x, y = center(resized)
        dx, dy = int(tx - x), int(ty - y)
        connected = {wid for wid, _ in edits._wire_ends(e)}
        external = connected.difference(data)
        if external or n in box_contents:
            ox, oy = edits._center(rect)
            nx, ny = edits._center(resized)
            shift_x, shift_y = nx + dx - ox, ny + dy - oy
            if external:
                batch._shift_wires({n} | connected.intersection(data), shift_x, shift_y)
            if n in box_contents and (shift_x or shift_y):
                batch.move(dict(ids=box_contents[n], dx=shift_x, dy=shift_y))
        if dx or dy:
            edits._translate(e, dx, dy)
        if nodes:
            edits._write_nodes(wire, [project(*p) for p in nodes])
        if dx or dy or nodes or rect != resized:
            batch.changed.add(n)

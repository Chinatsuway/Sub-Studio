from catalog import _child, _fields, _number, _vector, _yes
from edits import _PREFAB_FIELDS, _children, _get, _use_saved_values

_DEFAULTS = {
    "MotionSensor": dict(RangeX=0, RangeY=0, DetectOffset=(0, 0)),
    "WifiComponent": dict(Range=20000),
    "ElectricalDischarger": dict(Range=500, RaycastRange=0),
    "Engine": dict(PropellerPos=(0, 0), DisablePropellerDamage=False),
    "TriggerComponent": dict(BodyOffset=(0, 0), Width=0, Height=0, Radius=0),
    "EntitySpawnerComponent": dict(
        SpawnAreaShape="Rectangle",
        SpawnAreaBounds=(500, 500),
        SpawnAreaRadius=500,
        SpawnAreaOffset=(0, 0),
        MaximumAmountRangePadding=500,
        OnlySpawnWhenCrewInRange=True,
        CrewAreaShape="Rectangle",
        CrewAreaBounds=(500, 500),
        CrewAreaRadius=500,
        CrewAreaOffset=(0, 0),
    ),
}
_NAMES = {key.lower(): key for key in _DEFAULTS}


def _values(name, source, saved, use_saved):
    values = _fields(source)
    if name == "MotionSensor" and "range" in values:
        values["rangex"] = values["rangey"] = values["range"]
    if saved is not None:
        prefab_only = _PREFAB_FIELDS.get(name.lower(), ())
        values.update((k, v) for k, v in _fields(saved).items() if use_saved or k not in prefab_only)
    result = {}
    for key, default in _DEFAULTS[name].items():
        value = values.get(key.lower())
        if isinstance(default, tuple):
            result[key] = _vector(value, default)
        elif isinstance(default, bool):
            result[key] = _yes(value) if value is not None else default
        elif isinstance(default, str):
            result[key] = "Circle" if (value or "").lower() == "circle" else "Rectangle"
        else:
            result[key] = max(0, _number(value, default))
    if name == "MotionSensor":
        for axis, field in enumerate(("RangeX", "RangeY")):
            half = result[field] = min(1000, result[field])
            result["DetectOffset"][axis] = min(half, max(-half, result["DetectOffset"][axis]))
    elif name == "Engine":
        damage = _child(source, "propellerdamage")
        result["DamageRange"] = _number(_get(damage, "damagerange"))
    return result


def device_ranges(element, prefab, catalog):
    if element.tag != "Item":
        return None
    definition = catalog.definitions.get(
        prefab.get("key") or catalog.key("Item", _get(element, "identifier"))
    )
    if definition is None:
        return None
    result = {}
    for node in definition:
        if not isinstance(node.tag, str):
            continue
        tag = node.tag.lower()
        if tag == "trigger":
            result.setdefault("Trigger", []).append(
                [int(_number(_get(node, k))) for k in ("x", "y", "width", "height")]
            )
            continue
        if tag not in _NAMES and not len(node):
            continue
        nested = (
            _children(node, "motionsensor", "triggercomponent")
            if tag not in ("statuseffect", "upgrade")
            else []
        )
        for source in [*nested, node]:
            name = _NAMES.get(source.tag.lower())
            if not name:
                continue
            items = result.setdefault(name, [])
            instances = _children(element, name.lower())
            saved = instances[len(items)] if len(items) < len(instances) else None
            fields = _values(name, source, saved, _use_saved_values(element, prefab))
            if source is not node and saved is None:
                fields["readOnly"] = True
            items.append(fields)
    return result or None

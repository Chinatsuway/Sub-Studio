import re
from ctypes import c_float

from blueprint import kind_of
from catalog import _csv, _number, _yes
from edits import _children, _get, _integer, _set
from mod_loader import _fields


_CLASSES = ("Undefined", "Scout", "Attack", "Transport", "Shuttle")
_EXPERIENCE = ("CrewExperienceLow", "CrewExperienceMid", "CrewExperienceHigh")
_LEGACY = dict(zip(("beginner", "intermediate", "experienced"), _EXPERIENCE))
_LIMITS = {
    "tier": ("级别", 1, 3),
    "recommendedcrewsizemin": ("最少船员", 1, 128),
    "recommendedcrewsizemax": ("最多船员", 1, 128),
    "minreputationtobuy": ("最低声望", 0, 100),
}


def _item_price(definition):
    default = None
    stores = {}
    for node in _children(definition, "price"):
        attrs = _fields(node)
        if "baseprice" in attrs:
            default = int(_number(attrs["baseprice"]))
            for child in _children(node, "price"):
                price = _fields(child)
                legacy = price.get("locationtype")
                store = price.get("storeidentifier", "merchant" + legacy if legacy else "")
                if store:
                    multiplier = c_float(_number(price.get("multiplier"), 1)).value
                    stores[store.lower()] = int(c_float(default * multiplier).value)
        elif "buyprice" in attrs and attrs.get("locationtype"):
            stores[attrs["locationtype"].lower()] = int(_number(attrs["buyprice"]))
    if default is not None:
        stores[None] = default
    return min(stores.values(), default=0)


def _base_price(root, catalog):
    area = item_value = 0
    prices = {}
    definitions = getattr(catalog, "definitions", {})
    resolve = getattr(catalog, "key", None)
    for node in root:
        if node.tag == "Hull":
            rect = _get(node, "rect").split(",")
            w, h = rect[2:] if len(rect) == 4 else (_get(node, "width"), _get(node, "height"))
            area += int(_number(w)) * int(_number(h))
        elif node.tag == "Item":
            identifier = _get(node, "identifier") or _get(node, "name")
            if identifier not in prices:
                key = resolve("Item", identifier) if resolve else identifier.lower()
                prices[identifier] = _item_price(definitions.get(key))
            item_value += prices[identifier]
    hulls = c_float(c_float(area).value / 500).value
    items = c_float(c_float(item_value).value / 100).value
    return max(1000, int(c_float(hulls + items).value))


def _factions(catalog, selected):
    names = catalog.factions.copy()
    for key in selected:
        names.setdefault(key, key)
    return [{"id": key, "name": name} for key, name in names.items()]


def _tags(root):
    raw = _get(root, "tags", "0").strip()
    if raw.isdecimal():
        return int(raw)
    tags = _csv(raw)
    return sum(bit for key, bit in (("shuttle", 1), ("hideinmenus", 2)) if key in tags)


def _crew(root):
    minimum = min(128, max(1, int(_number(_get(root, "recommendedcrewsizemin"), 1))))
    maximum = min(128, max(minimum, int(_number(_get(root, "recommendedcrewsizemax"), 2))))
    return minimum, maximum


def ship_settings(root, catalog):
    kind = kind_of(root)
    if kind not in ("Player", "Shuttle"):
        return None
    attrs = _fields(root)
    price = int(_number(attrs.get("price"), 1000))
    default_tier = 3 if price > 20000 else 2 if price > 10000 else 1
    experience = attrs.get("recommendedcrewexperience", "").lower()
    experience = _LEGACY.get(experience) or next(
        (v for v in _EXPERIENCE if v.lower() == experience), _EXPERIENCE[0]
    )
    factions = _csv(attrs.get("soldbyfaction", ""))
    ship_class = "Shuttle" if kind == "Shuttle" else attrs.get("class", "Undefined")
    minimum, maximum = _crew(root)
    return {
        "price": price,
        "minPrice": _base_price(root, catalog),
        "ismanuallyoutfitted": _yes(attrs.get("ismanuallyoutfitted", "")),
        "class": "Scout" if ship_class == "DeepDiver" else ship_class,
        "tier": int(_number(attrs.get("tier"), default_tier)),
        "recommendedcrewsizemin": minimum,
        "recommendedcrewsizemax": maximum,
        "recommendedcrewexperience": experience,
        "hideinmenus": bool(_tags(root) & 2),
        "soldbyfaction": factions,
        "minreputationtobuy": int(_number(attrs.get("minreputationtobuy"))),
        "factions": _factions(catalog, factions),
    }


def apply_ship_settings(root, catalog, values):
    if not isinstance(values, dict):
        raise ValueError("潜艇设置应为对象")
    if kind_of(root) not in ("Player", "Shuttle"):
        raise ValueError("只有潜艇和穿梭艇可以设置售价和初始配备")
    updates = {}
    original_tags = tags = _tags(root)
    for key, value in values.items():
        if key == "price" or key in _LIMITS:
            label, low, high = ("售价", _base_price(root, catalog), 999999) if key == "price" else _LIMITS[key]
            value = _integer(value, label)
            if not low <= value <= high:
                raise ValueError(f"{label}应在 {low} 至 {high} 之间")
            updates["MinReputationToBuy" if key == "minreputationtobuy" else key] = value
        elif key == "class":
            if value not in _CLASSES:
                raise ValueError("潜艇类型无效")
            shuttle = value == "Shuttle"
            tags = tags | 1 if shuttle else tags & ~1
            updates[key] = None if shuttle else value
        elif key == "recommendedcrewexperience":
            if value not in _EXPERIENCE:
                raise ValueError("船员经验要求无效")
            updates[key] = value
        elif key in ("ismanuallyoutfitted", "hideinmenus"):
            if not isinstance(value, bool):
                raise ValueError("手动配备和菜单隐藏选项需要布尔值")
            if key == "hideinmenus":
                tags = tags | 2 if value else tags & ~2
            else:
                updates[key] = str(value).lower()
        elif key == "soldbyfaction":
            if not isinstance(value, list) or any(
                not isinstance(v, str) or not re.fullmatch(r"[^,\x00-\x1f\ud800-\udfff\ufffe\uffff]+", v.strip())
                for v in value
            ):
                raise ValueError("售卖势力应为标识符列表")
            updates["SoldByFaction"] = ",".join(dict.fromkeys(v.strip().lower() for v in value))
        else:
            raise ValueError(f"未知潜艇设置 {key}")
    if "recommendedcrewsizemin" in updates or "recommendedcrewsizemax" in updates:
        low, high = _crew(root)
        low = updates.get("recommendedcrewsizemin", low)
        high = updates.get("recommendedcrewsizemax", high)
        if low > high:
            if "recommendedcrewsizemax" not in updates:
                updates["recommendedcrewsizemax"] = low
            elif "recommendedcrewsizemin" not in updates:
                updates["recommendedcrewsizemin"] = high
            else:
                raise ValueError("最少船员不能超过最多船员")
    if tags != original_tags:
        updates["tags"] = {1: "Shuttle", 2: "HideInMenus", 3: "Shuttle, HideInMenus"}.get(tags, str(tags))
    for key, value in updates.items():
        _set(root, key, value)

from collections import Counter, defaultdict, deque
from weakref import WeakKeyDictionary

from catalog import _child, _csv, _fields, _number, _yes
from scene import item_condition, page

_indexes = WeakKeyDictionary()


def _percentage(value, default=1):
    return round(100 * _number(value, default), 4)


def _item(cat, key):
    info = cat.prefabs[key]
    name = info["name"]
    if "[type]" in name:
        material = _child(cat.definitions[key], "geneticmaterial")
        if material is not None and (tag := _fields(material).get("nameidentifier")):
            name = name.replace("[type]", cat.texts.get(tag.lower(), tag))
    return {"identifier": key, "name": name, "package": info["package"]}


def _fabricate(cat, tags, key, node, ordinal):
    raw = _fields(node)
    skills = []
    ingredients = {}
    for element in node:
        data = _fields(element)
        tag = element.tag.lower()
        item = data.get("identifier", "").lower()
        if tag == "requiredskill" and item:
            skills.append(
                {
                    "identifier": item,
                    "name": cat.texts.get("skillname." + item, item),
                    "level": _number(data.get("level")),
                }
            )
        elif tag in ("requireditem", "item"):
            selector = "" if item else data.get("tag", "").lower()
            if not (item or selector):
                continue
            item = cat.key("Item", item) if item else ""
            choices = (item,) if cat.prefabs.get(item, {}).get("kind") == "Item" else tags.get(selector, ())
            if not choices:
                return None
            low, high = _percentage(data.get("mincondition")), _percentage(data.get("maxcondition"))
            signature = item, selector, low, high
            prior = ingredients.pop(signature, {})
            count = int(_number(data.get("count", data.get("amount")), 1)) + prior.get("amount", 0)
            default = data.get("defaultitem", "").lower()
            header = cat.texts.get(data.get("header", "").lower())
            ingredients[signature] = {
                "choices": choices,
                "tag": selector,
                "amount": count,
                "minCondition": low,
                "maxCondition": high,
                "default": default if default in choices else choices[0],
                "header": header,
                "useCondition": _yes(data.get("usecondition", "true")),
            }
    order = sorted(ingredients.values(), key=lambda r: (len(r["choices"]), -r["amount"], bool(r["tag"])))
    flexibility = Counter(k for r in order for k in r["choices"])
    row = _item(cat, key)
    label = cat.texts.get("displayname." + raw.get("displayname", "").lower())
    if label:
        row["name"] = label.replace("[itemname]", row["name"])
    row.update(key=key if ordinal == 1 else f"{key}:{ordinal}", amount=int(_number(raw.get("amount"), 1)))
    money = int(_number(raw.get("requiredmoney")))
    if money > 0:
        override = cat.machine_prices.get((row["identifier"], row["amount"], money))
        if override:
            row["baseMoney"] = money
            money, row["pricePackage"] = override
        row["requiredMoney"] = money
    if _yes(raw.get("hidefornontraitors", "")):
        row["hideForNonTraitors"] = True
    return {
        "row": row,
        "machines": _csv(raw.get("suitablefabricators", "")),
        "ingredients": order,
        "flexibility": flexibility,
        "seconds": _number(raw.get("requiredtime"), 1),
        "skills": skills,
        "requiresRecipe": _yes(raw.get("requiresrecipe", "")),
        "condition": _percentage(raw.get("outcondition")),
    }


def _deconstruct(cat, key, nodes):
    products = []
    for node in nodes:
        raw = _fields(node)
        for item in node:
            data = _fields(item)
            product = cat.key("Item", data.get("identifier", ""))
            if cat.prefabs.get(product, {}).get("kind") != "Item":
                continue
            machines = data.get("requireddeconstructor", raw.get("requireddeconstructor", "deconstructor"))
            condition = data.get("outcondition")
            products.append(
                dict(
                    **_item(cat, product),
                    amount=int(_number(data.get("amount"), 1)),
                    machines=_csv(machines),
                    other=_csv(data.get("requiredotheritem", "")),
                    activateButtonText=data.get("activatebuttontext", ""),
                    infoText=data.get("infotext", ""),
                    missingText=data.get("infotextonotheritemmissing", ""),
                    minCondition=max(0, _percentage(data.get("mincondition"), -0.1)),
                    maxCondition=_percentage(data.get("maxcondition")),
                    outMin=_percentage(data.get("outconditionmin", condition)),
                    outMax=_percentage(data.get("outconditionmax", condition)),
                    copyCondition=_yes(data.get("copycondition", "")),
                    weight=_number(data.get("commonness"), 1),
                )
            )
    seconds = _number(raw.get("time"), 1)
    return {
        "row": dict(**_item(cat, key), key=key, amount=1),
        "products": products,
        "seconds": seconds,
        "outpostSeconds": _number(raw.get("timeinoutposts"), seconds),
        "randomCount": int(_number(raw.get("amount"), 1)) if _yes(raw.get("chooserandom", "")) else 0,
    }


def _index(cat):
    if cat in _indexes:
        return _indexes[cat]
    tags = defaultdict(list)
    for key, info in cat.prefabs.items():
        if info["kind"] == "Item":
            for tag in _csv(info.get("tags", "")):
                tags[tag].append(key)
    index = {"fabricator": [], "deconstructor": []}
    for key, definition in cat.definitions.items():
        if cat.prefabs[key]["kind"] != "Item":
            continue
        ordinal = 0
        deconstruction = []
        for node in definition:
            name = str(node.tag).lower()
            if name in ("fabricate", "fabricable", "fabricableitem"):
                ordinal += 1
                if spec := _fabricate(cat, tags, key, node, ordinal):
                    index["fabricator"].append(spec)
            elif name == "deconstruct":
                deconstruction.append(node)
        if deconstruction:
            index["deconstructor"].append(_deconstruct(cat, key, deconstruction))
    _indexes[cat] = index
    return index


def _identities(scene, item):
    tags = scene.catalog.prefabs.get(item["key"], {}).get("tags", "")
    return {item["key"], *_csv(tags), *_csv(_fields(scene.elements[item["id"]]).get("tags", ""))}


def _stock(scene, machine, crafting):
    entries = [("input", machine, 0)]
    if crafting:
        for target in dict.fromkeys(machine["links"]):
            linked = scene.entities.get(target)
            if not linked or target == machine["id"] or not linked.get("containers"):
                continue
            deconstructor = any(c["name"].lower() == "deconstructor" for c in linked["components"])
            entries.append(("output" if deconstructor else "linked", linked, int(deconstructor)))
    seen = {machine["id"]}
    stock = defaultdict(list)
    sources = []
    for role, box, index in entries:
        if len(box["containers"]) <= index:
            continue
        source = {"id": box["id"], "index": index, "name": box["name"], "role": role, "count": 0}
        sources.append(source)
        queue = deque([box["containers"][index]])
        while queue:
            container = queue.popleft()
            for slot, stack in enumerate(container["slots"]):
                for n in stack:
                    e = scene.entities.get(n)
                    if n in seen or not e or e["kind"] != "Item":
                        continue
                    seen.add(n)
                    attrs = _fields(scene.elements[n])
                    value = item_condition(attrs, scene.catalog.definitions.get(e["key"]))
                    stock[e["key"]].append(
                        {
                            "id": n,
                            "source": box["id"],
                            "direct": e.get("parent") == machine["id"],
                            "slot": slot,
                            "condition": round(value * 100, 4),
                        }
                    )
                    source["count"] += 1
                    if crafting and e["containers"]:
                        queue.append(e["containers"][0])
    if crafting:
        for candidates in stock.values():
            candidates.sort(key=lambda i: (not i["direct"], i["condition"], -i["slot"]))
    return sources, stock


def _allocate(recipe, stock, cat=None):
    rows = []
    taken = set()
    for requirement in recipe["ingredients"]:
        choices = requirement["choices"]
        candidates = sorted(
            (k for k in choices if k in stock), key=lambda k: (recipe["flexibility"][k], -len(stock[k]))
        )
        available = [(k, i) for k in candidates for i in stock[k] if i["id"] not in taken]
        matches = [
            (k, i)
            for k, i in available
            if requirement["minCondition"] <= i["condition"] <= requirement["maxCondition"]
        ]
        count = requirement["amount"]
        if cat is None and len(matches) < count:
            return False
        taken.update(item["id"] for _, item in matches[:count])
        if cat is not None:
            first = matches[0][0] if matches else requirement["default"]
            alternatives = dict.fromkeys((first, requirement["default"], *choices))
            rows.append(
                {
                    "identifier": first,
                    "name": requirement["header"] or cat.prefabs[first]["name"],
                    "tag": requirement["tag"],
                    "choices": len(choices),
                    "alternatives": [_item(cat, k) for k in list(alternatives)[:8]]
                    if requirement["tag"]
                    else [],
                    "minCondition": requirement["minCondition"],
                    "maxCondition": requirement["maxCondition"],
                    "useCondition": requirement["useCondition"],
                    "amount": count,
                    "available": len(matches),
                    "outsideCondition": len(available) - len(matches),
                    "missing": max(0, count - len(matches)),
                    "ids": [item["id"] for _, item in matches[:count]],
                    "sources": dict(Counter(item["source"] for _, item in matches)),
                }
            )
    return True if cat is None else rows


def _research_info(scene, stocks):
    def is_material(key):
        return _child(scene.catalog.definitions.get(key, ()), "geneticmaterial") is not None

    materials = []
    for n in stocks:
        item = scene.entities[n]
        if not is_material(item["key"]):
            return None
        types = [item["key"]]
        if item["containers"]:
            for slot in item["containers"][0]["slots"]:
                for child in slot:
                    key = scene.entities[child]["key"]
                    if is_material(key):
                        types.append(key)
        materials.append(types)
    a, b = materials
    shared = not set(a).isdisjoint(b)
    if (len(a) > 1 and len(b) > 1) or (not shared and (len(a) > 1 or len(b) > 1)):
        return "researchstation.novalidcombination"
    return "researchstation.refine" if shared else "researchstation.combine.infotext"


def _deconstructor_info(scene, settings, loaded, stocks):
    texts = scene.catalog.texts
    if loaded and len(stocks) == 2 and (tag := _research_info(scene, stocks)):
        return texts.get(tag, "")
    info = settings.get("infotext", "")
    missing = ""
    active = False
    for sample, _, products in loaded:
        for product in products:
            required = product["other"]
            if required and not any(
                n != sample["id"] and tags.intersection(required) for n, tags in stocks.items()
            ):
                if tag := product["missingText"]:
                    name = texts.get("entityname." + required[0], required[0])
                    missing = texts.get(tag.lower(), tag).replace("[itemname]", name)
                continue
            if product["activateButtonText"]:
                info = product["infoText"]
                return texts.get(info.lower(), info)
            active = True
    return texts.get(info.lower(), info) if active or not missing else missing


def _deconstructor_display(scene, settings, loaded, stocks):
    show = _yes(settings.get("showoutput", "true"))
    counts = Counter()
    random = False
    if show:
        for sample, recipe, products in loaded:
            if recipe["randomCount"]:
                random = True
                continue
            for product in products:
                if product["minCondition"] <= sample["condition"] <= product["maxCondition"]:
                    counts[product["identifier"]] += product["amount"]
    return {
        "showOutput": show,
        "outputs": [dict(**_item(scene.catalog, key), amount=count) for key, count in counts.items()],
        "randomOutput": random,
        "infoText": _deconstructor_info(scene, settings, loaded, stocks),
    }


def _recycle(scene, recipe, products, inputs, stocks, simultaneous):
    sample = inputs[-1] if inputs else None
    condition = sample["condition"] if sample else 100
    rows = []
    for product in products:
        row = {
            k: v
            for k, v in product.items()
            if k not in ("machines", "other", "activateButtonText", "infoText", "missingText")
        }
        required = product["other"] if simultaneous else []
        extra = [
            n
            for n, tags in stocks.items()
            if (not sample or n != sample["id"]) and tags.intersection(required)
        ]
        if required:
            row.update(
                requiredOtherItem=required,
                otherIds=extra,
                otherNames=[scene.catalog.prefabs.get(k, {}).get("name", k) for k in required],
            )
        row["eligible"] = row["minCondition"] <= condition <= row["maxCondition"] and (
            not required or bool(extra)
        )
        if row["copyCondition"]:
            row["outMin"] = row["outMax"] = round(condition * row["outMax"] / 100, 4)
        rows.append(row)
    return {
        "inputId": sample["id"] if sample else None,
        "condition": condition,
        "products": rows,
        "randomCount": min(
            sum(not r.get("requiredOtherItem") or bool(r["otherIds"]) for r in rows), recipe["randomCount"]
        ),
    }


def preview(scene, args):
    machine = scene.get(args.get("id"))
    component = next(
        (c for c in machine["components"] if c["name"].lower() in ("fabricator", "deconstructor")), None
    )
    if component is None:
        raise ValueError("请选择加工台或解构仪。")
    kind = component["name"].lower()
    crafting = kind == "fabricator"
    settings = {
        k.lower(): v for src in ("defaults", "attrs", "loaded") for k, v in component.get(src, {}).items()
    }
    speed = _number(settings.get("fabricationspeed" if crafting else "deconstructionspeed"), 1)
    identities = _identities(scene, machine)
    sources, stock = _stock(scene, machine, crafting)
    stocks = (
        {}
        if crafting
        else {i["id"]: _identities(scene, scene.entities[i["id"]]) for items in stock.values() for i in items}
    )
    words = str(args.get("q") or "").casefold().split()
    desired = str(args.get("key") or "").lower()
    results = []
    matches = {}
    loaded = []
    ready_count = 0
    for recipe in _index(scene.catalog)[kind]:
        row = recipe["row"]
        products = []
        if crafting:
            if recipe["machines"] and identities.isdisjoint(recipe["machines"]):
                continue
        else:
            products = [
                p for p in recipe["products"] if not p["machines"] or not identities.isdisjoint(p["machines"])
            ]
            if not products:
                continue
            loaded.extend((sample, recipe, products) for sample in stock.get(row["identifier"], ()))
        if words:
            full = f"{row['name']} {row['identifier']} {row['package']}".casefold()
            if not all(word in full for word in words):
                continue
        ready = _allocate(recipe, stock) if crafting else bool(stock.get(row["identifier"]))
        if ready:
            ready_count += 1
        if args.get("ready") and not ready:
            continue
        entry = dict(row, ready=ready)
        if not crafting:
            entry["available"] = len(stock.get(row["identifier"], ()))
        results.append(entry)
        matches[row["key"]] = (recipe, products)
    exact = " ".join(words)
    results.sort(
        key=lambda row: (
            exact not in (row["identifier"], row["name"].casefold()),
            not row["ready"],
            row["name"].casefold(),
            row["identifier"],
        )
    )
    limit = max(1, min(64, int(args.get("limit", 24))))
    offset = max(0, int(args.get("offset", 0)))
    if offset >= len(results):
        offset = 0
    selected = next((r for r in results if r["key"] == desired), None)
    if selected:
        offset = (results.index(selected) // limit) * limit
    result = page(results, {"offset": offset, "limit": limit})
    result.update(
        kind=kind, id=machine["id"], sources=sources, readyCount=ready_count, speed=speed, selected=None
    )
    if not crafting:
        loaded.sort(key=lambda entry: entry[0]["slot"])
        result.update(_deconstructor_display(scene, settings, loaded, stocks))
    if not result["items"] or (desired and selected is None and not args.get("ready")):
        return result
    selected = selected or result["items"][0]
    recipe, products = matches[selected["key"]]
    detail = dict(selected)
    seconds = recipe["seconds"]
    if crafting:
        skills = [
            dict(
                skill, level=round(skill["level"] * _number(settings.get("skillrequirementmultiplier"), 1), 2)
            )
            for skill in recipe["skills"]
        ]
        detail.update(
            skills=skills,
            requiresRecipe=recipe["requiresRecipe"],
            requiredMoney=selected.get("requiredMoney", 0),
            condition=recipe["condition"],
            ingredients=_allocate(recipe, stock, scene.catalog),
        )
    else:
        if scene.kind == "Outpost":
            seconds = recipe["outpostSeconds"]
        detail.update(
            _recycle(
                scene,
                recipe,
                products,
                stock.get(selected["identifier"], []),
                stocks,
                _yes(settings.get("deconstructitemssimultaneously", "")),
            )
        )
    detail["seconds"] = round(seconds / speed, 3) if speed > 0 else None
    result["selected"] = detail
    return result

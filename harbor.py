import hashlib
import json
import re
import xml.etree.ElementTree as ET

from blueprint import file_stamp
from mod_loader import _children, _fields
from textures import asset_folder

DLC = "3714450"
FILE = "Harbor.xml"
TEXT = {"Harbor.zh.xml": "Simplified Chinese", "Harbor.en.xml": "English"}
CATEGORIES = {
    "basic": ("基础", "OwnedOutpostBasicModule"),
    "admin": ("行政", "OwnedOutpostAdminModule"),
    "crew": ("船员", "OwnedOutpostCrewModule"),
    "engineering": ("工程", "OwnedOutpostEngineeringModule"),
    "medical": ("医疗", "OwnedOutpostMedicalModule"),
    "research": ("研究", "OwnedOutpostResearchModule"),
    "farming": ("农业", "OwnedOutpostFarmingModule"),
    "mining": ("采矿", "OwnedOutpostMineModule"),
    "shipyard": ("船坞", "OwnedOutpostShipyardModule"),
    "security": ("安保", "SecurityModule"),
    "turrets": ("炮塔", "TurretModule"),
    "largeturrets": ("大型炮塔", "TurretModuleLarge"),
    "rocket": ("火箭", "RocketBay"),
    "misc": ("杂项", "OwnedOutpostMiscModule"),
}
DEFAULT = dict(
    enabled=False, category="basic", price=300, timeStepsToBuild=1, maxCountPerCategory=None,
    materials=[], requiredResearch="", disallowModulesAbove=False, outpostSecondaryFaction="",
)


def _number(value, label, minimum=0):
    if type(value) is not int or not minimum <= value <= 2147483647:
        raise ValueError(f"{label}须为不小于 {minimum} 的整数。")
    return value


def _identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[\w.-]+", value.strip()):
        raise ValueError(f"请填写有效的{label}标识符。")
    return value.strip().lower()


def settings(previous, patch):
    if not isinstance(patch, dict):
        raise ValueError("港口设置须为对象。")
    unknown = patch.keys() - DEFAULT.keys()
    if unknown:
        raise ValueError("未知的港口设置 · " + ", ".join(sorted(unknown)))
    data = DEFAULT | (previous or {}) | patch
    for key in ("enabled", "disallowModulesAbove"):
        if type(data[key]) is not bool:
            raise ValueError(f"{key} 须为布尔值。")
    data["category"] = _identifier(data["category"], "分类")
    _number(data["price"], "建造价格")
    _number(data["timeStepsToBuild"], "工期")
    if data["maxCountPerCategory"] is not None:
        _number(data["maxCountPerCategory"], "同类上限", 1)
    for key, label in (("requiredResearch", "科技"), ("outpostSecondaryFaction", "派系")):
        if data[key] not in (None, ""):
            data[key] = _identifier(data[key], label)
        else:
            data[key] = ""
    if not isinstance(data["materials"], list):
        raise ValueError("材料须为列表。")
    amounts = {}
    for row in data["materials"]:
        if not isinstance(row, dict) or not isinstance(row.get("item"), str):
            raise ValueError("每种材料都需要物品和数量。")
        item = ",".join(dict.fromkeys(_identifier(key, "材料") for key in row["item"].split(",")))
        amount = _number(row.get("amount"), "材料数量", 1)
        amounts[item] = _number(amounts.get(item, 0) + amount, "材料数量", 1)
    data["materials"] = [{"item": k, "amount": v} for k, v in amounts.items()]
    return data


def _parse(node, a):
    materials, tech = [], ""
    for child in node:
        row = _fields(child)
        if child.tag.lower() == "resourcecost":
            materials.append({"item": row["item"], "amount": int(row["amount"])})
        elif child.tag.lower() == "requiredresearch":
            tech = row["identifier"]
    maximum = int(a.get("maxcountpercategory", "2147483647"))
    return settings(None, dict(
        enabled=a.get("sold", "true").lower() == "true", category=a.get("category", "basic"),
        price=int(a.get("price", "0")), timeStepsToBuild=int(a.get("timestepstobuild", "4")),
        maxCountPerCategory=maximum if 0 < maximum < 2147483647 else None,
        materials=materials, requiredResearch=tech,
        disallowModulesAbove=a.get("disallowmodulesabove", "false").lower() == "true",
        outpostSecondaryFaction=a.get("outpostsecondaryfaction", ""),
    ))


class Catalog:
    def __init__(self):
        self.enabled = False
        self.modules = {}
        self.technologies = set()
        self.categories = set(CATEGORIES)

    def register(self, spec, catalog):
        attrs = _fields(spec.element)
        if not attrs.get("modulefile"):
            return
        path = catalog._path(attrs["modulefile"], spec.owner).resolve()
        try:
            data = _parse(spec.element, attrs)
        except (KeyError, ValueError):
            catalog.warnings.append(f"港口模块参数无效 · {path.name}")
            return
        self.categories.add(data["category"])
        if data["enabled"]:
            self.modules.setdefault(path, data)

    def choices(self, catalog):
        names = catalog.texts
        categories = [
            {"id": k, "name": names.get("modulecategory." + k, CATEGORIES.get(k, (k,))[0])}
            for k in [*CATEGORIES, *sorted(self.categories - CATEGORIES.keys())]
        ]
        research = [
            {"id": k, "name": names.get("technologyname." + k, k)} for k in sorted(self.technologies)
        ]
        return dict(categories=categories, technologies=research, dlcEnabled=self.enabled)


def load(catalog, root, path, origin):
    if not path or root.get("type") != "OutpostModule":
        return None
    if origin == "project":
        file = asset_folder(path) / "Harbor.json"
        if file.is_file():
            return settings(None, json.loads(file.read_text(encoding="utf-8")))
    if origin == "local" and (path.parent / FILE).is_file():
        try:
            for node in ET.parse(path.parent / FILE).iter("PurchasableOutpostModule"):
                if node.get("modulefile") == "%ModDir%/" + path.name:
                    return _parse(node, _fields(node))
        except (ET.ParseError, KeyError, ValueError) as error:
            raise ValueError(f"无法读取港口设置 · {error}") from error
    data = catalog.harbor.modules.get(path.resolve())
    if data and not data["price"]:
        data = dict(data, price=int(root.get("price", 1000)))
    return data


def connectors(root):
    from edits import _get, _rect, links
    from scene import center, contains, gap_probes

    hulls = [_rect(_get(h, "rect")) for h in root.findall("Hull")]
    if not hulls:
        return []
    ignored, ports = set(), []
    for item in root.findall("Item"):
        door = item.find("Door")
        if door is not None and _get(door, "UseBetweenOutpostModules", "true").lower() == "false":
            ignored.update(links(item))
        if item.find("DockingPort") is not None:
            ports.append(center(_rect(_get(item, "rect"))))

    def inside(point):
        x, y = point
        return any(l < x < l + w and t - h < y < t for l, t, w, h in hulls)

    sides = set()
    for g in root.findall("Gap"):
        if int(_get(g, "ID", "0")) in ignored:
            continue
        rect = _rect(_get(g, "rect"))
        if any(contains(rect, pt) for pt in ports):
            continue
        horizontal = rect[2] < rect[3]
        before, after = map(inside, gap_probes(dict(rect=rect, horizontal=horizontal)))
        if before != after:
            sides.add(("Right" if before else "Left") if horizontal else ("Bottom" if before else "Top"))
    return [key for key in ("Right", "Left", "Top", "Bottom") if key in sides]


def issues(root, data, catalog, directions):
    if not data.get("enabled"):
        return []
    errors = []
    if root.find("Hull") is None:
        errors.append("请先画出舱室。")
    elif not directions:
        errors.append("请在舱室外侧留一个可连接其他模块的间隙。")
    if catalog.harbor.enabled:
        tech = data["requiredResearch"]
        if tech and tech not in catalog.harbor.technologies:
            errors.append(f"找不到前置科技 · {tech}")
        if data["materials"]:
            keys = set()
            for p in catalog.prefabs.values():
                if p["kind"] == "Item":
                    keys.add(p["identifier"])
                    keys.update(k.strip().lower() for k in p.get("tags", "").split(",") if k.strip())
            for m in data["materials"]:
                missing = [s for s in m["item"].split(",") if s not in keys]
                if missing:
                    errors.append("找不到建造材料 · " + ", ".join(missing))
    return errors


def configure(root, data, previous, directions):
    from edits import _get, _set

    category = data["category"]
    old = previous and previous["category"]
    flags = _get(root, "flags").lower()
    changing_default = old in CATEGORIES and old != category and flags == CATEGORIES[old][1].lower()
    if flags in ("", "none", "hallway") or changing_default:
        _set(root, "flags", CATEGORIES.get(category, CATEGORIES["basic"])[1])
    if _get(root, "allowedlocationtypes").lower() in ("", "any"):
        _set(root, "allowedlocationtypes", "BuddingOutpost,PlayerOutpost")
    if not _get(root, "allowattachto"):
        _set(root, "allowattachto", "any")
    _set(root, "GapPositions", ", ".join(directions) or "None")
    _set(root, "price", data["price"])


def identifier(name):
    return "substudio_" + hashlib.blake2s(name.casefold().encode(), digest_size=10).hexdigest()


def _xml(root):
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _definition(name, data):
    key = identifier(name)
    label = f"outpostmodule.{key}"
    definitions = ET.Element("PurchasableOutpostModules")
    module = ET.SubElement(
        definitions, "PurchasableOutpostModule",
        identifier=key, category=data["category"], modulefile=f"%ModDir%/{name}.sub",
        name=label, description=label + ".description", Sold="true",
        price=str(data["price"]), TimeStepsToBuild=str(data["timeStepsToBuild"]),
    )
    if data["maxCountPerCategory"] is not None:
        module.set("MaxCountPerCategory", str(data["maxCountPerCategory"]))
    if data["outpostSecondaryFaction"]:
        module.set("OutpostSecondaryFaction", data["outpostSecondaryFaction"])
    if data["disallowModulesAbove"]:
        module.set("DisallowModulesAbove", "true")
    for cost in data["materials"]:
        ET.SubElement(module, "ResourceCost", item=cost["item"], amount=str(cost["amount"]))
    if data["requiredResearch"]:
        ET.SubElement(module, "RequiredResearch", identifier=data["requiredResearch"])
    return _xml(definitions)


def documents(root, data):
    name = root.get("name")
    label = f"outpostmodule.{identifier(name)}"
    result = {FILE: _definition(name, data)}
    for file, language in TEXT.items():
        strings = ET.Element("infotexts", language=language)
        if language == "Simplified Chinese":
            strings.set("nowhitespace", "true")
            strings.set("translatedname", "中文(简体)")
        ET.SubElement(strings, label).text = name
        ET.SubElement(strings, label + ".description").text = root.get("description") or name
        result[file] = _xml(strings)
    return result


def register(manifest):
    manifest.insert(0, ET.Element("Dependency", steamappids=DLC, isoptional="false", order="Above"))
    for name in TEXT:
        ET.SubElement(manifest, "Text", file="%ModDir%/" + name)
    ET.SubElement(manifest, "PurchasableOutpostModules", file="%ModDir%/" + FILE)


def stamps(source):
    if not source:
        return {}
    return {name: file_stamp(source.parent / name) for name in ("filelist.xml", FILE, *TEXT)
            if (source.parent / name).is_file()}


def package_changes(source, root, data, prior, previous, manifest):
    folder = source.parent
    if not prior or prior != stamps(source):
        raise ValueError("本地 Mod 的港口配置已变化，请重新打开或另存为新 Mod。")
    name = root.get("name")
    entries = list(_children(manifest, "purchasableoutpostmodules"))
    if not entries and not any(n in prior for n in (FILE, *TEXT)):
        register(manifest)
        changes = documents(root, data)
        changes["filelist.xml"] = _xml(manifest)
        return changes
    if len(entries) != 1 or entries[0].get("file") != "%ModDir%/" + FILE or FILE not in prior:
        raise ValueError("这个 Mod 使用自定义港口配置，请另存为新 Mod。")
    cfg = ET.parse(folder / FILE).getroot()
    if len(cfg) != 1 or cfg[0].get("identifier") != identifier(name):
        raise ValueError("这个 Mod 包含其他港口配置，请另存为新 Mod。")
    changes = {}
    original = _parse(cfg[0], _fields(cfg[0]))
    if original != data:
        current = ET.canonicalize(from_file=folder / FILE, strip_text=True, with_comments=True)
        if current != ET.canonicalize(_definition(name, original), strip_text=True):
            raise ValueError("这个 Mod 使用自定义港口配置，请另存为新 Mod。")
        changes[FILE] = _definition(name, data)
    old_description = previous.get("description") or name
    description = root.get("description") or name
    if old_description == description:
        return changes
    for file in TEXT.keys() & prior.keys():
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
        try:
            strings = ET.parse(folder / file, parser=parser).getroot()
        except ET.ParseError as error:
            raise ValueError(f"无法读取港口文本 {file}，请修复文件或另存为新 Mod。") from error
        entry = strings.find(f"outpostmodule.{identifier(name)}.description")
        if entry is not None and len(entry) == 0 and entry.text == old_description:
            entry.text = description
            changes[file] = _xml(strings)
    return changes

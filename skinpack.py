from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass
from hashlib import blake2s
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageOps

from catalog import _MOD_DIR, _child, _csv, _fields, _merge, _prefab_nodes


@dataclass
class Skin:
    identifier: str
    base_key: str
    name: str
    png: bytes
    prefab: dict
    definition: ET.Element
    source_package: str
    xml: ET.Element


_FILES = {"Item": "Items.xml", "Structure": "Structures.xml"}
_SKIN_ID = re.compile("ss_[0-9a-f]{24}")


def _image(content: bytes, size: tuple[int, int] | None) -> tuple[bytes, tuple[int, int]]:
    try:
        with Image.open(BytesIO(content)) as source:
            if getattr(source, "is_animated", False):
                raise ValueError("请选择单帧静态贴图。")
            image = ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("无法读取贴图，请使用完整的 PNG、JPEG 或 WebP 图片。") from exc
    if size and image.size != size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    image.info.clear()
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue(), image.size


def _sprite(identifier, w, h):
    return dict(
        texture=identifier,
        src=[0, 0, w, h],
        origin=[0.5, 0.5],
        depth=0.45,
        flipX=False,
        flipY=False,
        color=[255, 255, 255, 255],
    )


def _texture(identifier, w, h):
    return dict(texture=f"%ModDir%/Skins/{identifier}.png", sourcerect=f"0,0,{w},{h}", compress="false")


def _decoration(identifier, name, w, h):
    sprite = _sprite(identifier, w, h)
    decl = ET.Element(
        "Structure",
        identifier=identifier,
        name=name,
        size=f"{w},{h}",
        category="Decorative",
        body="false",
        castshadow="false",
        allowattachitems="false",
        resizehorizontal="false",
        resizevertical="false",
        scale="1",
    )
    ET.SubElement(decl, "Sprite", _texture(identifier, w, h), depth=str(sprite["depth"]), origin="0.5,0.5")
    prefab = dict(
        kind="Structure",
        category="Decorative",
        subcategory="",
        description="",
        tags="",
        width=w,
        height=h,
        scale=1,
        depth=sprite["depth"],
        sprite=sprite,
        resizeX=False,
        resizeY=False,
        canFlipX=True,
        canFlipY=True,
        textureScale=[1, 1],
        color=[255, 255, 255, 255],
        iconColor=[255, 255, 255, 255],
        hasBody=False,
        platform=False,
    )
    return prefab, decl


def _replace(element, **attributes):
    existing = {key.lower(): key for key in element.attrib}
    for key, value in attributes.items():
        element.set(existing.get(key.lower(), key), value)


def _graphic(parent, tag, source, attributes):
    originals = [e for e in source if e.tag.lower() == tag.lower()]
    for _ in originals[:-1]:
        ET.SubElement(parent, tag)
    sprite = ET.SubElement(parent, tag, attributes)
    if originals:
        if "sheetindex" in _fields(originals[-1]):
            x, y, w, h = map(int, attributes["sourcerect"].split(","))
            _replace(sprite, sheetindex=f"{x // w},{y // h}", sheetelementsize=f"{w},{h}")
        if len(originals[-1]):
            ET.SubElement(sprite, "Clear")


def _paths(catalog, source_package, *, inherited):
    packages = {p["name"]: path for p, path in zip(catalog.packages, catalog.manifests)}
    aliases = {}
    if source_package in packages:
        manifest = ET.parse(packages[source_package]).getroot()
        for node in manifest:
            if node.tag.lower() != "dependency":
                continue
            a = _fields(node)
            for key in _csv(",".join(a.get(k, "") for k in ("ids", "names", "steamappids"))):
                target = catalog._directories.get(key)
                if target:
                    name = next((n for n, m in packages.items() if m.parent == target), None)
                    if name:
                        aliases[a.get("identifier", "").lower()] = name
                        break

    def resolve(match):
        token = match.group(1)
        if not token:
            if inherited and match.group() == "%ModDir%":
                return match.group()
            token = source_package
        return f"%ModDir:{aliases.get(token.lower(), token)}%"

    return lambda value: _MOD_DIR.sub(resolve, value)


def _patch_paths(element, convert):
    patch = ET.Element(element.tag)
    for key, value in element.attrib.items():
        if "%moddir" in value.lower() and (resolved := convert(value)) != value:
            patch.set(key, resolved)
    _patch_children(element, patch, convert)
    return patch if patch.attrib or len(patch) else None


def _patch_children(element, patch, convert, ignored=()):
    skipped = {}
    for child in element:
        tag = child.tag.lower()
        if tag in ignored:
            continue
        replacement = _patch_paths(child, convert)
        if replacement is None:
            skipped[tag] = skipped.get(tag, 0) + 1
            continue
        for _ in range(skipped.pop(tag, 0)):
            ET.SubElement(ET.SubElement(patch, child.tag), "ClearAll")
        patch.append(replacement)


def _extra_components(catalog, prefab):
    tags = set(_csv(prefab["tags"]))
    for kind, path, source in catalog.files:
        if kind.lower() != "itemextensions":
            continue
        for extension, _, _ in _prefab_nodes(ET.parse(path).getroot()):
            fields = _fields(extension)
            if prefab["identifier"] not in _csv(fields.get("items", fields.get("identifier", ""))):
                continue
            if not tags.isdisjoint(_csv(fields.get("tags", ""))):
                continue
            convert = _paths(catalog, source, inherited=False)
            for component in deepcopy(list(extension)):
                for node in component.iter():
                    for attr, value in node.attrib.items():
                        node.set(attr, convert(value))
                yield component


def _item(catalog, original, prefab, identifier, texture):
    fields = _fields(original)
    base = prefab["identifier"]
    variant = ET.Element(
        "Item",
        identifier=identifier,
        variantof=base,
        nameidentifier=fields.get("nameidentifier") or base,
        name=fields.get("name", ""),
        hideinmenus="true",
        hideineditors="true",
        allowasextracargo="false",
    )
    remove = ET.SubElement(variant, "ClearAll")
    for tag in (
        "BrokenSprite",
        "ContainedSprite",
        "DecorativeSprite",
        "InfectedSprite",
        "DamagedInfectedSprite",
        "Price",
        "Fabricate",
        "Fabricable",
        "FabricableItem",
        "PreferredContainer",
        "LevelCommonness",
    ):
        ET.SubElement(remove, tag)
    _graphic(variant, "Sprite", original, texture)
    _graphic(variant, "InventoryIcon", original, dict(texture, origin="0.5,0.5", size="1,1"))
    convert = _paths(catalog, prefab["package"], inherited=True)
    ignored = {e.tag.lower() for e in remove} | {"sprite", "inventoryicon"}
    _patch_children(original, variant, convert, ignored)
    wire = _child(original, "wire")
    if wire is not None and _child(original, "dockingport") is None:
        line = prefab.get("wire")
        depth = line["depth"] if line else 0.855
        w, h = prefab["sprite"]["src"][2:]
        height = min(h, line["src"][3] if line else 16)
        y = (h - height) // 2
        source = _child(wire, "wiresprite")
        if source is not None and "sheetindex" in _fields(source):
            y -= y % height
        attrs = dict(texture, depth=str(depth), sourcerect=f"0,{y},{w},{height}")
        _graphic(ET.SubElement(variant, wire.tag), "WireSprite", wire, attrs)
        prefab["wire"] = dict(prefab["sprite"], depth=depth, src=[0, y, w, height])
    variant.extend(_extra_components(catalog, prefab))
    prefab["variantOf"] = base
    return variant


def _structure(catalog, original, prefab, identifier, texture, source_package):
    declaration = deepcopy(original)
    fields = _fields(declaration)
    _replace(
        declaration,
        identifier=identifier,
        nameidentifier=fields.get("nameidentifier") or prefab["identifier"],
        hideinmenus="true",
        hideineditors="true",
    )
    sprites = [e for e in declaration if e.tag.lower() == "sprite"]
    convert = _paths(catalog, source_package, inherited=False)
    for node in list(declaration):
        tag = node.tag.lower()
        if tag == "decorativesprite" or node in sprites[:-1]:
            declaration.remove(node)
        elif tag in ("sprite", "backgroundsprite"):
            node[:] = []
            for k in list(node.attrib):
                if k.lower() in ("sheetindex", "sheetelementsize"):
                    del node.attrib[k]
            _replace(node, **texture)
        else:
            for child in node.iter():
                for key, value in child.attrib.items():
                    if "%moddir" in value.lower():
                        child.set(key, convert(value))
    if bg := prefab.get("background"):
        bg.update(texture=identifier, src=prefab["sprite"]["src"].copy())
    return declaration


def _make(catalog, base_key, content, name, saved_id=None):
    base = catalog.prefabs.get(base_key) if base_key else None
    if base_key and base is None:
        raise ValueError(f"找不到贴图对应的预制件 {base_key}，请先启用原内容包。")
    if not isinstance(name, str) or re.search(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", name):
        raise ValueError("贴图名称中不能包含控制字符。")
    name = name.strip() or (base["name"] if base else "自定义贴图")
    size = None
    if base:
        sprite = base.get("sprite")
        if not sprite or min(sprite["src"][2:]) < 1:
            raise ValueError(f"{base['name']} 没有可替换的主贴图尺寸。")
        size = tuple(sprite["src"][2:])
    png, (w, h) = _image(content, size)
    if saved_id:
        identifier = saved_id
    else:
        digest = blake2s(digest_size=12)
        digest.update(f"{base_key}\0{name}\0".encode("utf-8"))
        digest.update(png)
        identifier = "ss_" + digest.hexdigest()
    source_package = base["package"] if base else ""
    if base:
        prefab = deepcopy(base)
        original = catalog.definitions[base_key]
        prefab["sprite"].update(texture=identifier, src=[0, 0, w, h])
        for key in ("broken", "containedSprites", "attachedSprite", "previewAttached", "decorations"):
            prefab.pop(key, None)
        texture = _texture(identifier, w, h)
        if prefab["kind"] == "Item":
            xml = _item(catalog, original, prefab, identifier, texture)
            definition = deepcopy(original)
            _merge(definition, xml)
        else:
            xml = _structure(catalog, original, prefab, identifier, texture, source_package)
            definition = deepcopy(xml)
    else:
        prefab, xml = _decoration(identifier, name, w, h)
        definition = deepcopy(xml)
    prefab.update(
        key=identifier,
        identifier=identifier,
        name=name,
        package="",
        isOverride=False,
        skinBase=base_key,
        custom=True,
        hidden=bool(base_key),
        icon=_sprite(identifier, w, h),
    )
    return Skin(identifier, base_key, name, png, prefab, definition, source_package, xml)


def build(catalog, base_key: str, png: bytes, name: str = "") -> Skin:
    key = base_key.lower().strip()
    base = catalog.prefabs.get(key)
    if base and base.get("custom"):
        key = base["skinBase"]
    return _make(catalog, key, png, name)


def rebuild(catalog, skin: Skin) -> Skin:
    return _make(catalog, skin.base_key, skin.png, skin.name, skin.identifier)


def write_pack(directory: Path, skins: list[Skin]) -> list[tuple[str, str]]:
    if not skins:
        return []
    folder = Path(directory) / "Skins"
    folder.mkdir(parents=True, exist_ok=True)
    documents = {}
    records = []
    for skin in {s.identifier: s for s in skins}.values():
        kind = skin.prefab["kind"]
        if kind not in documents:
            documents[kind] = ET.Element("Items" if kind == "Item" else "Structures")
        documents[kind].append(skin.xml)
        (folder / f"{skin.identifier}.png").write_bytes(skin.png)
        records.append(dict(identifier=skin.identifier, base=skin.base_key, name=skin.name))
    entries = []
    for kind, filename in _FILES.items():
        if kind in documents:
            ET.ElementTree(documents[kind]).write(folder / filename, "utf-8", xml_declaration=True)
            entries.append((kind, f"%ModDir%/Skins/{filename}"))
    (folder / "index.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return entries


def read_index(directory: Path) -> list[dict]:
    index = Path(directory) / "Skins/index.json"
    if not index.is_file():
        return []
    records = json.loads(index.read_text(encoding="utf-8-sig"))
    for record in records:
        identifier = record["identifier"]
        if not _SKIN_ID.fullmatch(identifier):
            raise ValueError(f"无效的自定义贴图标识符 {identifier}")
    return records


def project_files(directory: Path):
    folder = directory / "Skins"
    identifiers = {record["identifier"] for record in read_index(directory)}
    yield "index.json"
    for identifier in identifiers:
        yield identifier + ".png"
    for filename in _FILES.values():
        path = folder / filename
        if not path.is_file():
            continue
        try:
            declarations = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        if len(declarations) and all(node.get("identifier") in identifiers for node in declarations):
            yield filename


def check_local_artwork(game: Path, directory: Path, skins: list[Skin]):
    for skin in skins:
        if not (directory / "Skins" / (skin.identifier + ".png")).is_file():
            raise ValueError("新增了自定义贴图。请以新名称导出完整 Mod，避免覆盖原包的资源清单。")
    try:
        manifest = ET.parse(directory / "filelist.xml").getroot()

        def local_directory(match):
            token = match.group(1)
            if not token or token.lower() == manifest.get("name", "").lower():
                return str(directory)
            return match.group()

        kinds = {kind.lower() for kind in _FILES}
        entries = {
            (node.tag.lower(), (game / _MOD_DIR.sub(local_directory, node.get("file"))).resolve())
            for node in manifest.iter()
            if node.get("file") and node.tag.lower() in kinds
        }
        for kind, filename in _FILES.items():
            required = {skin.identifier for skin in skins if skin.prefab["kind"] == kind}
            if not required:
                continue
            path = directory / "Skins" / filename
            if (kind.lower(), path.resolve()) not in entries:
                raise ValueError(f"本地 Mod 未声明贴图定义 {filename}，请导出完整 Mod。")
            declared = ET.parse(path).getroot()
            if not required.issubset(node.get("identifier") for node in declared):
                raise ValueError(f"本地 Mod 的贴图定义 {filename} 不完整，请导出完整 Mod。")
    except (OSError, ET.ParseError) as exc:
        raise ValueError(f"本地 Mod 的资源清单或贴图定义无法读取，请导出完整 Mod。{exc}") from exc


def read_pack(directory: Path, catalog, identifiers=None) -> list[Skin]:
    folder = Path(directory) / "Skins"
    result = []
    for record in read_index(directory):
        identifier = record["identifier"]
        if identifiers is not None and identifier not in identifiers:
            continue
        data = (folder / f"{identifier}.png").read_bytes()
        result.append(_make(catalog, record["base"], data, record["name"], identifier))
    return result

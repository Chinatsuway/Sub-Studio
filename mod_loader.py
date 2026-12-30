from __future__ import annotations

import codecs
import os
import re
import xml.etree.ElementTree as ET
from hashlib import blake2s
from pathlib import Path
from xml.parsers import expat

from blueprint import atomic_save


def package_key(path: Path) -> str:
    return blake2s(os.path.abspath(path).casefold().encode(), digest_size=12).hexdigest()


def _fields(node):
    return {key.lower(): value.strip() for key, value in node.attrib.items()}


def _children(node, name):
    if node is not None:
        yield from (n for n in node if isinstance(n.tag, str) and n.tag.lower() == name)


def _replace_list(raw: bytes, regular: ET.Element, rows: list[ET.Element]) -> bytes:
    parser = expat.ParserCreate()
    stack = []
    positions = []
    target = ["config", "contentpackages", "regularpackages"]

    def start(tag, attrs):
        stack.append(tag.lower())
        if stack == target:
            positions.append(parser.CurrentByteIndex)

    def end(tag):
        if stack == target:
            positions.append(parser.CurrentByteIndex)
        stack.pop()

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(raw, True)
    if len(positions) != 2:
        raise ValueError("无法确定唯一的 Mod 列表，未写入游戏配置。")
    begin, end = positions
    encoding = "utf-8"
    if raw.startswith(codecs.BOM_UTF16_LE):
        encoding = "utf-16-le"
    elif raw.startswith(codecs.BOM_UTF16_BE):
        encoding = "utf-16-be"
    before = raw[:begin].decode(encoding)
    newline = "\r\n" if "\r\n".encode(encoding) in raw else "\n"
    indent = re.search(r"[ \t]*$", before).group()
    opening = re.match(r"""<(?:[^'">]|'[^']*'|"[^"]*")*>""", raw[begin:end].decode(encoding)).group()
    closing = ""
    if opening.endswith("/>"):
        opening = opening[:-2].rstrip() + ">"
        closing = f"</{regular.tag}>"
    pad = indent + "  "
    body = []
    for element in rows:
        element.tail = None
        body.append(newline + pad + ET.tostring(element, encoding="unicode"))
    replacement = opening + "".join(body) + newline + indent + closing
    data = raw[:begin] + replacement.encode(encoding) + raw[end:]
    ET.fromstring(data)
    return data


class ModList:

    def __init__(self, game: Path, workshop: Path | None = None):
        self.game = Path(game).resolve()
        self.config = self.game / "config_player.xml"
        self._raw = self.config.read_bytes() if self.config.is_file() else None
        root = None
        if self._raw is not None:
            try:
                root = ET.fromstring(
                    self._raw, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
                )
            except (ET.ParseError, LookupError, ValueError) as exc:
                raise ValueError(f"无法读取游戏配置 config_player.xml，{exc}") from exc
        config = _fields(root) if root is not None else {}
        self.auto_order = config.get("autoordermodlist", "").lower() == "true"
        self.language = config.get("language", "simplified chinese").lower()
        groups = list(_children(root, "contentpackages"))
        packages = groups[0] if groups else None
        core = next(_children(packages, "corepackage"), None)
        core_attrs = _fields(core) if core is not None else {}
        self.core = self.game / (core_attrs.get("path") or "Content/ContentPackages/Vanilla.xml")
        regular = list(_children(packages, "regularpackages"))
        self._regular = regular[0] if regular else None
        self.can_write = len(groups) == len(regular) == 1 and root.tag.lower() == "config"
        self.enabled: list[str] = []
        self._entries: dict[str, dict] = {}
        self._paths: dict[str, Path] = {}
        self._original = {}
        self._digest = blake2s(self._raw or b"")
        self._names = {}
        self._cores = {package_key(self.core)}
        if workshop is None:
            workshop = (
                Path(os.environ["LOCALAPPDATA"])
                / "Daedalic Entertainment GmbH/Barotrauma/WorkshopMods/Installed"
            )
        self._locations = (
            (self.game / "LocalMods", "local"),
            (Path(workshop).absolute(), "workshop"),
            (self.game / "DLC", "other"),
        )
        for folder, source in self._locations:
            for path in sorted(folder.glob("*/filelist.xml")):
                self._read(path, source)
        self._trailing = []
        if self._regular is not None:
            for element in self._regular:
                if element.tag is ET.Comment:
                    self._trailing.append(element)
                    continue
                if element.tag.lower() != "package":
                    self.can_write = False
                    continue
                self._include(element)
        self.token = self._digest.hexdigest()
        self.items = list(self._entries.values())

    def _read(self, path: Path, source: str):
        key = package_key(path)
        if key in self._entries or key in self._cores:
            return
        attrs, error = {}, ""
        self._digest.update(key.encode())
        try:
            data = path.read_bytes()
            self._digest.update(data)
            node = ET.fromstring(data)
            if node.tag.lower() != "contentpackage":
                raise ValueError("缺少 contentpackage 根元素")
            attrs = _fields(node)
        except FileNotFoundError:
            error = "找不到文件"
        except (ET.ParseError, OSError, LookupError, ValueError) as exc:
            error = f"内容包无法读取，{exc}"
        if attrs.get("corepackage", "").lower() in ("true", "1"):
            self._cores.add(key)
            return
        names = [
            n.strip() for n in [attrs.get("name", ""), *attrs.get("altnames", "").split(",")] if n.strip()
        ]
        if not names and not error:
            error = "内容包缺少名称"
        if not error:
            for name in names:
                self._names.setdefault(name.casefold(), key)
        self._paths[key] = path
        display = (
            path.relative_to(self.game) if source != "workshop" and path.is_relative_to(self.game) else path
        )
        self._entries[key] = dict(
            key=key,
            name=names[0] if names else path.parent.name,
            version=attrs.get("modversion", ""),
            workshopId=attrs.get("steamworkshopid", ""),
            source=source,
            error=error,
            path=display.as_posix(),
        )

    def _include(self, element):
        attrs = _fields(element)
        name = attrs.get("name", "")
        path = self.game / attrs["path"] if attrs.get("path") else None
        key = package_key(path) if path else None
        if key not in self._entries:
            key = self._names.get(name.casefold(), key)
        if key is None or key in self._cores or key in self._original:
            self.can_write = False
            return
        if key not in self._entries:
            source = next((s for folder, s in self._locations if path.is_relative_to(folder)), "other")
            self._read(path, source)
            if key in self._cores:
                self.can_write = False
                return
        if self._entries[key]["error"]:
            if self._trailing:
                name = self._trailing[-1].text or name
            if name:
                self._entries[key]["name"] = name
        self.enabled.append(key)
        self._original[key] = self._trailing + [element]
        self._trailing = []

    def paths(self, keys: list[str]) -> list[Path]:
        if not isinstance(keys, list) or any(not isinstance(k, str) or k not in self._entries for k in keys):
            raise ValueError("所选 Mod 不在当前列表中，请重新读取。")
        if len(set(keys)) != len(keys):
            raise ValueError("同一个 Mod 不能重复加载。")
        for key in keys:
            entry = self._entries[key]
            if entry["error"] and key not in self._original:
                raise ValueError(f"无法启用 {entry['name']}，{entry['error']}。")
        return [self._paths[k] for k in keys]

    def write(self, keys: list[str]) -> None:
        self.paths(keys)
        if self._raw is None:
            raise ValueError("找不到 config_player.xml，请先启动一次游戏并保存设置。")
        if not self.can_write:
            raise ValueError("游戏配置中的 Mod 列表无法安全更新，请先在游戏中保存一次设置。")
        rows = []
        for key in keys:
            if key in self._original:
                rows.extend(self._original[key])
            else:
                entry = self._entries[key]
                rows.append(ET.Comment(re.sub(r"-(?=-|$)", "‐", entry["name"])))
                rows.append(ET.Element("package", path=entry["path"]))
        rows.extend(self._trailing)
        updated = _replace_list(self._raw, self._regular, rows) if keys != self.enabled else self._raw
        if not self.config.is_file() or self.config.read_bytes() != self._raw:
            raise ValueError("游戏配置已在外部更改，请重新读取后再应用。")
        if updated != self._raw:
            atomic_save(self.config, updated, replace=True)

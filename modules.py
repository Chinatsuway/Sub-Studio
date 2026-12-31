"""命名电路模块库：把选中的一组设备与内部接线保存为可复用的 XML 模块文件。"""

from __future__ import annotations

import math
import os
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import edits
from blueprint import atomic_save, validate_name

FORMAT_VERSION = "1"
EXTENSION = ".xml"
LIMIT = 64 * 1024 * 1024


def default_root() -> Path:
    if override := os.environ.get("SUBSTUDIO_MODULES"):
        return Path(override)
    return Path(os.environ["LOCALAPPDATA"]) / "SubStudio/Modules"


def capture(root: ET.Element, catalog, ids: list[int]) -> edits.Clipboard:
    """冻结选区：复用跨蓝图复制的对象展开、内部接线收集和引用重映射。"""
    return edits.copy_selection(root, catalog, ids)


def _is_wire(element: ET.Element) -> bool:
    return any(isinstance(child.tag, str) and child.tag.lower() == "wire" for child in element)


def parse_module(data: bytes, *, filename: str | None = None) -> Module:
    """解析并校验模块 XML。拒绝 DTD 和实体声明，不执行任何外部引用。"""
    if len(data) > LIMIT:
        raise ValueError("模块文件超过大小限制。")
    upper = data.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("模块文件不应包含 DTD 或实体声明。")
    try:
        root = ET.fromstring(
            data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
        )
    except ET.ParseError as error:
        raise ValueError(f"无法解析模块 XML · {error}") from error
    if root.tag != "CircuitModule":
        raise ValueError("模块文件应以 CircuitModule 为根元素。")
    version = root.get("version")
    if version != FORMAT_VERSION:
        raise ValueError(f"不支持的模块格式版本：{version or '缺失'}。")
    name = validate_name(root.get("name", ""))
    if filename is not None and name != filename:
        raise ValueError("模块文件损坏：内部名称与文件名不一致。")
    created = (root.get("created") or "").strip()
    if not created:
        raise ValueError("模块文件缺少创建时间 created。")
    try:
        datetime.fromisoformat(created)
    except ValueError:
        raise ValueError("模块文件的创建时间 created 无效。") from None
    description = root.get("description", "")
    source = root.get("source", "")

    anchor_node = root.find("Anchor")
    if anchor_node is None:
        raise ValueError("模块文件缺少锚点 Anchor。")
    try:
        anchor = (float(anchor_node.get("x", "")), float(anchor_node.get("y", "")))
    except ValueError:
        raise ValueError("模块锚点坐标无效。") from None
    if not all(math.isfinite(value) for value in anchor):
        raise ValueError("模块锚点坐标无效。")

    packages_node = root.find("Packages")
    if packages_node is None:
        raise ValueError("模块文件缺少内容包列表 Packages。")
    packages = []
    for child in packages_node:
        if not isinstance(child.tag, str):
            continue
        if child.tag != "Package":
            raise ValueError(f"内容包列表包含未知元素 {child.tag}。")
        if package := (child.text or "").strip():
            packages.append(package)

    selected_node = root.find("Selected")
    if selected_node is None:
        raise ValueError("模块文件缺少选中对象列表 Selected。")
    raw = (selected_node.text or "").strip()
    if not raw:
        raise ValueError("模块文件没有记录选中的根对象。")
    try:
        selected = tuple(int(token) for token in raw.replace(" ", "").split(","))
    except ValueError:
        raise ValueError("模块文件的选中对象列表无效。") from None
    if any(n <= 0 for n in selected) or len(set(selected)) != len(selected):
        raise ValueError("模块文件的选中对象列表无效。")

    entities_node = root.find("Entities")
    if entities_node is None:
        raise ValueError("模块文件缺少实体列表 Entities。")
    entities: dict[int, ET.Element] = {}
    for node in entities_node:
        if not isinstance(node.tag, str):
            continue
        raw_id = edits._get(node, "ID")
        try:
            n = int(raw_id)
        except (TypeError, ValueError):
            raise ValueError(f"模块文件中的 {node.tag} 缺少有效的 ID。") from None
        if n <= 0 or n in entities:
            raise ValueError(f"模块文件中的实体 ID 无效或重复：{raw_id}。")
        entities[n] = node
    if not entities:
        raise ValueError("模块文件不包含任何实体。")
    if any(n not in entities for n in selected):
        raise ValueError("模块文件记录的选中对象不在实体列表中。")

    return Module(
        name=name,
        description=description,
        created=created,
        source=source,
        anchor=anchor,
        packages=tuple(dict.fromkeys(packages)),
        selected=selected,
        entities=entities,
    )


def render_module(name: str, clip: edits.Clipboard, *, description: str, source: str, created: str) -> bytes:
    if len(clip.anchor) != 2 or not all(
        isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        for value in clip.anchor
    ):
        raise ValueError("模块锚点需要两个有限数字。")
    root = ET.Element(
        "CircuitModule",
        version=FORMAT_VERSION,
        name=name,
        description=description,
        created=created,
        source=source,
    )
    ET.SubElement(root, "Anchor", x=str(clip.anchor[0]), y=str(clip.anchor[1]))
    packages = ET.SubElement(root, "Packages")
    for package in clip.packages:
        ET.SubElement(packages, "Package").text = package
    ET.SubElement(root, "Selected").text = ", ".join(str(n) for n in clip.selected)
    entities = ET.SubElement(root, "Entities")
    for element in clip.entities.values():
        entities.append(deepcopy(element))
    ET.indent(root, space="  ")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if len(data) > LIMIT:
        raise ValueError("模块文件超过大小限制。")
    return data


@dataclass(frozen=True)
class Module:
    name: str
    description: str
    created: str
    source: str
    anchor: tuple[float, float]
    packages: tuple[str, ...]
    selected: tuple[int, ...]
    entities: dict[int, ET.Element]

    @property
    def wires(self) -> int:
        return sum(1 for element in self.entities.values() if _is_wire(element))

    def info(self) -> dict:
        return dict(
            name=self.name,
            description=self.description,
            created=self.created,
            source=self.source,
            anchor=list(self.anchor),
            packages=list(self.packages),
            selected=list(self.selected),
            count=len(self.selected),
            total=len(self.entities),
            wires=self.wires,
        )

    def clipboard(self) -> edits.Clipboard:
        return edits.Clipboard(
            entities={n: deepcopy(element) for n, element in self.entities.items()},
            selected=list(self.selected),
            anchor=list(self.anchor),
            external_wires=[],
            packages=self.packages,
        )


class ModuleLibrary:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root) if root is not None else default_root()

    def _locate(self, name) -> Path:
        name = validate_name(name)
        path = self._find(name)
        if path is None:
            raise ValueError(f"找不到名为「{name}」的模块。")
        return path

    def _find(self, name: str) -> Path | None:
        target = name.casefold()
        if not self.root.is_dir():
            return None
        for path in sorted(self.root.glob(f"*{EXTENSION}"), key=lambda p: p.name.casefold()):
            if path.stem.casefold() == target:
                return path
        return None

    def _read(self, path: Path) -> Module:
        try:
            if path.stat().st_size > LIMIT:
                raise ValueError("模块文件超过大小限制。")
            data = path.read_bytes()
        except OSError as error:
            raise ValueError(f"无法读取模块文件 {path.name} · {error}") from error
        return parse_module(data, filename=path.stem)

    def save(
        self,
        name: str,
        clip: edits.Clipboard,
        *,
        description: str = "",
        source: str = "",
    ) -> dict:
        name = validate_name(name)
        if not isinstance(description, str):
            raise ValueError("模块说明应为字符串。")
        if not isinstance(source, str):
            raise ValueError("来源蓝图名称应为字符串。")
        if not clip.entities or not clip.selected:
            raise ValueError("没有可保存为模块的对象。")
        if any(n not in clip.entities for n in clip.selected):
            raise ValueError("选中的对象不在选区快照中。")
        if self._find(name) is not None:
            raise ValueError(f"已有同名模块「{name}」，请换一个名称或先删除。")
        created = datetime.now().astimezone().isoformat(timespec="seconds")
        data = render_module(name, clip, description=description, source=source, created=created)
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"{name}{EXTENSION}"
        try:
            atomic_save(path, data)
        except FileExistsError:
            raise ValueError(f"已有同名模块「{name}」，请换一个名称或先删除。") from None
        return self.load(name).info()

    def scan(self) -> tuple[list[dict], list[str]]:
        rows: list[dict] = []
        warnings: list[str] = []
        if not self.root.is_dir():
            return rows, warnings
        for path in sorted(self.root.glob(f"*{EXTENSION}"), key=lambda p: p.name.casefold()):
            try:
                rows.append(self._read(path).info())
            except (ValueError, OSError) as exc:
                warnings.append(f"{path.name} · {exc}")
        rows.sort(key=lambda row: row["name"].casefold())
        return rows, warnings

    def load(self, name: str) -> Module:
        return self._read(self._locate(name))

    def get(self, name: str) -> dict:
        return self.load(name).info()

    def delete(self, name: str) -> str:
        path = self._locate(name)
        path.unlink()
        return path.stem

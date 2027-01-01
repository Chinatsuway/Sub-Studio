import re
import xml.etree.ElementTree as ET
from typing import NamedTuple

from edits import (
    _check_connection, _child, _children, _circuit_locked, _csv, _get, _integer, _number,
    _require_wire_slot, _set, _slots, _write_slots, describe,
)


def _pair(value):
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError("需要两个坐标值")
    return [_number(v, "坐标") for v in value]


def _vector(node, key, default):
    try:
        return _pair(_get(node, key, default))
    except ValueError:
        return default


def _position(op):
    return _csv(max(-4096, min(4096, v)) for v in _pair(op["position"]))


def _text(value, limit):
    if not isinstance(value, str) or len(value.encode("utf-16-le")) > limit * 2:
        raise ValueError(f"文本最多 {limit} 个字符")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
        raise ValueError("文本含有无效字符")
    return value


def _backing(node, containers):
    raw = _get(node, "backingitemid")
    if not raw or not containers:
        return None
    slots = containers[int(node.tag.lower() == "wire" and len(containers) > 1)]["slots"]
    try:
        slot, index = map(int, raw.split(","))
        if slot >= 0 and index >= 0:
            return slots[slot][index]
    except (ValueError, IndexError):
        return None


def read(scene, item):
    element = scene.elements[item["id"]]
    box = _child(element, "circuitbox")
    containers = item["containers"]
    modules, entries, wires, notes = {}, [], [], []
    texts = scene.catalog.texts
    labels = {
        _get(label, "name"): _get(label, "value")
        for bank in _children(box, "inputnode", "outputnode")
        for label in _children(bank, "connectionlabeloverride")
        if _get(label, "value")
    }
    if labels:
        item["pins"] = [
            dict(pin, customLabel=value, label=texts.get(value.lower(), value))
            if (value := labels.get(pin["name"])) else pin
            for pin in item["pins"]
        ]
    for node in _children(box, "component"):
        local = _get(node, "id")
        n = modules[local] = _backing(node, containers)
        e = scene.entities.get(n, {})
        entries.append(dict(local=local, id=n, name=e.get("name"), position=_vector(node, "position", [0, 0]),
                            title=texts.get("circuitboxnode." + e.get("identifier", ""), e.get("name"))))
    for wire in _children(box, "wire"):
        entry = dict(local=_get(wire, "id"), wire=_backing(wire, containers), prefab=_get(wire, "prefab"))
        for side in ("from", "to"):
            node = _child(wire, side)
            if node is not None:
                target = _get(node, "target")
                entry[side] = [modules.get(target) if target else item["id"], _get(node, "name")]
        wires.append(entry)
    for node in _children(box, "label"):
        header, body = _get(node, "header"), _get(node, "body")
        notes.append(dict(id=_get(node, "id"), color=_get(node, "color", "#ffffff"),
                          position=_vector(node, "position", [0, 0]), size=_vector(node, "size", [300, 120]),
                          header=header, body=body, title=texts.get(header.lower(), header),
                          text=texts.get(body.lower(), body)))
    return dict(
        locked=_circuit_locked(element, scene.catalog),
        input=_vector(_child(box, "inputnode"), "pos", [-512, 0]),
        output=_vector(_child(box, "outputnode"), "pos", [512, 0]),
        labels=labels,
        components=entries, wires=wires, notes=notes,
    )


class _Terminal(NamedTuple):
    owner: int
    index: int
    pin: dict
    target: str

    @property
    def output(self):
        return self.pin["direction"] == ("output" if self.target else "input")


class Circuit:
    def __init__(self, batch, box_id):
        self.batch = batch
        self.id = batch._resolve(box_id)
        self.item = batch._writable(self.id)
        self.box = _child(self.item, "circuitbox")
        if self.box is None:
            raise ValueError(f"#{self.id} 没有电路盒")
        if _circuit_locked(self.item, batch.catalog):
            raise ValueError(f"电路盒 #{self.id} 已锁定")
        self.containers = describe(self.item, batch.catalog)["containers"]
        self.components = {_backing(node, self.containers): node for node in _children(self.box, "component")}

    def edit(self, op):
        action = op["action"]
        actions = {
            "add": self.add, "move": self.move, "remove": self.remove,
            "connect": self.connect, "disconnect": self.disconnect,
            "rename": self.rename, "label": self.label, "remove_label": self.remove_label,
        }
        if not isinstance(action, str) or action not in actions:
            raise ValueError("未知的电路盒操作")
        self.batch.changed.add(self.id)
        return actions[action](op)

    def _next(self, kind):
        ids = {_get(node, "id") for node in _children(self.box, kind)}
        return next(str(i) for i in range(len(ids) + 1) if str(i) not in ids)

    def _local(self, kind, value):
        key = str(_integer(value, "盒内编号"))
        for node in _children(self.box, kind):
            if _get(node, "id") == key:
                return node
        raise ValueError(f"电路盒 #{self.id} 找不到 {kind} {key}")

    def _component(self, value):
        n = self.batch._resolve(value)
        if n not in self.components:
            raise ValueError(f"#{n} 不是电路盒 #{self.id} 的元件")
        return self.components[n]

    def _bank(self, direction):
        node = _child(self.box, direction + "node")
        if node is None:
            node = ET.Element(direction.title() + "Node", pos="-512,0" if direction == "input" else "512,0")
            self.box.insert(0, node)
        return node

    def _store(self, identifier, wire=False):
        if not self.containers:
            raise ValueError("电路盒缺少容器")
        index = int(wire and len(self.containers) > 1)
        slots = self.containers[index]["slots"]
        last_error = None
        for i in sorted(range(len(slots)), key=lambda k: not slots[k]):
            stack = slots[i]
            if stack and _get(self.batch.entities.get(stack[0]), "identifier").lower() != identifier:
                continue
            try:
                place = self.batch._slot(dict(container=self.id, index=index, slot=i, identifier=identifier), in_box=True)
            except ValueError as exc:
                last_error = exc
                continue
            if not place["remaining"]:
                continue
            n = self.batch.add(dict(identifier=identifier, kind="Item"))
            self.batch._put(place, [n])
            self.batch.circuit_owners[n] = self.id
            return n, f"{i},{len(stack)}"
        if last_error:
            raise last_error
        raise ValueError("电路盒没有空余的电线槽位" if wire else "电路盒没有空余的元件槽位")

    def add(self, op):
        key = op["identifier"]
        prefab = self.batch.catalog.prefabs.get(key.lower()) if isinstance(key, str) else None
        if not prefab or "circuitboxcomponent" not in prefab["tags"].lower().split(","):
            raise ValueError(f"{key} 不能放进电路盒")
        position = _position(op)
        n, address = self._store(prefab["identifier"])
        resource = "fpgacircuit" if "fpgacircuit" in self.batch.catalog.prefabs else prefab["identifier"]
        node = ET.Element("Component", id=self._next("component"), position=position,
                          backingitemid=address, usedresource=resource)
        index = next((i for i, part in enumerate(self.box) if part.tag.lower() in ("wire", "label")), len(self.box))
        self.box.insert(index, node)
        return n

    def move(self, op):
        target = op["component"]
        bank = target in ("input", "output")
        node = self._bank(target) if bank else self._component(target)
        _set(node, "pos" if bank else "position", _position(op))

    def _pin(self, address):
        n, index, pin = self.batch._pin(address, require_space=False)
        target = "" if n == self.id else _get(self._component(n), "id")
        return _Terminal(n, index, pin, target)

    def connect(self, op):
        start, end = self._pin(op["from"]), self._pin(op["to"])
        if start.output == end.output:
            raise ValueError("请选择一个输出端和一个输入端")
        if end.output:
            start, end = end, start
        internal = start.owner != self.id and end.owner != self.id
        if internal:
            if start.owner == end.owner:
                raise ValueError("不能连接同一个元件的两个端口")
            _require_wire_slot(start.owner, start.pin)
            _require_wire_slot(end.owner, end.pin)
            _check_connection(start.pin, end.pin)
        for wire in _children(self.box, "wire"):
            if all(
                _get(node, "target") == terminal.target and _get(node, "name") == terminal.pin["name"]
                for node, terminal in ((_child(wire, "from"), start), (_child(wire, "to"), end))
            ):
                raise ValueError("这两个端口已连接")
        key = op.get("wire", "wire")
        prefab = self.batch.catalog.prefabs.get(key.lower()) if isinstance(key, str) else None
        if not prefab or not prefab.get("wire") or "wire" not in prefab["tags"].lower().split(","):
            raise ValueError(f"{key} 不是可用的电线")
        key = prefab["identifier"]
        address = ""
        if internal:
            n, address = self._store(key, wire=True)
            for i, port in enumerate((start, end)):
                ET.SubElement(self.batch._saved_pin(port.owner, port.index), "link", w=str(n), i=str(i))
                self.batch.changed.add(port.owner)
        node = ET.SubElement(self.box, "Wire", id=self._next("wire"), backingitemid=address, prefab=key)
        for side, port in (("From", start), ("To", end)):
            ET.SubElement(node, side, name=port.pin["name"], target=port.target)

    def _delete(self, entries):
        targets = set()
        for element in entries:
            if _get(element, "backingitemid"):
                n = _backing(element, self.containers)
                if n not in self.batch.entities:
                    raise ValueError("电路盒中的槽位与物品不匹配")
                targets.add(n)
            self.box.remove(element)
        if not targets:
            return
        addresses = {}
        for container in _children(self.item, "itemcontainer"):
            slots = _slots(container)
            for i, stack in enumerate(slots):
                stack[:] = [n for n in stack if n not in targets]
                for j, n in enumerate(stack):
                    addresses[n] = f"{i},{j}"
            _write_slots(container, slots)
        for element in _children(self.box, "component", "wire"):
            n = _backing(element, self.containers)
            if n in targets:
                raise ValueError("多个元件或电线引用了同一物品")
            if n in addresses:
                _set(element, "backingitemid", addresses[n])
        self.batch.remove(dict(ids=sorted(targets)))

    def disconnect(self, op):
        self._delete([self._local("wire", op["local"])])

    def remove(self, op):
        component = self._component(op["component"])
        local = _get(component, "id")
        wires = [wire for wire in _children(self.box, "wire")
                 if any(_get(end, "target") == local for end in _children(wire, "from", "to"))]
        self._delete([component, *wires])

    def rename(self, op):
        _, _, pin = self.batch._pin([self.id, op["pin"]], require_space=False)
        bank = self._bank(pin["direction"])
        value = _text(op["value"], 32).strip()
        for node in _children(bank, "connectionlabeloverride"):
            if _get(node, "name") == pin["name"]:
                bank.remove(node)
        if value:
            ET.SubElement(bank, "ConnectionLabelOverride", name=pin["name"], value=value)

    def label(self, op):
        if "local" in op:
            node = self._local("label", op["local"])
        else:
            node = ET.SubElement(self.box, "Label", id=self._next("label"), position=_position(op),
                                 size="300,120", header="", body="", color="#ffc200")
        for field in ("header", "body"):
            if field in op:
                _set(node, field, _text(op[field], 255))
        if "color" in op:
            if not isinstance(op["color"], str) or not re.fullmatch(r"#[\da-fA-F]{6}", op["color"]):
                raise ValueError("标签颜色应为 #RRGGBB")
            _set(node, "color", op["color"])
        if "size" in op:
            w, h = _pair(op["size"])
            _set(node, "size", _csv((max(128, w), max(8, h))))
        if "position" in op:
            _set(node, "position", _position(op))

    def remove_label(self, op):
        self.box.remove(self._local("label", op["local"]))

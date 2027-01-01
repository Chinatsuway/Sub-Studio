from functools import lru_cache
from hashlib import blake2s
from io import BytesIO
from threading import RLock

from PIL import Image, ImageOps

STYLE_NAMES = set(
    """
    GUIFrame InnerFrameDark InnerFrameRed ItemUI GUIButtonSmall GUIButtonToggleLeft GUIButtonToggleRight
    ListBoxElement GUITextBox TextBoxIcon GUIRadioButton GUIPlusButton GUIMinusButton GUIToolTip
    DeviceButton DeviceSlider DeviceSliderSeeThrough DeviceProgressBar DigitalFrameDark
    SwitchVertical SwitchHorizontal PowerButton PowerButtonFrame IndicatorButton
    IndicatorLightGreen IndicatorLightRed IndicatorLightRedSmall IndicatorLightYellow IndicatorLightPower
    ConnectionPanel ConnectionPanelConnection ConnectionPanelScrew ConnectionPanelConnector
    ConnectionPanelWire ConnectionPanelLabel InventorySlot ScanLines HorizontalLine VerticalLine OutlineFrame
    StatusMonitorButton.HullStatus StatusMonitorButton.ElectricalView StatusMonitorButton.ItemFinder
    YouAreHereCircle PingCircle CircuitBoxFrame CircuitBoxTop
""".lower().split()
)
REACTOR_LAYERS = {
    "fissionratemeter",
    "turbineoutputmeter",
    "meterpointer",
    "sectorsprite",
    "tempmeterframe",
    "tempmeterbar",
    "temprangeindicator",
    "graphline",
}
ITEM_LAYERS = {
    "circuitbox": {"connectionsprite", "connectionscrewsprite", "wireconnectorsprite"},
    "steering": {"steeringindicator", "maintainposindicator", "maintainposoriginindicator"},
    "sonar": {
        "linesprite",
        "screenbackground",
        "screenoverlay",
        "pingcircle",
        "directionalpingbackground",
        "directionalpingbutton",
        "directionalpingcircle",
    },
    "reactor": REACTOR_LAYERS,
    "reactorbase": REACTOR_LAYERS,
    "turret": {"weaponindicator"},
}
PICKABLE_COMPONENTS = {
    "pickable",
    "holdable",
    "wearable",
    "door",
    "idcard",
    "planter",
    "meleeweapon",
    "throwable",
}
FONT_NAMES = {"font": "regular", "digitalfont": "digital", "subheading": "heading"}
_lock = RLock()


@lru_cache(maxsize=5)
def _atlas(path, modified):
    with Image.open(path) as source:
        return source.convert("RGBA")


@lru_cache(maxsize=256)
def crop_png(path, modified, rect, flip_x, flip_y):
    x, y, w, h = rect
    with _lock:
        atlas = _atlas(path, modified)
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > atlas.width or y + h > atlas.height:
            raise ValueError("设备界面贴图区域超出图集范围。")
        image = atlas.crop((x, y, x + w, y + h))
    if flip_x:
        image = ImageOps.mirror(image)
    if flip_y:
        image = ImageOps.flip(image)
    out = BytesIO()
    image.save(out, "PNG", compress_level=2)
    return out.getvalue()


class GameUI:
    def __init__(self):
        self.styles = {}
        self.assets = {}
        self.fonts = {}
        self.font_urls = {}
        self._owners = {}
        self._modified = {}

    def _stamp(self, path):
        if path not in self._modified:
            self._modified[path] = path.stat().st_mtime_ns
        return self._modified[path]

    def _font(self, catalog, spec, name, node):
        path = catalog._path(node.get("file", ""), spec.owner, spec.file.parent).resolve()
        if path.suffix.lower() not in {".otf", ".ttf", ".woff", ".woff2"} or not path.is_file():
            return
        if not any(path.is_relative_to(root) for root in catalog._roots):
            return
        key = blake2s(f"{path}|{self._stamp(path)}".encode(), digest_size=12).hexdigest()
        self.fonts[key] = path
        self.font_urls[name] = "/hud/" + key

    def _sprite(self, catalog, spec, node):
        from catalog import _fields, _vector

        sprite = catalog._sprite(spec, node)
        if not sprite:
            return None
        attrs = _fields(node)
        path = catalog.textures[sprite["texture"]]
        x, y, w, h = sprite["src"]
        if w <= 0 or h <= 0:
            return None
        args = (path, self._stamp(path), (x, y, w, h), sprite["flipX"], sprite["flipY"])
        key = blake2s(str(args).encode(), digest_size=12).hexdigest()
        self.assets[key] = args
        a, b, c, d = _vector(attrs.get("slice"), (0, 0, 0, 0))
        sides = [b - y, x + w - c, y + h - d, a - x] if c > a and d > b else [0] * 4
        return dict(
            url="/hud/" + key,
            width=w,
            height=h,
            origin=sprite["origin"],
            size=_vector(attrs.get("size"), (1, 1)),
            slice=[max(0, int(v)) for v in sides],
        )

    def read_style(self, catalog, spec):
        from catalog import _fields

        root = spec.element
        tag = root.tag.lower()
        if tag not in STYLE_NAMES and tag not in FONT_NAMES:
            return
        if tag in self._owners and self._owners[tag] <= spec.priority:
            return
        self._owners[tag] = spec.priority
        if tag in FONT_NAMES:
            self._font(catalog, spec, FONT_NAMES[tag], root)
            if tag == "font":
                for child in root:
                    if "simplified chinese" in child.get("language", "").lower():
                        self._font(catalog, spec, "chinese", child)
                        break
            return
        for key in list(self.styles):
            if key == tag or key.startswith(tag + "."):
                del self.styles[key]

        def visit(group, name):
            for sub in group:
                if not isinstance(sub.tag, str):
                    continue
                kind = sub.tag.lower()
                if kind == "sprite":
                    add(sub, name)
                elif kind not in {"size", "override"}:
                    visit(sub, name + "." + kind)

        def add(node, name):
            if not (data := self._sprite(catalog, spec, node)):
                return
            state = _fields(node).get("state", "none").lower()
            self.styles.setdefault(name, {}).setdefault(state, []).append(data)

        if _fields(root).get("texture"):
            add(root, tag)
        visit(root, tag)

    def _slot_icons(self, catalog, spec, container):
        from catalog import _child, _fields, _number

        icons = {}
        offset = int(_number(_fields(container).get("capacity"), 5))
        for node in container:
            tag = node.tag.lower()
            if tag == "subcontainer":
                count = int(_number(_fields(node).get("capacity"), 1))
                indices = range(offset, offset + count)
                offset += count
                icon = _child(node, "sloticon")
            elif tag == "sloticon":
                icon = node
                index = int(_number(_fields(node).get("slotindex"), -1))
                if index == -1:
                    icons.clear()
                indices = (index,)
            else:
                continue
            if icon is not None and (image := self._sprite(catalog, spec, icon)):
                icons.update(dict.fromkeys(indices, image["url"]))
        return icons

    def read_item(self, catalog, spec, element, info):
        from catalog import _child, _fields

        definition = catalog.definitions[info["key"]]
        tags = {part.tag.lower() for part in element if isinstance(part.tag, str)}
        if tags & PICKABLE_COMPONENTS:
            info["pickable"] = True
        if (
            tags & {"door", "turret"}
            and _fields(definition).get("showinstatusmonitor", "true").lower() != "false"
        ):
            info["showInStatusMonitor"] = True
        if "repairable" in tags or "upgradepreviewsprite" in tags:
            icon = _child(definition, "upgradepreviewsprite")
            if icon is not None and _child(definition, "repairable") is not None:
                source = spec if "upgradepreviewsprite" in tags else catalog._specs["Item"][info["key"]]
                if image := self._sprite(catalog, source, icon):
                    info["monitorIcon"] = image
        for group in element:
            if not isinstance(group.tag, str):
                continue
            parent = group.tag.lower()
            if parent == "itemcontainer":
                guides = info.setdefault("hud", {}).setdefault("itemcontainer.sloticon", [])
                guides.append(self._slot_icons(catalog, spec, group))
                continue
            if parent not in ITEM_LAYERS:
                continue
            for child in group:
                if not isinstance(child.tag, str) or (tag := child.tag.lower()) not in ITEM_LAYERS[parent]:
                    continue
                key = parent + "." + tag
                part = _child(child, "sprite")
                if part is None:
                    part = child
                if not _fields(part).get("texture"):
                    continue
                if data := self._sprite(catalog, spec, part):
                    collection = info.setdefault("hud", {}).setdefault(key, [])
                    i = child.get("index")
                    if i and i.isdecimal() and int(i) < 64:
                        while len(collection) <= int(i):
                            collection.append(None)
                        collection[int(i)] = data
                    else:
                        collection.append(data)

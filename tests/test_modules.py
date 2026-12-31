import asyncio
import base64
import os
import unittest
from contextlib import chdir
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET

from PIL import Image

import edits
from agent import INSTRUCTIONS, Client, schema
from blueprint import encode
from edits import apply, copy_selection, links
from modules import ModuleLibrary, parse_module
from studio import Studio

SOURCE = """
<Submarine name="来源" requiredcontentpackages="Vanilla, 设备包, 水泵包, 无关包">
  <Item ID="1" identifier="button" rect="-10,12,20,24" linked="2,3" Layer="配电">
    <ConnectionPanel>
      <output name="signal_out"><link w="4" i="1"/><link w="5" i="0"/></output>
      <output name="switch"><link w="6" i="0"/></output>
    </ConnectionPanel>
    <Controller PermanentSaveId="421" Output="true"/>
    <WorkstationComponent GeneratorId="78" Active="true"/>
    <ModComponent GeneratorId="12"/>
  </Item>
  <Item ID="2" identifier="skin" rect="54,12,21,24" linked="1">
    <ConnectionPanel disconnectedwires="6,7">
      <input name="set_active"><link w="4" i="0"/></input>
    </ConnectionPanel>
  </Item>
  <Item ID="3" identifier="button" rect="256,12,20,24">
    <ConnectionPanel><input name="set_active"><link w="5" i="1"/><link w="7" i="0"/></input></ConnectionPanel>
  </Item>
  <Item ID="4" identifier="redwire" rect="0,0,0,0" SpriteColor="127,64,32,255">
    <Wire nodes="64;0;35;121.5;0;0"/>
  </Item>
  <Item ID="5" identifier="redwire" rect="0,0,0,0"><Wire nodes="0;0;266;0"/></Item>
  <Item ID="6" identifier="redwire" rect="0,0,0,0"><Wire nodes="0;0;64;0"/></Item>
  <Item ID="7" identifier="redwire" rect="0,0,0,0"><Wire nodes="266;0;64;0"/></Item>
</Submarine>"""


def catalog():
    return SimpleNamespace(
        key=lambda kind, name: name.lower(),
        prefabs={
            "button": dict(scale=0, package="设备包"),
            "skin": dict(scale=0, skinBase="pump", package=""),
            "pump": dict(scale=0, package="水泵包"),
            "redwire": dict(scale=0, package="Vanilla"),
        },
        definitions={},
        texts={},
    )


class ModuleLibraryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.home / "Modules"
        self.library = ModuleLibrary(self.root)
        self.catalog = catalog()
        self.source = ET.fromstring(SOURCE)
        self.clip = copy_selection(self.source, self.catalog, [2, 1, 5, 1])

    def write(self, name, text):
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"{name}.xml"
        path.write_text(text, encoding="utf-8")
        return path

    def save(self, name="一键排水", **kwargs):
        kwargs.setdefault("description", "压载泵与开关")
        kwargs.setdefault("source", "来源")
        return self.library.save(name, self.clip, **kwargs)

    def test_save_writes_readable_xml_and_lists_metadata(self):
        info = self.save()
        path = self.root / "一键排水.xml"
        self.assertTrue(path.is_file())
        self.assertEqual([p.name for p in self.root.iterdir()], ["一键排水.xml"])
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"<?xml "))
        self.assertNotEqual(raw[:2], b"\x1f\x8b")
        root = ET.fromstring(raw)
        self.assertEqual(root.tag, "CircuitModule")
        self.assertEqual(root.get("version"), "1")
        self.assertEqual(root.get("name"), "一键排水")
        self.assertEqual(root.get("description"), "压载泵与开关")
        self.assertEqual(root.get("source"), "来源")
        self.assertIsNotNone(root.get("created"))
        self.assertEqual(root.find("Anchor").attrib, {"x": "32.5", "y": "0.0"})
        self.assertEqual([p.text for p in root.findall("Packages/Package")], list(self.clip.packages))
        self.assertEqual(root.find("Selected").text, "2, 1")
        self.assertEqual([e.get("ID") for e in root.findall("Entities/*")], ["2", "1", "4", "6"])
        self.assertEqual(info["name"], "一键排水")
        self.assertEqual(info["description"], "压载泵与开关")
        self.assertEqual(info["source"], "来源")
        self.assertTrue(info["created"])
        self.assertEqual(info["anchor"], [32.5, 0.0])
        self.assertEqual(info["packages"], list(self.clip.packages))
        self.assertEqual(info["selected"], [2, 1])
        self.assertEqual((info["count"], info["total"], info["wires"]), (2, 4, 2))
        rows, warnings = self.library.scan()
        self.assertEqual(warnings, [])
        self.assertEqual(rows, [info])
        self.assertEqual(self.library.get("一键排水"), info)

    def test_new_library_instance_inserts_like_clipboard(self):
        self.save()
        loaded = ModuleLibrary(self.root).load("一键排水")
        clip = loaded.clipboard()
        self.assertIsInstance(clip, edits.Clipboard)
        self.assertEqual(list(clip.entities), list(self.clip.entities))
        self.assertEqual(set(clip.entities), {1, 2, 4, 6})
        self.assertEqual(clip.selected, [2, 1])
        self.assertEqual(clip.anchor, [32.5, 0.0])
        self.assertEqual(clip.packages, self.clip.packages)
        self.assertEqual(clip.external_wires, [])
        self.assertEqual(clip.entities[1].find("Controller").get("PermanentSaveId"), "421")
        self.assertEqual(clip.entities[1].get("Layer"), "配电")
        self.assertEqual(clip.entities[4].get("SpriteColor"), "127,64,32,255")
        self.assertEqual(clip.entities[4].find("Wire").get("nodes"), "64;0;35;121.5;0;0")

        target = ET.fromstring(
            """
            <LinkedSubmarine requiredcontentpackages="Vanilla, 保留包">
              <Item ID="3" rect="0,0,16,16" linked="8"/>
              <Item ID="7" rect="0,0,16,16"/>
            </LinkedSubmarine>"""
        )
        ops = [dict(op="paste", x=-8, y=5.5)]
        preview = apply(deepcopy(target), self.catalog, ops, clipboard=clip)
        data = apply(target, self.catalog, ops, clipboard=clip)
        self.assertEqual(data, preview)
        self.assertEqual(data["pasted"], [9, 10])
        self.assertEqual(data["created"], [9, 10, 11, 12])
        pump, button, wire, parked = list(target)[-4:]
        self.assertEqual(links(button), [9])
        self.assertEqual(links(pump), [10])
        self.assertEqual(button.get("Layer"), "配电")
        self.assertEqual(button.get("rect"), "-50,18,20,24")
        self.assertEqual(button.find("Controller").attrib, {"Output": "true"})
        self.assertEqual(button.find("WorkstationComponent").attrib, {"Active": "true"})
        self.assertEqual(button.find("ModComponent").get("GeneratorId"), "12")
        self.assertEqual(wire.get("SpriteColor"), "127,64,32,255")
        self.assertEqual(wire.find("Wire").get("nodes"), "24;6;-5;127.5;-40;6")
        self.assertEqual(parked.find("Wire").get("nodes"), "-40;6;24;6")
        self.assertEqual(pump.find("ConnectionPanel").get("disconnectedwires"), "12")
        self.assertEqual(
            [link.attrib for link in button.findall(".//link")],
            [{"w": "11", "i": "1"}, {"w": "12", "i": "0"}],
        )
        self.assertEqual(target.get("requiredcontentpackages"), "Vanilla, 保留包, 水泵包, 设备包")
        self.assertEqual(clip.entities[1].find("Controller").get("PermanentSaveId"), "421")
        button.set("Layer", "改动副本")
        again = apply(target, self.catalog, [dict(op="paste"), dict(op="paste")], clipboard=clip)
        self.assertEqual(again["pasted"], [13, 14, 17, 18])
        self.assertEqual(target.find("Item[@ID='14']").get("Layer"), "配电")
        self.assertEqual(target.find("Item[@ID='18']").get("rect"), "-10,12,20,24")
        self.assertEqual(target.get("requiredcontentpackages"), "Vanilla, 保留包, 水泵包, 设备包")
        self.assertEqual(loaded.entities[1].get("Layer"), "配电")
        fresh = loaded.clipboard()
        fresh.entities[1].set("Layer", "外部改动")
        self.assertEqual(loaded.clipboard().entities[1].get("Layer"), "配电")

    def test_duplicate_and_invalid_names(self):
        self.save("Pump")
        with self.assertRaisesRegex(ValueError, "同名模块"):
            self.save("Pump")
        with self.assertRaisesRegex(ValueError, "同名模块"):
            self.save("pump")
        for bad in ("", " ", "a/b", "a\\b", "CON", "name.", ".", "x" * 31, "a:b"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.save(bad)
        self.assertEqual([p.name for p in self.root.iterdir()], ["Pump.xml"])
        self.assertEqual(self.library.get("Pump")["name"], "Pump")
        self.assertEqual(self.library.get("pump")["name"], "Pump")

    def test_delete_removes_module_and_reports_missing(self):
        self.save("临时")
        self.assertEqual(self.library.delete("临时"), "临时")
        self.assertFalse((self.root / "临时.xml").exists())
        self.assertEqual(self.library.scan(), ([], []))
        for operation in (self.library.get, self.library.load, self.library.delete):
            with self.assertRaisesRegex(ValueError, "找不到名为「临时」的模块"):
                operation("临时")
        self.write("坏模块", "<oops")
        rows, warnings = self.library.scan()
        self.assertEqual(rows, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("坏模块.xml", warnings[0])
        self.assertEqual(self.library.delete("坏模块"), "坏模块")
        self.assertEqual(self.library.scan(), ([], []))

    def test_corrupt_and_unsafe_files_are_rejected(self):
        def valid(name="手改", version="1"):
            return (
                f'<CircuitModule version="{version}" name="{name}" description="" source="" '
                'created="2026-12-31T12:00:00+08:00"><Anchor x="0" y="0"/><Packages/>'
                '<Selected>1</Selected><Entities><Item ID="1" rect="0,0,16,16"/></Entities></CircuitModule>'
            )

        self.write("手改", valid())
        info = self.library.get("手改")
        self.assertEqual((info["name"], info["anchor"], info["packages"]), ("手改", [0.0, 0.0], []))
        self.assertEqual((info["selected"], info["count"], info["total"], info["wires"]), ([1], 1, 1, 0))

        cases = {
            "不是XML": ("这不是 XML", "无法解析模块 XML"),
            "错根元素": ("<Submarine/>", "CircuitModule"),
            "坏版本": (valid("坏版本", version="2"), "不支持的模块格式版本"),
            "缺锚点": (valid("缺锚点").replace('<Anchor x="0" y="0"/>', ""), "Anchor"),
            "坏锚点": (valid("坏锚点").replace('x="0"', 'x="nan"'), "锚点"),
            "缺内容包": (valid("缺内容包").replace("<Packages/>", ""), "Packages"),
            "缺选区": (valid("缺选区").replace("<Selected>1</Selected>", ""), "Selected"),
            "空选区": (valid("空选区").replace("<Selected>1</Selected>", "<Selected/>"), "选中的根对象"),
            "缺实体": (
                valid("缺实体").replace('<Entities><Item ID="1" rect="0,0,16,16"/></Entities>', ""),
                "Entities",
            ),
            "未见选区": (valid("未见选区").replace("<Selected>1</Selected>", "<Selected>2</Selected>"), "选中对象"),
            "重复ID": (
                valid("重复ID").replace(
                    '<Item ID="1" rect="0,0,16,16"/>', '<Item ID="1"/><Item ID="1"/>'
                ),
                "重复",
            ),
            "坏ID": (valid("坏ID").replace('ID="1" rect=', 'ID="x" rect='), "有效的 ID"),
            "缺名称": (valid("缺名称").replace(' name="缺名称"', ""), "名称"),
            "坏时间": (valid("坏时间").replace("2026-12-31T12:00:00+08:00", "昨天"), "created"),
        }
        for name, (text, message) in cases.items():
            with self.subTest(case=name):
                self.write(name, text)
                with self.assertRaisesRegex(ValueError, message):
                    self.library.get(name)

        self.write("别名", valid(name="正名"))
        with self.assertRaisesRegex(ValueError, "内部名称与文件名不一致"):
            self.library.get("别名")
        entity = (
            '<?xml version="1.0"?>'
            '<!DOCTYPE CircuitModule [<!ENTITY xxe SYSTEM "file:///C:/Windows/win.ini">]>'
            '<CircuitModule version="1" name="坏实体" description="" source="" '
            'created="2026-12-31T12:00:00+08:00"><Anchor x="0" y="0"/><Packages/>'
            '<Selected>1</Selected><Entities><Item ID="1">&xxe;</Item></Entities></CircuitModule>'
        )
        self.write("坏实体", entity)
        with self.assertRaisesRegex(ValueError, "DTD|实体"):
            self.library.get("坏实体")

        self.write("太大", valid(name="太大"))
        with patch("modules.LIMIT", 40), self.assertRaisesRegex(ValueError, "大小限制"):
            self.library.get("太大")
        with patch("modules.LIMIT", 40), self.assertRaisesRegex(ValueError, "大小限制"):
            parse_module(b"<x/>" * 20)

    def test_loading_keeps_entities_independent_of_module(self):
        self.save("独立")
        first = self.library.load("独立")
        second = self.library.load("独立")
        first.entities[1].set("Layer", "被改掉")
        self.assertEqual(second.entities[1].get("Layer"), "配电")
        self.assertEqual(self.library.load("独立").entities[1].get("Layer"), "配电")


STUDIO_SOURCE = """<Submarine name="模块来源" requiredcontentpackages="Vanilla" gameversion="1.0">
  <Item ID="1" identifier="button" rect="-10,12,20,24" linked="2,3" Layer="配电">
    <ConnectionPanel>
      <output name="signal_out"><link w="4" i="1"/><link w="5" i="0"/></output>
      <output name="switch"><link w="6" i="0"/></output>
    </ConnectionPanel>
    <Controller PermanentSaveId="421" Output="true"/>
  </Item>
  <Item ID="2" identifier="pump" rect="54,12,21,24" linked="1">
    <ConnectionPanel disconnectedwires="6,7">
      <input name="set_active"><link w="4" i="0"/></input>
    </ConnectionPanel>
    <Pump MaxFlow="150"/>
  </Item>
  <Item ID="3" identifier="button" rect="256,12,20,24">
    <ConnectionPanel><input name="set_active"><link w="5" i="1"/><link w="7" i="0"/></input></ConnectionPanel>
  </Item>
  <Item ID="4" identifier="redwire" rect="0,0,0,0" SpriteColor="127,64,32,255">
    <Wire nodes="64;0;35;121.5;0;0"/>
  </Item>
  <Item ID="5" identifier="redwire" rect="0,0,0,0"><Wire nodes="0;0;266;0"/></Item>
  <Item ID="6" identifier="redwire" rect="0,0,0,0"><Wire nodes="0;0;64;0"/></Item>
  <Item ID="7" identifier="redwire" rect="0,0,0,0"><Wire nodes="266;0;64;0"/></Item>
</Submarine>"""

TARGET = """<Submarine name="目标艇" requiredcontentpackages="Vanilla" gameversion="1.0">
  <Item ID="10" identifier="button" rect="0,0,20,24"/>
</Submarine>"""

MODULE_XML = """<?xml version="1.0" encoding="utf-8"?>
<CircuitModule version="1" name="模组水泵" description="来自缺少的模组" created="2026-12-31T12:00:00+08:00" source="其他存档">
  <Anchor x="0" y="0"/>
  <Packages><Package>缺少的模组包</Package></Packages>
  <Selected>1</Selected>
  <Entities>
    <Item ID="1" identifier="modpump" rect="0,0,32,32" name="模组水泵">
      <Pump MaxFlow="99"/>
      <ConnectionPanel><input name="power_in"/></ConnectionPanel>
    </Item>
  </Entities>
</CircuitModule>
"""


class StudioModuleTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(chdir(self.home))
        content = self.home / "Content"
        (content / "ContentPackages").mkdir(parents=True)
        (content / "Vanilla.xml").write_text(
            '<contentpackage name="Vanilla"><Item file="Content/Items.xml"/></contentpackage>',
            encoding="utf-8",
        )
        (content / "Items.xml").write_text(
            """<Items>
              <Item identifier="button" category="Electrical">
                <Sprite sourcerect="0,0,20,24"/>
                <ConnectionPanel><output name="signal_out"/><output name="switch"/></ConnectionPanel>
              </Item>
              <Item identifier="pump" category="Electrical">
                <Sprite sourcerect="0,0,32,32"/><Pump maxflow="40"/>
                <ConnectionPanel><input name="power_in"/><input name="set_active"/></ConnectionPanel>
              </Item>
              <Item identifier="redwire" category="Electrical"><Sprite sourcerect="0,0,8,8"/><Wire/></Item>
            </Items>""",
            encoding="utf-8",
        )
        (self.home / "config_player.xml").write_text(
            '<config><contentpackages><corepackage path="Content/Vanilla.xml"/></contentpackages></config>',
            encoding="utf-8",
        )
        self.modules_dir = self.home / "modules"
        self.enterContext(patch.dict(os.environ, {"SUBSTUDIO_MODULES": str(self.modules_dir)}))
        self.editor = Studio(self.home, self.home / "Projects", self.home / "originals", "1.0")
        self.addCleanup(self.editor.pool.shutdown)

    def call(self, action, **args):
        return self.editor.dispatch(
            dict(action=action, session=self.editor.session, revision=self.editor.revision, **args)
        )

    def open_blueprint(self, xml):
        data = base64.b64encode(encode(ET.fromstring(xml))).decode("ascii")
        return self.call("import", data=data, discard=True)

    def saved_basics(self):
        self.open_blueprint(STUDIO_SOURCE)
        return self.call("module_save", name="水泵控制", ids=[1, 2], description="按钮与水泵")

    def test_save_list_get_persist_without_changing_document(self):
        before = self.open_blueprint(STUDIO_SOURCE)
        saved = self.call("module_save", name="水泵控制", ids=[1, 2], description="按钮与水泵")
        info = saved["module"]
        self.assertEqual(saved["revision"], before["revision"])
        self.assertEqual(saved["dirty"], before["dirty"])
        self.assertFalse(saved["dirty"])
        self.assertEqual(info["name"], "水泵控制")
        self.assertEqual(info["description"], "按钮与水泵")
        self.assertEqual(info["source"], "模块来源")
        self.assertEqual(info["selected"], [1, 2])
        self.assertEqual((info["count"], info["total"], info["wires"]), (2, 4, 2))
        self.assertEqual(info["anchor"], [32.5, 0.0])
        self.assertEqual(info["packages"], ["Vanilla"])
        self.assertEqual(saved["externalWires"], 2)
        self.assertTrue(any("2" in text and "电线" in text for text in saved["warnings"]))
        self.assertFalse(any("自定义贴图" in text for text in saved["warnings"]))
        path = self.modules_dir / "水泵控制.xml"
        self.assertTrue(path.is_file())
        root = ET.fromstring(path.read_bytes())
        self.assertEqual(root.tag, "CircuitModule")
        self.assertEqual(root.get("name"), "水泵控制")
        self.assertEqual(root.get("source"), "模块来源")
        self.assertEqual([e.get("ID") for e in root.findall("Entities/*")], ["1", "2", "4", "6"])
        listing = self.call("module_list")
        self.assertEqual(listing["modules"], [info])
        self.assertEqual(listing["warnings"], [])
        self.assertEqual(self.call("module_get", name="水泵控制")["module"], info)
        self.assertEqual(ModuleLibrary(self.modules_dir).get("水泵控制"), info)
        self.assertIsNone(self.editor.clipboard)

    def test_insert_dry_run_commit_and_undo(self):
        self.saved_basics()
        before = self.open_blueprint(TARGET)
        self.assertIsNone(self.editor.clipboard)
        dry = self.call("module_insert", name="水泵控制", x=300, y=-100)
        self.assertIs(dry["result"]["committed"], False)
        self.assertEqual(dry["revision"], before["revision"])
        self.assertFalse(dry["dirty"])
        self.assertEqual(dry["result"]["pasted"], [11, 12])
        self.assertEqual(dry["result"]["created"], [11, 12, 13, 14])
        self.assertEqual([e.get("ID") for e in self.editor.root.findall("Item")], ["10"])
        self.assertIsNone(self.editor.clipboard)

        done = self.call("module_insert", name="水泵控制", x=300, y=-100, dryRun=False)
        self.assertIs(done["result"]["committed"], True)
        self.assertEqual(done["revision"], before["revision"] + 1)
        self.assertTrue(done["dirty"])
        self.assertEqual(done["result"]["pasted"], dry["result"]["pasted"])
        self.assertEqual(done["result"]["created"], dry["result"]["created"])
        self.assertIsNone(self.editor.clipboard)
        new = {n: self.editor.root.find(f"./*[@ID='{n}']") for n in done["result"]["created"]}
        self.assertEqual([e.get("ID") for e in self.editor.root.findall("Item")], ["10", "11", "12", "13", "14"])
        button, pump = new[11], new[12]
        self.assertEqual(button.get("Layer"), "配电")
        self.assertEqual(button.get("rect"), "258,-88,20,24")
        self.assertEqual(pump.get("rect"), "322,-88,21,24")
        self.assertEqual(pump.find("Pump").get("MaxFlow"), "150")
        self.assertEqual(button.find("Controller").attrib, {"Output": "true"})
        self.assertEqual(links(button), [12])
        self.assertEqual(links(pump), [11])
        wire4 = next(e for e in new.values() if (w := e.find("Wire")) is not None and w.get("nodes") == "332;-100;303;21.5;268;-100")
        wire6 = next(e for e in new.values() if (w := e.find("Wire")) is not None and w.get("nodes") == "268;-100;332;-100")
        self.assertEqual(wire4.get("SpriteColor"), "127,64,32,255")
        self.assertEqual(wire4.get("ID"), "13")
        self.assertEqual(wire6.get("ID"), "14")
        self.assertEqual(
            [link.attrib for link in button.findall(".//link")],
            [{"w": "13", "i": "1"}, {"w": "14", "i": "0"}],
        )
        self.assertEqual(pump.find("ConnectionPanel").get("disconnectedwires"), "14")
        self.assertEqual(self.editor.root.get("requiredcontentpackages"), "Vanilla")

        restored = self.call("undo")
        self.assertTrue(restored["hasDocument"])
        self.assertEqual([e.get("ID") for e in self.editor.root.findall("Item")], ["10"])
        self.assertEqual(restored["revision"], done["revision"] + 1)
        self.assertFalse(restored["dirty"])
        self.assertFalse(restored["canUndo"])
        self.assertEqual(self.editor.root.get("requiredcontentpackages"), "Vanilla")

    def test_repeated_inserts_do_not_collide(self):
        self.saved_basics()
        self.open_blueprint(TARGET)
        first = self.call("module_insert", name="水泵控制", x=100, y=100, dryRun=False)
        second = self.call("module_insert", name="水泵控制", dryRun=False)
        self.assertTrue(first["result"]["committed"])
        self.assertTrue(second["result"]["committed"])
        self.assertEqual(first["result"]["created"], [11, 12, 13, 14])
        self.assertEqual(second["result"]["created"], [15, 16, 17, 18])
        self.assertEqual(second["revision"], first["revision"] + 1)
        self.assertEqual(len(self.editor.root.findall("Item")), 9)
        self.assertEqual(self.editor.root.find("./Item[@ID='11']").get("rect"), "58,112,20,24")
        self.assertEqual(self.editor.root.find("./Item[@ID='15']").get("rect"), "-10,12,20,24")
        self.assertEqual(self.editor.root.find("./Item[@ID='16']").get("rect"), "54,12,21,24")

    def test_custom_texture_warning_does_not_block_save(self):
        self.open_blueprint(TARGET)
        out = BytesIO()
        Image.new("RGB", (12, 8), "orange").save(out, "PNG")
        key = self.call("texture", name="标牌", data=base64.b64encode(out.getvalue()).decode())["key"]
        added = self.call(
            "edit", dryRun=False, operations=[{"op": "add", "identifier": key, "x": 40, "y": 60, "as": "decal"}]
        )
        decal_id = added["result"]["aliases"]["decal"]
        before = self.call("status")
        saved = self.call("module_save", name="标牌模块", ids=[decal_id])
        self.assertEqual(saved["revision"], before["revision"])
        self.assertTrue(any("模块暂不包含自定义贴图" in text for text in saved["warnings"]))
        self.assertEqual(saved["module"]["name"], "标牌模块")
        self.assertTrue((self.modules_dir / "标牌模块.xml").is_file())

    def test_missing_prefab_still_inserts_and_reports_issue(self):
        self.modules_dir.mkdir(parents=True)
        (self.modules_dir / "模组水泵.xml").write_text(MODULE_XML, encoding="utf-8")
        before = self.open_blueprint(TARGET)
        done = self.call("module_insert", name="模组水泵", dryRun=False)
        self.assertTrue(done["result"]["committed"])
        self.assertEqual(done["result"]["pasted"], [11])
        self.assertEqual(done["revision"], before["revision"] + 1)
        item = self.editor.root.find("./Item[@ID='11']")
        self.assertEqual(item.get("identifier"), "modpump")
        self.assertEqual(item.find("Pump").get("MaxFlow"), "99")
        self.assertEqual(self.editor.root.get("requiredcontentpackages"), "Vanilla, 缺少的模组包")
        issues = done["result"]["newIssues"]
        self.assertTrue(any(issue["code"] == "prefab" and 11 in issue["ids"] for issue in issues))
        diagnosed = self.call("diagnose")["issues"]
        self.assertTrue(any(issue["code"] == "prefab" and 11 in issue["ids"] for issue in diagnosed))

    def test_invalid_requests_and_lifecycle(self):
        self.saved_basics()
        with self.assertRaisesRegex(ValueError, "同名模块"):
            self.call("module_save", name="水泵控制", ids=[1, 2])
        for bad in ("", "a/b", "CON"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "名称"):
                self.call("module_save", name=bad, ids=[1, 2])
        with self.assertRaisesRegex(ValueError, "ids"):
            self.call("module_save", name="新模块")
        with self.assertRaisesRegex(ValueError, "找不到实体 #999"):
            self.call("module_save", name="新模块", ids=[999])
        with self.assertRaisesRegex(ValueError, "description"):
            self.call("module_save", name="新模块", ids=[1, 2], description=5)
        for action in ("module_get", "module_delete"):
            with self.assertRaisesRegex(ValueError, "找不到名为「不存在」的模块"):
                self.call(action, name="不存在")

        self.open_blueprint(TARGET)
        before = self.call("status")
        with self.assertRaisesRegex(ValueError, "找不到名为「不存在」的模块"):
            self.call("module_insert", name="不存在")
        with self.assertRaisesRegex(ValueError, "同时指定 x 和 y"):
            self.call("module_insert", name="水泵控制", x=10)
        with self.assertRaisesRegex(ValueError, "dryRun 仅接受"):
            self.call("module_insert", name="水泵控制", dryRun="false")
        self.assertEqual(self.call("status")["revision"], before["revision"])
        self.assertEqual([e.get("ID") for e in self.editor.root.findall("Item")], ["10"])

        listed = self.call("module_list")
        self.assertEqual([row["name"] for row in listed["modules"]], ["水泵控制"])
        deleted = self.call("module_delete", name="水泵控制")
        self.assertEqual(deleted["deleted"], "水泵控制")
        self.assertFalse((self.modules_dir / "水泵控制.xml").exists())
        self.assertEqual(self.call("module_list")["modules"], [])
        with self.assertRaisesRegex(ValueError, "找不到名为「水泵控制」的模块"):
            self.call("module_insert", name="水泵控制")
        self.assertEqual(self.call("status")["revision"], before["revision"])

    def test_library_actions_work_without_document(self):
        fresh = Studio(self.home, self.home / "Projects", self.home / "originals", "1.0")
        self.addCleanup(fresh.pool.shutdown)
        state = fresh.dispatch(dict(action="module_list"))
        self.assertEqual(state["session"], fresh.session)
        self.assertEqual(state["modules"], [])
        self.assertEqual(state["warnings"], [])
        with self.assertRaisesRegex(ValueError, "找不到名为「没有」的模块"):
            fresh.dispatch(dict(action="module_get", name="没有"))
        with self.assertRaisesRegex(ValueError, "当前没有打开的蓝图"):
            fresh.dispatch(dict(action="module_save", session=fresh.session, revision=fresh.revision, name="空", ids=[1]))

    def test_corrupt_module_is_reported_in_listing_but_not_hidden(self):
        self.saved_basics()
        (self.modules_dir / "坏模块.xml").write_text("<oops", encoding="utf-8")
        listing = self.call("module_list")
        self.assertEqual([row["name"] for row in listing["modules"]], ["水泵控制"])
        self.assertEqual(len(listing["warnings"]), 1)
        self.assertIn("坏模块.xml", listing["warnings"][0])
        with self.assertRaisesRegex(ValueError, "无法解析模块 XML"):
            self.call("module_get", name="坏模块")
        self.assertEqual(self.call("module_delete", name="坏模块")["deleted"], "坏模块")
        self.assertEqual(len(self.call("module_list")["modules"]), 1)


class AgentModuleTests(unittest.TestCase):
    def test_schema_and_instructions_document_modules(self):
        example = schema()["modules"]
        self.assertEqual(
            [example[key]["action"] for key in ("save", "list", "get", "insert", "delete")],
            ["module_save", "module_list", "module_get", "module_insert", "module_delete"],
        )
        self.assertEqual(example["save"]["ids"], [240, 267])
        self.assertIn("module", INSTRUCTIONS)
        self.assertIn("module_insert", example["insert"]["action"])

    def test_client_stamp_and_dry_run_rules(self):
        async def exercise():
            client = Client(port=65535)

            async def ready():
                return None

            received = []

            def request(data=None):
                if data is None:
                    return {}
                received.append(data)
                return data

            client._ready = ready
            with patch.object(client, "_request", side_effect=request):
                for payload in (
                    {"action": "module_list"},
                    {"action": "module_get", "name": "x"},
                    {"action": "module_delete", "name": "x"},
                ):
                    sent = await client.call(payload)
                    self.assertEqual(sent["action"], payload["action"])
                with self.assertRaisesRegex(ValueError, "session"):
                    await client.call({"action": "module_save", "name": "x", "ids": [1]})
                with self.assertRaisesRegex(ValueError, "session"):
                    await client.call({"action": "module_insert", "name": "x"})
                with self.assertRaisesRegex(ValueError, "dryRun"):
                    await client.call(
                        {"action": "module_insert", "name": "x", "dryRun": "false", "session": "s", "revision": 1}
                    )
                inserted = await client.call({"action": "module_insert", "name": "x", "session": "s", "revision": 1})
                self.assertIs(inserted["dryRun"], True)
                self.assertEqual(inserted["session"], "s")
                saved = await client.call(
                    {"action": "module_save", "name": "x", "ids": [1], "session": "s", "revision": 1}
                )
                self.assertEqual(saved["action"], "module_save")

        asyncio.run(exercise())

    def test_mcp_module_tool_is_registered(self):
        from agent import mcp_server

        tools = asyncio.run(mcp_server().list_tools())
        tool = next(tool for tool in tools if tool.name == "module")
        self.assertIn("命名电路模块库", tool.description)
        properties = tool.inputSchema["properties"]
        for key in ("action", "name", "ids", "description", "x", "y", "dryRun", "session", "revision"):
            self.assertIn(key, properties)
        self.assertEqual(set(tool.inputSchema["required"]), {"action"})

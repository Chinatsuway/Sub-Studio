import os
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from blueprint import DEFAULT_GAME, decode, encode
from catalog import Catalog
from edits import apply, copy_selection, links
from scene import Scene


class ClipboardTests(unittest.TestCase):
    def setUp(self):
        self.catalog = SimpleNamespace(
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
        self.source = ET.fromstring("""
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
            </Submarine>""")

    def test_snapshot_survives_source_removal_and_preserves_only_local_connections(self):
        before = ET.tostring(self.source)
        clip = copy_selection(self.source, self.catalog, [2, 1, 5, 1])
        self.assertEqual(ET.tostring(self.source), before)
        self.assertEqual(clip.selected, [2, 1])
        self.assertEqual(clip.external_wires, [5, 7])
        self.assertEqual(set(clip.entities), {1, 2, 4, 6})
        self.assertEqual(clip.anchor, [32.5, 0])
        self.source.find("Item").set("Layer", "已修改")
        self.source.clear()
        target = ET.fromstring("""
            <LinkedSubmarine requiredcontentpackages="Vanilla, 保留包">
              <Item ID="3" rect="0,0,16,16" linked="8"/>
              <Item ID="7" rect="0,0,16,16"/>
            </LinkedSubmarine>""")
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

    def test_doors_inventory_waypoints_and_external_links(self):
        root = ET.fromstring("""
            <Submarine>
              <Item ID="1" rect="0,48,16,96" linked="2,7"><Door/></Item>
              <Gap ID="2" x="0" y="48" width="16" height="96"/>
              <Item ID="3" rect="24,48,32,96"><ItemContainer contained=",4;5,"/></Item>
              <Item ID="4" rect="908,32,16,16"><ItemContainer contained="6"/></Item>
              <Item ID="5" rect="908,32,16,16"/>
              <Item ID="6" rect="908,32,16,16"/>
              <Item ID="7" rect="48,48,16,16"><Ladder/></Item>
              <WayPoint ID="8" x="0" y="0" gap="2" ladders="7" linkedto0="10" linkedto1="9"/>
              <WayPoint ID="9" x="32" y="0" linkedto0="8"/>
            </Submarine>""")
        clip = copy_selection(root, self.catalog, [1, 3, 8, 9])
        self.assertEqual(clip.anchor, [28, 0])
        self.assertEqual(set(clip.entities), set(range(1, 10)) - {7})
        self.assertEqual(set(copy_selection(root, self.catalog, [2]).entities), {1, 2})
        target = ET.fromstring('<Submarine><Item ID="10" rect="0,0,16,16"/></Submarine>')
        result = apply(target, self.catalog, [dict(op="paste", x=28, y=20)], clipboard=clip)
        self.assertEqual(result["pasted"], [11, 12, 13, 14])
        door, locker, path, other, gap, storage, second, last = target[1:]
        self.assertEqual(links(door), [int(gap.get("ID"))])
        self.assertEqual((gap.get("x"), gap.get("y")), ("0", "68"))
        self.assertEqual(path.get("gap"), gap.get("ID"))
        self.assertIsNone(path.get("ladders"))
        self.assertEqual(links(path), [int(other.get("ID"))])
        self.assertEqual(links(other), [int(path.get("ID"))])
        self.assertEqual(
            locker.find("ItemContainer").get("contained"), f",{storage.get('ID')};{second.get('ID')},"
        )
        self.assertEqual(storage.find("ItemContainer").get("contained"), last.get("ID"))

    def test_aliases_internal_wire_and_invalid_paste(self):
        clip = copy_selection(self.source, self.catalog, [1, 2, 4])
        self.assertEqual(clip.anchor, [32.5, 0])
        result = apply(self.source, self.catalog, [dict(op="duplicate", ids=[1, 2])])
        self.assertEqual(result["pasted"], result["created"][:2])
        self.assertEqual(len(result["created"]), 4)
        single = copy_selection(self.source, self.catalog, [1])
        result = apply(
            self.source,
            self.catalog,
            [
                {"op": "duplicate", "id": 1, "as": "a"},
                {"op": "paste", "as": "b"},
            ],
            clipboard=single,
        )
        self.assertEqual(result["pasted"], [result["aliases"]["a"], result["aliases"]["b"]])
        before = ET.tostring(self.source)
        with self.assertRaisesRegex(ValueError, "两端设备"):
            copy_selection(self.source, self.catalog, [4])
        with self.assertRaisesRegex(ValueError, "剪贴板"):
            apply(self.source, self.catalog, [dict(op="paste")])
        for bad in (dict(x=1), dict(y=1), dict(x=float("inf"), y=0), dict(x=2**31, y=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                apply(self.source, self.catalog, [dict(op="paste", **bad)], clipboard=clip)
        self.assertEqual(ET.tostring(self.source), before)


GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME))


@unittest.skipUnless((GAME / "Content/Submarines/Dugong.sub").is_file(), "未找到本机游戏")
class CircuitClipboardTests(unittest.TestCase):
    def test_copy_circuit_box_with_all_nested_backing_items(self):
        catalog = Catalog(GAME)
        root = decode((GAME / "Content/Submarines/Dugong.sub").read_bytes())
        source = Scene(root, catalog)
        clip = copy_selection(root, catalog, [375])
        self.assertEqual(set(clip.entities), {375, *source.get(375)["contents"]})
        original = source.circuit(375)
        result = apply(root, catalog, [dict(op="paste", x=600, y=300)], clipboard=clip)
        (box,) = result["pasted"]
        restored = Scene(decode(encode(root)), catalog)
        after = restored.circuit(box)
        remap = dict(zip(clip.entities, result["created"], strict=True))
        self.assertEqual(original["labels"], after["labels"])
        for old, new in zip(original["components"], after["components"], strict=True):
            self.assertEqual(dict(old, id=remap[old["id"]]), new)
        for old, new in zip(original["wires"], after["wires"], strict=True):
            self.assertEqual(remap.get(old["wire"]), new["wire"])
            for side in ("from", "to"):
                self.assertEqual(new[side], [remap[old[side][0]], old[side][1]])
        self.assertFalse(any(pin["wires"] for pin in restored.get(box)["pins"]))
        for n in restored.get(box)["contents"]:
            item = restored.get(n)
            self.assertEqual(item["parent"], box)
            for pin in item["pins"]:
                self.assertTrue(set(pin["wires"]) <= set(result["created"]))

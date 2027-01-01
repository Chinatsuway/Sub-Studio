import json
import os
import shutil
import subprocess
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import edits
from blueprint import DEFAULT_GAME, decode, encode
from catalog import Catalog
from edits import apply, describe, effective_rect, links


class EditTests(unittest.TestCase):
    def setUp(self):
        self.root = ET.Element("Submarine", name="编辑测试", requiredcontentpackages="Vanilla")
        definitions = ET.fromstring("""
            <Items>
              <Item identifier="control">
                <Body/><Holdable attachable="true"/><LightComponent/><LightComponent/>
                <ConnectionPanel>
                  <RequiredItem items="screwdriver" type="Equipped"/>
                  <input name="toggle"/><output name="signal_out" maxwires="1"
                        displayname="connection.signaloutx~[num]=1" aliases="old_out"/>
                </ConnectionPanel>
              </Item>
              <Item identifier="pump">
                <Pump maxflow="40"/>
                <ConnectionPanel><input name="power_in"/><input name="set_active"/></ConnectionPanel>
              </Item>
              <Item identifier="redwire"><Wire/></Item>
              <Item identifier="door"><Door horizontal="false"/></Item>
              <Item identifier="locker">
                <ItemContainer capacity="2"><Containable items="fuel" excludeditems="spent"/>
                  <SubContainer capacity="1" maxstacksize="1"><Containable items="rod"/></SubContainer>
                </ItemContainer>
                <ItemContainer capacity="1"/>
              </Item>
              <Item identifier="rod" tags="fuel" maxstacksize="2"/>
              <Item identifier="spent" tags="fuel"/>
              <Item identifier="ladder"><Ladder/></Item>
            </Items>""")
        self.catalog = SimpleNamespace(
            definitions={e.get("identifier"): e for e in definitions},
            texts={"connection.signaloutx": "信号_输出_[num]"},
            prefabs={
                e.get("identifier"): dict(
                    identifier=e.get("identifier"),
                    kind="Item",
                    package="设备包",
                    tags=e.get("tags", ""),
                    scale=0.5,
                    width=32,
                    height=16,
                    depth=0.8,
                    color=[255] * 4,
                    resizeX=False,
                    resizeY=False,
                )
                for e in definitions
            },
            key=lambda kind, identifier: identifier.lower(),
        )

    def edit(self, *ops):
        return apply(self.root, self.catalog, list(ops))

    def entity(self, n):
        return self.root.find(f"./*[@ID='{n}']")

    def test_batch_wiring_and_copy(self):
        result = self.edit(
            dict(op="add", identifier="control", x=-32, y=8, **{"as": "a"}),
            dict(op="add", identifier="pump", x=32, y=8, **{"as": "b"}),
            dict(op="set", id="a", component="lightcomponent", index=1, attrs={"IsOn": True}),
            dict(op="set", id="b", component="Pump", attrs={"MaxFlow": 90}),
            {"op": "connect", "from": ["a", "old_out"], "to": ["b", "set_active"], "as": "c"},
            dict(op="move", ids=["b"], dx=16, dy=8),
            dict(op="duplicate", ids=["a", "b"], dx=0, dy=100),
        )
        self.assertEqual(result["aliases"], {"a": 1, "b": 2, "c": 3})
        self.assertEqual(self.root.get("requiredcontentpackages"), "Vanilla, 设备包")
        self.assertEqual(self.entity(1).get("name"), "")
        self.assertIsNone(self.entity(1).find("Body"))
        self.assertEqual(self.entity(1).find("Holdable").get("Attached"), "true")
        self.assertEqual(self.entity(1).findall("LightComponent")[1].get("IsOn"), "true")
        self.assertEqual(describe(self.entity(1), self.catalog)["pins"][1]["label"], "信号_输出_1")
        self.assertEqual(self.entity(2).find("Pump").get("MaxFlow"), "90")
        self.assertEqual(self.entity(2).find("Pump").get("IsOn"), "true")
        self.assertEqual(self.entity(4).find("ConnectionPanel/RequiredItem").get("items"), "screwdriver")
        self.assertEqual(describe(self.entity(3), self.catalog)["nodes"], [[-16, 0], [64, 8]])
        self.assertEqual(describe(self.entity(6), self.catalog)["nodes"], [[-16, 100], [64, 108]])
        self.assertEqual(self.entity(4).find("ConnectionPanel/output/link").attrib, {"w": "6", "i": "0"})
        self.assertEqual(self.entity(5).find("ConnectionPanel/input/link").attrib, {"w": "6", "i": "1"})
        dropped = self.edit(dict(op="remove", ids=[2]))
        self.assertEqual(dropped["deleted"], [2, 3])
        self.assertIsNone(self.entity(1).find("ConnectionPanel/output/link"))
        self.assertIsNotNone(self.entity(4).find("ConnectionPanel/output/link"))

    def test_route_and_legacy_panel_order(self):
        self.edit(dict(op="add", identifier="control"), dict(op="add", identifier="pump"))
        panel = self.entity(2).find("ConnectionPanel")
        panel.remove(list(panel)[-1])
        self.edit(
            {"op": "connect", "from": [1, "signal_out"], "to": [2, "set_active"]},
            dict(op="route", id=3, nodes=[[0, 0], [80, 0.5], [96, -10]]),
            dict(op="set", id=2, attrs={"Scale": 1, "rect": "10,10,32,16"}),
        )
        self.assertEqual(effective_rect(self.entity(2), self.catalog), [10, 10, 64, 32])
        self.assertEqual(describe(self.entity(3), self.catalog)["nodes"], [[0, 0], [80, 0.5], [122, -8]])
        self.assertEqual([pin.get("name") for pin in panel], ["power_in", "set_active"])
        with self.assertRaisesRegex(ValueError, "接满"):
            self.edit({"op": "connect", "from": [1, "signal_out"], "to": [2, "set_active"]})

    def test_coincident_and_thalamus_nodes(self):
        for count in (1, 259):
            with self.subTest(count=count):
                item = ET.SubElement(self.root, "Item", ID=str(count), rect="0,0,42,16")
                ET.SubElement(item, "Wire", nodes=";".join(f"{x};0" for x in range(count)))
                self.edit(dict(op="move", ids=[count], dx=-1, dy=4))
                self.assertEqual(describe(item, self.catalog)["nodes"], [[x - 1, 4] for x in range(count)])

    def test_pin_display_order_does_not_reorder_saved_links(self):
        panel = self.catalog.definitions["control"].find("ConnectionPanel")
        ET.SubElement(panel, "input", name="in_first", displayorderoverride="-1")
        ET.SubElement(panel, "output", name="later", displayorderoverride="5")
        ET.SubElement(panel, "input", name="in_last")
        ET.SubElement(panel, "output", name="before", displayorderoverride="2")
        ET.SubElement(panel, "output", name="out_last")
        self.edit(
            dict(op="add", identifier="control"),
            dict(op="add", identifier="pump"),
            {"op": "connect", "from": [1, "later"], "to": [2, "set_active"]},
        )
        pins = describe(self.entity(1), self.catalog)["pins"]
        self.assertEqual([p["displayOrder"] for p in pins], [0, 0, -1, 5, 1, 2, 6])
        self.assertEqual((pins[3]["name"], pins[3]["wires"]), ("later", [3]))

    def test_rewire_full_source_and_other_device_preserves_wire(self):
        self.edit(
            dict(op="add", identifier="control", x=-32, y=8),
            dict(op="add", identifier="pump", x=48, y=8),
            dict(op="add", identifier="pump", x=96, y=40, attrs={"Scale": 1}),
            {"op": "connect", "from": [1, "signal_out"], "to": [2, "set_active"]},
            dict(op="route", id=4, nodes=[[-13, 1], [16, 72.5], [64, 0]]),
            dict(op="set", id=4, attrs={"SpriteColor": "125,30,22,230", "Layer": "信号"}),
        )
        original = deepcopy(self.entity(4))
        self.entity(1).find("ConnectionPanel/output").set("name", "old_out")
        changed = self.edit({"op": "rewire", "id": 4, "from": [1, "OLD_OUT"], "to": [1, "toggle"]})
        self.assertEqual(changed["changed"], [1])
        self.assertEqual(ET.tostring(self.entity(4)), ET.tostring(original))
        panel = self.entity(1).find("ConnectionPanel")
        self.assertEqual(panel.find("input/link").attrib, {"w": "4", "i": "0"})
        self.assertIsNone(panel.find("output/link"))
        self.entity(3).remove(self.entity(3).find("ConnectionPanel"))
        changed = self.edit({"op": "rewire", "id": 4, "from": [2, "set_active"], "to": [3, "set_active"]})
        self.assertEqual(changed["created"], [])
        self.assertEqual(changed["deleted"], [])
        self.assertEqual(changed["changed"], [2, 3, 4])
        self.root = decode(encode(self.root))
        self.assertEqual(self.entity(4).attrib, original.attrib)
        self.assertEqual(describe(self.entity(4), self.catalog)["nodes"], [[-13, 1], [16, 72.5], [128, 24]])
        self.assertEqual(self.entity(3).find("ConnectionPanel/input/link").attrib, {"w": "4", "i": "1"})
        self.assertIsNone(self.entity(2).find("ConnectionPanel/input/link"))

    def test_rewire_legacy_reversed_order_and_shared_node(self):
        self.edit(
            dict(op="add", identifier="control", x=48, y=8),
            dict(op="add", identifier="pump", x=-32, y=8),
            dict(op="add", identifier="pump", x=112, y=8),
            {"op": "connect", "from": [2, "set_active"], "to": [1, "toggle"]},
        )
        for link in self.root.findall(".//link"):
            del link.attrib["i"]
        self.edit({"op": "rewire", "id": 4, "from": [2, "set_active"], "to": [3, "set_active"]})
        self.assertEqual(self.entity(1).find("ConnectionPanel/input/link").get("i"), "1")
        self.assertEqual(self.entity(3).find("ConnectionPanel/input/link").get("i"), "0")
        self.assertEqual(describe(self.entity(4), self.catalog)["nodes"], [[128, 0], [64, 0]])
        self.edit({"op": "rewire", "id": 4, "from": [3, "set_active"], "to": [1, "signal_out"]})
        self.assertEqual(describe(self.entity(4), self.catalog)["nodes"], [[64, 0]])
        self.edit({"op": "rewire", "id": 4, "from": [1, "toggle"], "to": [2, "set_active"]})
        self.assertEqual(describe(self.entity(4), self.catalog)["nodes"], [[64, 0], [-16, 0]])

    def test_rewire_rejections_leave_original_links_untouched(self):
        self.edit(
            *(dict(op="add", identifier=k) for k in ("control", "pump", "control", "locker", "pump")),
            {"op": "connect", "from": [1, "toggle"], "to": [2, "set_active"]},
            {"op": "connect", "from": [3, "signal_out"], "to": [1, "toggle"]},
            {"op": "connect", "from": [3, "toggle"], "to": [2, "set_active"]},
            dict(op="contain", id=5, container=4, index=1, slot=0),
        )
        before = ET.tostring(self.root)
        for target, reason in (
            ([1, "toggle"], "已连接"),
            ([2, "set_active"], "已连接"),
            ([3, "toggle"], "已连接"),
            ([3, "signal_out"], "接满"),
            ([2, "power_in"], "不能相连"),
            ([5, "set_active"], "容器"),
            ([2, "unknown"], "没有端口"),
        ):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, reason):
                self.edit({"op": "rewire", "id": 6, "from": [1, "toggle"], "to": target})
            self.assertEqual(ET.tostring(self.root), before)
        with self.assertRaisesRegex(ValueError, "没有连接"):
            self.edit({"op": "rewire", "id": 6, "from": [3, "toggle"], "to": [1, "signal_out"]})
        self.assertEqual(ET.tostring(self.root), before)

    def test_containment_slots_and_transfer(self):
        self.edit(
            *(dict(op="add", identifier=key) for key in ("locker", "rod", "rod", "spent")),
            dict(op="contain", id=2, container=1, slot=0),
            dict(op="contain", id=3, container=1, slot=0),
        )
        self.assertEqual(self.entity(1).find("ItemContainer").get("contained"), "2;3,,")
        with self.assertRaisesRegex(ValueError, "不接受"):
            self.edit(dict(op="contain", id=4, container=1, slot=1))
        self.edit(
            dict(op="contain", id=2, container=1, slot=2),
            dict(op="contain", id=3, container=1, index=1, slot=0),
        )
        d = describe(self.entity(1), self.catalog)
        self.assertEqual(d["containers"][0]["slots"], [[], [], [2]])
        self.assertEqual(d["containers"][1]["slots"], [[3]])
        self.assertEqual(d["containers"][0]["rules"][1]["start"], 2)
        self.assertEqual(d["containers"][0]["rules"][0]["accept"][0]["exclude"], ["spent"])
        self.assertEqual(d["contents"], [2, 3])
        with self.assertRaisesRegex(ValueError, "仍有物品"):
            self.edit(dict(op="remove", ids=[1]))
        self.edit(dict(op="duplicate", ids=[1]), dict(op="remove", ids=[1], cascade=True))
        self.assertEqual(describe(self.entity(5), self.catalog)["contents"], [6, 7])
        self.edit(dict(op="contain", id=6, container=None))
        self.assertEqual(describe(self.entity(5), self.catalog)["contents"], [7])

    def test_door_and_waypoint_references(self):
        self.edit(
            dict(op="add", identifier="door"),
            dict(op="add", identifier="ladder"),
            *(dict(op="add", kind="WayPoint", x=x, y=0) for x in [0, 8, 16]),
            *({"op": "link", "from": 4, "to": n} for n in [2, 3, 5, 6]),
            dict(op="move", ids=[1, 2], dx=-16, dy=32),
            dict(op="set", id=1, attrs={"Scale": 1}),
        )
        self.assertEqual(self.entity(2).get("rect"), "-16,32,64,32")
        self.assertEqual(effective_rect(self.entity(4), self.catalog), [0, 0, 16, 16])
        self.assertEqual(links(self.entity(4)), [5, 6])
        self.edit(dict(op="remove", ids=[1, 3, 5]))
        self.assertIsNone(self.entity(2))
        self.assertEqual(
            self.entity(4).attrib, {"ID": "4", "x": "0", "y": "0", "spawn": "Path", "linkedto0": "6"}
        )

    def test_resizing_a_gap_changes_its_axis_unless_specified(self):
        self.edit(dict(op="add", kind="Gap", attrs={"rect": [0, 0, 64, 16]}))
        self.assertEqual(self.entity(1).get("horizontal"), "false")
        for rect, attrs, expected in (
            ([0, 0, 16, 64], {}, "true"),
            ([0, 0, 64, 16], {}, "false"),
            ([0, 0, 16, 64], {}, "true"),
            ([0, 0, 64, 16], {"Horizontal": True}, "true"),
            ([8, 0, 64, 16], {}, "true"),
            ([8, 0, 80, 16], {}, "true"),
            ([8, 0, 16, 16], {}, "true"),
        ):
            with self.subTest(rect=rect, attrs=attrs):
                self.edit(dict(op="set", id=1, attrs={"rect": rect, **attrs}))
                self.assertEqual(self.entity(1).get("horizontal"), expected)

    def test_resizing_a_painted_hull_keeps_cells_in_the_same_row(self):
        paint = {
            "Oxygen": 1536,
            "backgroundsections": "0:255,0,0,255:0.5;4:0,0,255,255:0.5;11:0,255,0,255:1",
        }
        self.edit(dict(op="add", kind="Hull", rect=[0, 0, 64, 48], attrs=paint))
        self.edit(dict(op="set", id=1, attrs={"rect": [0, 0, 32, 32]}))
        hull = decode(encode(self.root))[0]
        self.assertEqual(hull.get("Oxygen"), "512")
        self.assertEqual(hull.get("backgroundsections"), "0:255,0,0,255:0.5;2:0,0,255,255:0.5")
        attrs = {"rect": [0, 0, 48, 48], "Oxygen": 80, "backgroundsections": "8:0,255,0,255:1"}
        self.edit(dict(op="set", id=1, attrs=attrs))
        self.assertEqual(self.entity(1).get("Oxygen"), "80")
        self.assertEqual(self.entity(1).get("backgroundsections"), "8:0,255,0,255:1")
        with self.assertRaisesRegex(ValueError, "分区编号 11"):
            self.edit(dict(op="set", id=1, attrs=paint))

    def test_resizing_a_hull_skips_incomplete_paint_and_repairs_zero_width(self):
        self.root = ET.fromstring("""
            <Submarine>
              <Hull ID="1" rect="0,0,64,48" backgroundsections=";0;1:red;bad:red:1;2:red:x;4:0,0,255,255:1;"/>
              <Hull ID="2" rect="0,0,0,48" Oxygen="0" backgroundsections="0:0,0,255,255:1;"/>
            </Submarine>""")
        self.edit(*(dict(op="set", id=n, attrs={"rect": [0, 0, 32, 32]}) for n in (1, 2)))
        self.assertEqual(self.entity(1).get("backgroundsections"), "2:0,0,255,255:1")
        self.assertEqual(self.entity(2).get("Oxygen"), "1024")
        self.assertFalse(self.entity(2).get("backgroundsections"))

    def test_wires_inside_containers_cannot_be_routed(self):
        self.edit(
            dict(op="add", identifier="locker"),
            dict(op="add", identifier="redwire"),
            dict(op="contain", id=2, container=1, index=1, slot=0),
        )
        route = dict(op="route", id=2, nodes=[[0, 0], [80, -16]])
        with self.assertRaisesRegex(ValueError, "容器"):
            self.edit(route)
        self.assertIsNone(self.entity(2).find("Wire").get("nodes"))
        self.edit(dict(op="contain", id=2, container=None), route)
        self.assertEqual(self.entity(2).find("Wire").get("nodes"), "0;0;80;-16")

    def test_selecting_a_door_gap_keeps_its_door(self):
        self.edit(
            dict(op="add", identifier="door"),
            dict(op="add", identifier="pump"),
            dict(op="add", kind="Gap"),
            dict(op="add", kind="WayPoint"),
            {"op": "link", "from": 1, "to": 4},
            {"op": "link", "from": 3, "to": 2},
            {"op": "link", "from": 5, "to": 2},
        )
        self.assertEqual(self.edit(dict(op="move", id=2, dx=20))["changed"], [1, 2])
        self.assertEqual(self.entity(1).get("rect"), "20,0,32,16")
        self.assertEqual(self.entity(2).get("rect"), "20,0,32,16")
        copied = self.edit(dict(op="duplicate", id=2, dx=10, dy=0))
        self.assertEqual(copied["pasted"], [6])
        self.assertEqual(copied["created"], [6, 7])
        self.assertEqual(links(self.entity(7)), [6])
        self.assertEqual(self.entity(7).get("rect"), "30,0,32,16")
        self.assertEqual(self.edit(dict(op="remove", id=2))["deleted"], [1, 2])
        self.assertEqual(links(self.entity(3)), [])
        self.assertIsNotNone(self.entity(4))
        self.assertIsNone(self.entity(5).get("gap"))

    def test_linked_submarine_owns_its_original_docking_port(self):
        self.root = ET.fromstring("""
            <LinkedSubmarine linkedto="2" originallinkedto="2" originalmyport="2">
                <Item ID="2" rect="0,0,16,16"><DockingPort/></Item>
            </LinkedSubmarine>""")
        self.edit(dict(op="remove", id=2))
        self.assertEqual(self.root.attrib, {"linkedto": "2", "originallinkedto": "2"})
        self.root.set("originalmyport", "1")
        self.assertEqual(self.edit(dict(op="add", kind="Hull"))["created"], [2])

    def test_nested_scope_and_protected_fields(self):
        self.edit(dict(op="add", identifier="pump"))
        self.entity(1).set("linked", "2")
        child = ET.SubElement(
            self.root, "LinkedSubmarine", linkedto="1", originallinkedto="1", originalmyport="1"
        )
        ET.SubElement(child, "Item", ID="1", linked="2")
        self.assertEqual(self.edit(dict(op="add", kind="Hull"))["created"], [3])
        for attr in ("ID", "identifier", "linked", "linkedto0", "contained", "nodes", "a b"):
            with self.assertRaises(ValueError):
                self.edit(dict(op="set", id=1, attrs={attr: 2}))
        self.edit(dict(op="remove", ids=[1]))
        self.assertEqual(child.attrib, {"originalmyport": "1"})
        self.assertEqual(child[0].attrib, {"ID": "1", "linked": "2"})

    def test_integer_metadata_and_tint_formats(self):
        self.edit(dict(op="add", identifier="control"))
        for bad in ("104; ; ; ;", "", " ", "1.5", 0.5, True, [8], 2147483648, -2147483649, "1_000", "NaN"):
            with self.subTest(cargo=bad), self.assertRaisesRegex(ValueError, "货物容量"):
                self.edit(dict(op="meta", attrs={"CargoCapacity": bad}))
        for field, value in (("tier", 4), ("price", "free"), ("recommendedcrewsizemin", 0)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.edit(dict(op="meta", attrs={field: value}))
        for bad in (
            "255,255,; ;255,255", "", "255,255", "0,,0", "1,2,3,", "1,2,3,4,5",
            "1.5,2,3", "256,0,0", "0,0,-1", "0,0,NaN", "#gghh00", "invalid", [1, True, 3],
            "GUI.", "Faction.", "{R:1 G:2 B:3 A:256}",
        ):
            with self.subTest(color=bad), self.assertRaisesRegex(ValueError, "贴图颜色"):
                self.edit(dict(op="set", id=1, attrs={"sPRITEcOLOR": bad}))
        for valid in (
            "0, 255, 0", "255,0,0,0", "1.0,0.5,0.0,1.0", "#123456", "#11223344", "Red",
            "GUI.TextColorNormal", "Faction.coalition", "{R:1 G:2 B:3 A:4}",
        ):
            with self.subTest(color=valid):
                self.edit(dict(op="set", id=1, attrs={"spritecolor": valid}))
                self.assertEqual(self.entity(1).get("SpriteColor"), valid)
                edits._validate_properties(self.root)
        with self.assertRaisesRegex(ValueError, "贴图颜色"):
            self.edit(dict(op="add", identifier="pump", attrs={"SpriteColor": [0, 0, 256]}))

    def test_property_type_depends_on_owner(self):
        self.edit(dict(op="add", identifier="control"))
        item = self.entity(1)
        container = ET.SubElement(item, "ItemContainer", Capacity="5")
        battery = ET.SubElement(item, "PowerContainer", Capacity="5")
        mod = ET.SubElement(item, "CustomDevice", Capacity="5", LightColor="default")
        for component, attrs in (
            ("ItemContainer", {"Capacity": "1.5"}),
            ("PowerContainer", {"Capacity": "inf"}),
            ("LightComponent", {"LightColor": "1;2;3"}),
        ):
            with self.subTest(component=component), self.assertRaises(ValueError):
                self.edit(dict(op="set", id=1, component=component, attrs=attrs))
        self.edit(
            dict(op="set", id=1, component="PowerContainer", attrs={"Capacity": "1.5"}),
            dict(op="set", id=1, component="CustomDevice", attrs={"Capacity": "5;6", "LightColor": "auto"}),
        )
        self.assertEqual(container.get("Capacity"), "5")
        self.assertEqual(battery.get("Capacity"), "1.5")
        self.assertEqual(mod.attrib, {"Capacity": "5;6", "LightColor": "auto"})

    def test_existing_structure_section_and_meta(self):
        wall = ET.SubElement(self.root, "Structure", ID="17", rect="-64,0,128,32", identifier="wall")
        section = ET.SubElement(wall, "section", i="0", damage="40")
        self.edit(
            dict(op="set", id=17, component="section", attrs={"damage": 32.5}),
            dict(op="meta", attrs={"name": "站点模块", "type": "OutpostModule", "flags": "hallway"}),
        )
        self.assertEqual(section.attrib, {"i": "0", "damage": "32.5"})
        self.assertEqual(self.root.get("name"), "站点模块")
        with self.assertRaises(ValueError):
            self.edit(dict(op="set", id=17, component="section", attrs={"i": 99}))
        with self.assertRaises(ValueError):
            self.edit(dict(op="set", id=17, component="section", index=1, attrs={"damage": 10}))

    def test_component_fields_and_mod_extensions(self):
        definition = self.catalog.definitions["pump"]
        definition.set("ModFamily", "A")
        definition.find("Pump").set("ModEfficiency", "2")
        ET.SubElement(definition, "CustomDevice", FrequencyScale="3")
        self.catalog.prefabs["pump"]["isOverride"] = True
        self.edit(dict(op="add", identifier="pump"))
        item = self.entity(1)
        pump = item.find("Pump")
        ET.SubElement(item, "Repairable")
        for args in [
            dict(attrs={"MaxFlow": 120}),
            dict(component="ConnectionPanel", attrs={"MaxFlow": 120}),
            dict(component="Repairable", attrs={"MaxFlow": 120}),
            dict(component="Pump", attrs={"MaxFlo": 120}),
            dict(component="Pump", attrs={"MaxFlow": "bad"}),
            dict(component="", attrs={"MaxFlow": 120}),
            dict(component="Pump", attrs={"MaxFlow": 120, "maxflow": 90}),
            dict(attrs={"Condition": 20}),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.edit(dict(op="set", id=1, **args))
        self.assertEqual(item.get("isoverride"), "true")
        pump.set("SavedExtension", "foo")
        self.edit(
            dict(op="set", id=1, attrs={"ModFamily": "B"}),
            dict(op="set", id=1, component="pump", attrs={"ModEfficiency": 5, "SavedExtension": "bar"}),
            dict(op="set", id=1, component="customdevice", attrs={"FrequencyScale": 4}),
        )
        self.assertEqual(item.get("ModFamily"), "B")
        self.assertEqual(pump.get("ModEfficiency"), "5")
        self.assertEqual(pump.get("SavedExtension"), "bar")
        self.assertEqual(item.find("CustomDevice").get("FrequencyScale"), "4")

    def test_pump_power_switch_uses_one_state(self):
        self.edit(dict(op="add", identifier="pump"))
        pump = self.entity(1).find("Pump")
        pump.set("IsActive", "True")
        self.edit(dict(op="set", id=1, component="Pump", attrs={"ison": False}))
        self.assertEqual((pump.get("IsOn"), pump.get("IsActive")), ("false", "false"))
        self.edit(dict(op="set", id=1, component="Pump", attrs={"isactive": True}))
        self.assertEqual((pump.get("IsOn"), pump.get("IsActive")), ("true", "true"))
        with self.assertRaises(ValueError):
            self.edit(dict(op="set", id=1, component="Pump", attrs={"IsOn": False, "IsActive": True}))

    def test_disconnected_wire_and_shared_node(self):
        self.edit(
            dict(op="add", identifier="control"),
            dict(op="add", identifier="pump"),
            {"op": "connect", "from": [1, "signal_out"], "to": [2, "set_active"]},
        )
        panel = self.entity(2).find("ConnectionPanel")
        port = panel.find("input[@name='set_active']")
        port.remove(port.find("link"))
        panel.set("disconnectedwires", "3")
        self.edit(dict(op="move", id=2, dx=40))
        self.assertEqual(describe(self.entity(3), self.catalog)["nodes"], [[16, -8], [56, -8]])
        self.edit(dict(op="duplicate", ids=[1, 2], dx=0, dy=8))
        self.assertEqual(describe(self.entity(5), self.catalog)["disconnectedWires"], [6])
        self.assertEqual(describe(self.entity(6), self.catalog)["nodes"], [[16, 0], [56, 0]])
        self.assertEqual(self.edit(dict(op="remove", id=4))["deleted"], [4, 6])
        self.assertIsNone(self.entity(5).find("ConnectionPanel").get("disconnectedwires"))
        self.assertEqual(panel.get("disconnectedwires"), "3")

    def test_prefab_alias_and_door_without_saved_component(self):
        aliases = {"old_door": "door", "old_wire": "redwire"}
        self.catalog.key = lambda kind, key: aliases.get(key, key)
        ET.SubElement(self.root, "Item", ID="1", identifier="old_door", rect="0,0,32,16", linked="2")
        ET.SubElement(self.root, "Gap", ID="2", rect="0,0,32,16")
        self.edit(
            dict(op="duplicate", id=1, dx=12, dy=0, **{"as": "d"}),
            dict(op="set", id="d", attrs={"Layer": "舱门"}),
        )
        self.assertEqual(links(self.entity(3)), [4])
        self.assertEqual(self.entity(4).get("rect"), "12,0,32,16")
        self.assertEqual(self.entity(4).get("Layer"), "舱门")
        self.assertEqual(self.edit(dict(op="remove", id=1))["deleted"], [1, 2])
        self.edit(
            dict(op="add", identifier="control"),
            dict(op="add", identifier="pump"),
            {"op": "connect", "from": [5, "OLD_OUT"], "to": [6, "set_active"], "wire": "old_wire"},
        )
        self.assertEqual(self.entity(7).get("identifier"), "redwire")

    def test_delete_then_add_preserves_original_id_reservations(self):
        ET.SubElement(self.root, "WayPoint", ID="1", x="0", y="0", linkedto0="2")
        result = self.edit(dict(op="remove", id=1), dict(op="add", kind="WayPoint"))
        self.assertEqual(result["created"], [3])

    def test_unresolved_references_do_not_rebind(self):
        self.edit(dict(op="add", identifier="locker"), dict(op="add", kind="WayPoint"))
        self.entity(1).find("ItemContainer").set("contained", "3,,")
        self.entity(2).set("gap", "4")
        ET.SubElement(self.entity(1), "ConnectionPanel", disconnectedwires="5")
        self.assertEqual(self.edit(dict(op="add", identifier="redwire"))["created"], [6])
        ET.SubElement(self.root, "WayPoint", ID="65530", linkedto0="65531", x="5", y="7")
        self.assertEqual(self.edit(dict(op="add", kind="Gap"))["created"], [7])

    def test_override_skin_flag_matches_current_definition(self):
        original = self.catalog.prefabs["pump"]
        original["isOverride"] = True
        self.catalog.prefabs["silver"] = dict(
            original, identifier="silver", skinBase="pump", isOverride=False
        )
        self.edit(dict(op="add", identifier="pump"), dict(op="skin", id=1, key="silver"))
        self.assertIsNone(self.entity(1).get("isoverride"))
        self.edit(dict(op="skin", id=1, key=None))
        self.assertEqual(self.entity(1).get("isoverride"), "true")

    def test_existing_override_only_tracks_fields_the_game_resets(self):
        definition = self.catalog.definitions["pump"]
        definition.set("scale", "0.5")
        definition.find("Pump").attrib.update(PowerConsumption="300.0", ModEfficiency="A")
        self.edit(dict(op="add", identifier="pump"))
        item = self.entity(1)
        self.catalog.prefabs["pump"]["isOverride"] = True
        item.find("Pump").set("IsActive", "True")
        result = self.edit(
            dict(op="set", id=1, attrs={"Scale": "0.50", "rect": [12, 0, 32, 16]}),
            dict(op="set", id=1, component="Pump", attrs={"PowerConsumption": 300}),
            dict(op="set", id=1, component="Pump", attrs={"MaxFlow": 120, "IsOn": False}),
            dict(op="set", id=1, component="Pump", attrs={"ModEfficiency": "B"}),
        )
        self.assertNotIn("overrideChanges", result)
        self.assertIsNone(item.get("isoverride"))
        result = self.edit(dict(op="set", id=1, component="pump", attrs={"powerconsumption": 412}))
        self.assertEqual(result["overrideChanges"], [1])
        self.assertEqual(item.get("isoverride"), "true")
        self.assertEqual(item.find("Pump").get("PowerConsumption"), "412")
        self.assertEqual(item.find("Pump").get("ModEfficiency"), "B")
        self.assertNotIn("overrideChanges", self.edit(dict(op="set", id=1, attrs={"Scale": 1})))
        self.catalog.prefabs["pump"]["isOverride"] = False
        result = self.edit(dict(op="set", id=1, attrs={"Scale": 0.8}))
        self.assertEqual(result["overrideChanges"], [1])
        self.assertIsNone(item.get("isoverride"))

    def test_same_field_respects_component_and_mod_scope(self):
        definition = self.catalog.definitions["control"]
        ET.SubElement(definition, "Sonar", Range="800")
        ET.SubElement(definition, "ModDevice", Range="100")
        self.edit(dict(op="add", identifier="control"))
        self.catalog.prefabs["control"]["isOverride"] = True
        for component in ("LightComponent", "ModDevice"):
            result = self.edit(dict(op="set", id=1, component=component, attrs={"Range": 120}))
            self.assertNotIn("overrideChanges", result)
        result = self.edit(dict(op="set", id=1, component="Sonar", attrs={"Range": 120}))
        self.assertEqual(result["overrideChanges"], [1])

    def test_legacy_geometry(self):
        pump = ET.SubElement(self.root, "Item", ID="1", identifier="pump", rect="40,0,0,0")
        gap = ET.SubElement(self.root, "Gap", ID="2", x="2", y="10", width="4", height="12")
        self.edit(dict(op="move", ids=[1, 2], dx=4, dy=-2))
        self.assertEqual(effective_rect(pump, self.catalog), [44, -2, 32, 16])
        self.assertEqual(effective_rect(gap, self.catalog), [6, 8, 4, 12])
        self.edit(dict(op="duplicate", ids=[1, 2], dx=0, dy=10))
        self.assertEqual(effective_rect(self.entity(3), self.catalog), [44, 8, 32, 16])
        self.assertEqual(effective_rect(self.entity(4), self.catalog), [6, 18, 4, 12])

    def test_turret_position_override_and_axis_flips(self):
        prefab = self.catalog.prefabs["control"]
        prefab["turret"] = dict(barrelPos=[12, 6], rotationLimits=[180, 360], baseRotation=0)
        definition = self.catalog.definitions["control"]
        definition.set("Scale", "0.5")
        ET.SubElement(definition, "Turret", BarrelPos="12,6", RotationLimits="180,360")
        self.edit(dict(op="add", identifier="control", x=10, y=20))
        item = self.entity(1)
        turret = item.find("Turret")
        turret.attrib.update(BarrelPos="16,10", BaseRotation="90", RotationLimits="-40,100")
        item.set("Scale", "0.4")
        prefab["isOverride"] = True
        pose = describe(item, self.catalog)["turret"]
        self.assertEqual(pose["barrelPos"], [12, 6])
        self.assertEqual(pose["scale"], 0.5)
        self.assertEqual(pose["limits"], [-40, 100])
        self.assertEqual(pose["baseRotation"], 90)
        self.assertEqual(pose["pivot"], [31, 22])
        self.edit(dict(op="set", id=1, attrs={"flippedx": True}))
        flipped = describe(item, self.catalog)["turret"]
        self.assertEqual(flipped["limits"], [80, 220])
        self.assertEqual(flipped["baseRotation"], -90)
        self.assertEqual(flipped["pivot"], [21, 22])
        self.assertEqual(turret.get("BarrelPos"), "16,10")
        self.assertIsNone(item.get("isoverride"))
        self.edit(dict(op="set", id=1, attrs={"flippedy": True}))
        flipped = describe(item, self.catalog)["turret"]
        self.assertEqual(flipped["limits"], [140, 280])
        self.assertEqual(flipped["baseRotation"], 90)
        self.assertEqual(item.get("Rotation"), turret.get("BaseRotation"))
        self.edit(dict(op="set", id=1, component="Turret", attrs={"BaseRotation": 0}))
        self.assertEqual(item.get("Rotation"), "0")
        self.assertEqual(turret.get("RotationLimits"), "140,280")
        self.edit(dict(op="set", id=1, attrs={"Rotation": 60}))
        self.assertEqual(turret.get("BaseRotation"), "60")
        self.edit(dict(op="set", id=1, component="Turret", attrs=dict(RotationLimits=[0, 360])))
        self.edit(dict(op="set", id=1, attrs={"flippedx": False}))
        self.assertEqual(turret.get("RotationLimits"), "0,360")
        self.edit(dict(op="set", id=1, attrs={"Scale": 0.75}))
        self.assertEqual(effective_rect(item, self.catalog), [10, 20, 48, 24])
        self.assertEqual(describe(item, self.catalog)["turret"]["barrelPos"], [16, 10])

    def test_turret_limit_validation(self):
        self.edit(dict(op="add", identifier="control"))
        turret = ET.SubElement(self.entity(1), "Turret", RotationLimits="120,150")
        for limits in ("0,0", "315,405", [-270, 90], [-12.25, 0], "0.3,360.3"):
            self.edit(dict(op="set", id=1, component="Turret", attrs=dict(rotationlimits=limits)))
            self.assertEqual(
                turret.get("RotationLimits"),
                ",".join(map(str, limits)) if isinstance(limits, list) else limits,
            )
        for limits in ("10", "15,40,50", "NaN,1", [-1, 360], "350,10", "0,inf"):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.edit(dict(op="set", id=1, component="Turret", attrs=dict(RotationLimits=limits)))

    def test_controller_copy_gets_its_own_campaign_identity(self):
        self.edit(dict(op="add", identifier="control"))
        controller = ET.SubElement(self.entity(1), "Controller", PermanentSaveId="-419", Output="on")
        self.edit(dict(op="duplicate", id=1))
        self.assertEqual(controller.get("PermanentSaveId"), "-419")
        self.assertEqual(self.entity(2).find("Controller").attrib, {"Output": "on"})
        with self.assertRaises(ValueError):
            self.edit(dict(op="set", id=1, component="Controller", attrs={"PermanentSaveId": 8}))

    def test_inventory_alias_variant_and_wiring(self):
        aliases = {"legacy_rod": "rod"}
        self.catalog.key = lambda kind, key: aliases.get(key, key)
        self.catalog.prefabs["spent"]["variantOf"] = "rod"
        self.edit(
            *(dict(op="add", identifier=k) for k in ("locker", "rod", "rod", "spent", "control", "pump"))
        )
        self.entity(2).set("identifier", "legacy_rod")
        self.edit(
            dict(op="contain", id=2, container=1, slot=0),
            dict(op="contain", id=3, container=1, slot=0),
            dict(op="contain", id=4, container=1, slot=2),
            dict(op="contain", id=5, container=1, index=1, slot=0),
        )
        self.assertEqual(self.entity(1).find("ItemContainer").get("contained"), "2;3,,4")
        with self.assertRaisesRegex(ValueError, "容器"):
            self.edit({"op": "connect", "from": [5, "signal_out"], "to": [6, "set_active"]})

    def test_directed_legacy_links_and_flora(self):
        self.edit(
            dict(op="add", identifier="pump"),
            dict(op="add", kind="Hull"),
            dict(op="add", kind="WayPoint"),
            dict(op="add", kind="WayPoint"),
        )
        self.entity(3).set("linkedto0", "4")
        flora = ET.SubElement(self.entity(2), "BallastFloraBehavior")
        ET.SubElement(flora, "Branch", ID="1", claimed="1")
        ET.SubElement(flora, "claimedtarget", id="1", branchId="1")
        self.edit(dict(op="duplicate", ids=[1, 2, 3, 4]))
        self.assertEqual(self.entity(6).find(".//Branch").attrib, {"ID": "1", "claimed": "5"})
        self.assertEqual(self.entity(6).find(".//claimedtarget").attrib, {"id": "5", "branchId": "1"})
        self.assertEqual(links(self.entity(7)), [8])
        self.assertEqual(links(self.entity(8)), [])
        self.edit(dict(op="remove", ids=[5, 8]))
        self.assertIsNone(self.entity(6).find(".//claimedtarget"))
        self.assertEqual(self.entity(6).find(".//Branch").attrib, {"ID": "1"})
        self.assertEqual(links(self.entity(7)), [])


GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME))


@unittest.skipUnless((GAME / "Content/Submarines/Dugong.sub").is_file(), "未找到本机游戏")
class InstalledBlueprintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(GAME)

    @unittest.skipUnless(
        os.name == "nt" and shutil.which("pwsh") and (GAME / "Barotrauma.dll").is_file(),
        "需要 PowerShell 7 和已安装的游戏程序集",
    )
    def test_prefab_fields_match_game_assembly(self):
        requested = set(edits._FIELD_NAMES) | set(edits._COMPONENT_FIELDS)
        for names in edits._COMPONENT_EXTRAS.values():
            requested.update(names.lower().split())
        command = r"""
            $ErrorActionPreference = 'Stop'
            $assembly = [Reflection.Assembly]::LoadFrom((Join-Path $env:SUBSTUDIO_GAME 'Barotrauma.dll'))
            $component = $assembly.GetType('Barotrauma.Items.Components.ItemComponent')
            $requested = $env:SUBSTUDIO_FIELDS.Split(' ')
            $fields = @{}
            $textFields = [Collections.Generic.HashSet[string]]::new()
            foreach ($type in $assembly.GetTypes().Where({ $component.IsAssignableFrom($_) })) {
                $names = foreach ($p in $type.GetProperties('Instance,Public')) {
                    $property = [Barotrauma.SerializableProperty]::new($p.DeclaringType.GetProperty($p.Name))
                    $serialize = $property.Attributes.Where({ $_ -is [Barotrauma.Serialize] })
                    if (!$serialize -or !$property.PropertyInfo.CanWrite -or $property.OverridePrefabValues) { continue }
                    if ($p.DeclaringType.Name -eq 'Holdable' -and $p.Name -eq 'Attached') { continue }
                    if ($serialize[0].IsSaveable -eq 'Yes' -or $property.Attributes.Where({ $_ -is [Barotrauma.Editable] }) -or $p.Name -in $requested) {
                        if ($property.PropertyType -in @([string], [Barotrauma.Identifier])) {
                            $null = $textFields.Add($p.Name.ToLowerInvariant())
                        }
                        $p.Name.ToLowerInvariant()
                    }
                }
                $fields[$type.Name.ToLowerInvariant()] = @($names)
            }
            @{fields=$fields; text=@($textFields)} | ConvertTo-Json -Compress -Depth 5
        """
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
            env=dict(os.environ, SUBSTUDIO_GAME=str(GAME), SUBSTUDIO_FIELDS=" ".join(sorted(requested))),
            text=True,
            encoding="utf-8",
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        reflected = json.loads(result.stdout)
        self.assertEqual(set(reflected["text"]), edits._TEXT_FIELDS)
        self.assertEqual(set(reflected["fields"]), set(edits._PREFAB_FIELDS))
        for name, fields in reflected["fields"].items():
            with self.subTest(component=name):
                self.assertEqual(set(fields), edits._PREFAB_FIELDS[name])

    def test_dugong_pump_edit_under_overridden_prefab(self):
        root = decode((GAME / "Content/Submarines/Dugong.sub").read_bytes())
        prefab = self.catalog.prefabs["pump"]
        if not prefab.get("isOverride"):
            self.skipTest("本机没有启用水泵覆盖包")
        original = root.find("Item[@ID='274']")
        self.assertEqual(original.get("identifier"), "pump")
        self.assertIsNone(original.get("isoverride"))
        for args, sync in [
            (dict(attrs={"Scale": 0.7}), True),
            (dict(attrs={"Scale": 0.5, "rect": [1060, -296, 200, 96]}), False),
            (dict(component="Pump", attrs={"PowerConsumption": 412}), True),
            (dict(component="Pump", attrs={"IsOn": False}), False),
            (dict(component="Pump", attrs={"MaxFlow": 720}), False),
        ]:
            with self.subTest(args=args):
                working = deepcopy(root)
                result = apply(working, self.catalog, [dict(op="set", id=274, **args)])
                item = working.find("Item[@ID='274']")
                self.assertEqual(item.get("isoverride"), "true" if sync else None)
                self.assertEqual(result.get("overrideChanges"), [274] if sync else None)
                if "MaxFlow" in args["attrs"]:
                    self.assertEqual(item.find("Pump").get("MaxFlow"), "720")
                    item.find("Pump").set("MaxFlow", original.find("Pump").get("MaxFlow"))
                    self.assertEqual(ET.tostring(working), ET.tostring(root))

    def test_barsuk_turret_limits_roundtrip(self):
        root = decode((GAME / "Content/Submarines/Barsuk.sub").read_bytes())
        item = root.find("Item[@ID='4']")
        pose = describe(item, self.catalog)["turret"]
        self.assertEqual(pose["limits"], [161.51106, 356.83768])
        self.assertEqual(pose["pivot"], [-699, 432])
        original = deepcopy(item)
        result = apply(
            root,
            self.catalog,
            [dict(op="set", id=4, component="Turret", attrs={"RotationLimits": [315, 405]})],
        )
        self.assertNotIn("overrideChanges", result)
        restored = decode(encode(root)).find("Item[@ID='4']")
        self.assertEqual(describe(restored, self.catalog)["turret"]["limits"], [315, 405])
        self.assertEqual(restored.attrib, original.attrib)
        before, after = (dict(e.find("Turret").attrib) for e in [original, restored])
        before["RotationLimits"] = "315,405"
        self.assertEqual(after, before)

    def test_copy_real_submarine(self):
        catalog = self.catalog
        root = decode((GAME / "Content/Submarines/Dugong.sub").read_bytes())
        ids = [int(e.get("ID")) for e in root if e.get("ID")]
        added = apply(root, catalog, [dict(op="duplicate", ids=ids, dx=4096, dy=0)])["created"]
        self.assertEqual(len(added), len(ids))
        apply(root, catalog, [dict(op="remove", ids=ids, cascade=True)])
        result = decode(encode(root))
        remapped = set(added)
        for e in result:
            d = describe(e, catalog)
            self.assertTrue(remapped.issuperset(links(e) + d["contents"]))
            for p in d["pins"]:
                self.assertTrue(remapped.issuperset(p["wires"]))

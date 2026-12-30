import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from blueprint import decode, encode
from catalog import Catalog
from edits import apply, describe, slot_capacity


class StackTests(unittest.TestCase):
    def setUp(self):
        game = Path(self.enterContext(TemporaryDirectory()))
        (game / "config_player.xml").write_text(
            '<config><contentpackages><corepackage path="Vanilla.xml"/>'
            '<regularpackages><package path="mod.xml"/></regularpackages></contentpackages></config>'
        )
        for name in ("Vanilla", "mod"):
            (game / f"{name}.xml").write_text(
                f'<contentpackage name="{name}"><Item file="{name}_items.xml"/></contentpackage>'
            )
        (game / "Vanilla_items.xml").write_text("""
            <Items>
              <Item identifier="locker">
                <Sprite sourcerect="0,0,24,32"/>
                <ItemContainer capacity="2"><Containable items="small"/>
                  <SubContainer maxstacksize="2"><Containable items="rod"/></SubContainer>
                </ItemContainer>
                <ItemContainer capacity="1" maxstacksize="6"/>
              </Item>
              <Item identifier="toolbox"><Sprite sourcerect="0,0,12,8"/><MeleeWeapon/><ItemContainer/></Item>
              <Item identifier="wallbox"><Sprite sourcerect="0,0,24,24"/><Holdable attachable="true"/><ItemContainer/></Item>
              <Item identifier="belt"><Sprite sourcerect="0,0,12,12"/><Wearable/><ItemContainer/></Item>
              <Item identifier="rod" tags="small" maxstacksize="8" maxstacksizecharacterinventory="3">
                <Quality/>
              </Item>
              <Item identifier="fuel" variantof="rod" MaxStackSize="*2" maxstacksizeholdableorwearableinventory="1"/>
              <Item identifier="shell" tags="small" maxstacksize="32"/>
              <Item identifier="tool" tags="small"/>
            </Items>""")
        (game / "mod_items.xml").write_text("""
            <Items>
              <Override>
                <Item identifier="rod" aliases="oldrod" tags="small" maxstacksize="32"
                      maxstacksizecharacterinventory="8"><Sprite sourcerect="0,0,8,16"/><Quality/></Item>
                <Item identifier="shell" tags="small" maxstacksize="4"/>
                <Item identifier="tool" tags="small" maxstacksize="10"/>
              </Override>
              <Item identifier="custom" tags="small" maxstacksize="5"><Sprite sourcerect="0,0,8,8"/></Item>
              <Item identifier="bulk" tags="small" maxstacksize="100"/>
            </Items>""")
        self.catalog = Catalog(game)
        self.root = ET.Element("Submarine", name="库存")
        self.edit(
            *(dict(op="add", identifier=k, x=40, y=30) for k in ("locker", "toolbox", "wallbox", "belt"))
        )

    def edit(self, *operations):
        return apply(self.root, self.catalog, list(operations))

    def room(self, identifier="rod", container=1, slot=0, index=0):
        return slot_capacity(
            self.root,
            self.catalog,
            dict(
                identifier=identifier,
                container=container,
                index=index,
                slot=slot,
            ),
        )

    def test_stock_roundtrip_top_up_and_move_at_limit(self):
        op = dict(op="stock", container=1, slot=0, identifier="oldrod")
        first = self.edit(dict(op, count=5))
        self.assertEqual(first["changed"], [1])
        self.assertEqual(self.room()["remaining"], 3)
        extra = self.edit(dict(op, count=3))
        self.root = decode(encode(self.root))
        ids = describe(self.root[0], self.catalog)["containers"][0]["slots"][0]
        self.assertEqual(ids, first["created"] + extra["created"])
        self.assertEqual(len(set(ids)), 8)
        self.assertEqual(self.root.get("requiredcontentpackages"), "Vanilla, mod")
        for n in ids:
            item = self.root.find(f"Item[@ID='{n}']")
            self.assertEqual(item.get("identifier"), "rod")
            self.assertEqual(item.get("rect"), "48,22,8,16")
            self.assertIsNotNone(item.find("Quality"))
        self.assertEqual(self.room()["remaining"], 0)
        added = self.edit(dict(op="stock", identifier="rod", container=1, slot=1, count=1))["created"][0]
        before = ET.tostring(self.root)
        with self.assertRaisesRegex(ValueError, "堆叠上限"):
            self.edit(dict(op="contain", id=added, container=1, slot=0))
        self.assertEqual(ET.tostring(self.root), before)

    def test_limits_follow_location_and_vanilla_variants(self):
        self.assertEqual([self.room(container=n)["limit"] for n in range(1, 5)], [8, 3, 8, 3])
        self.assertEqual(self.room("fuel")["limit"], 16)
        self.assertEqual(self.room("fuel", container=2)["limit"], 1)
        self.assertEqual(self.room("shell")["limit"], 4)
        self.assertEqual(self.room("tool")["limit"], 1)
        self.assertEqual(self.room("bulk")["limit"], 63)
        self.assertEqual(self.room(slot=2)["limit"], 2)
        self.assertEqual(self.room(index=1)["limit"], 6)
        with self.assertRaisesRegex(ValueError, "不接受"):
            self.room("shell", slot=2)
        self.catalog.prefabs["skin"] = dict(self.catalog.prefabs["rod"], identifier="skin", skinBase="rod")
        self.catalog.definitions["skin"] = self.catalog.definitions["rod"]
        self.assertEqual(self.room("skin")["limit"], 8)

    def test_read_only_preview_and_component_specific_bonus(self):
        locker = self.root[0]
        locker.remove(locker.findall("ItemContainer")[1])
        locker[0].set("ExtraStackSize", "4")
        before = ET.tostring(self.root)
        self.assertEqual(self.room("custom")["limit"], 9)
        self.assertEqual(self.room("rod")["limit"], 8)
        self.assertEqual(self.room("custom", index=1)["limit"], 5)
        self.assertEqual(ET.tostring(self.root), before)
        self.edit(dict(op="stock", container=1, index=1, slot=0, identifier="custom", count=5))
        self.assertEqual(self.room("custom", index=1)["remaining"], 0)

    def test_invalid_count_and_preexisting_excess_leave_inventory_unchanged(self):
        op = dict(op="stock", container=1, slot=0, identifier="rod")
        before = ET.tostring(self.root)
        for count in (0, -1, True, 1.5, 9):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.edit(dict(op, count=count))
            self.assertEqual(ET.tostring(self.root), before)
        ids = self.edit(*(dict(op="add", identifier="rod") for _ in range(10)))["created"]
        self.root[0][0].set("contained", ";".join(map(str, ids)))
        before = ET.tostring(self.root)
        self.assertEqual((self.room()["used"], self.room()["remaining"]), (10, 0))
        with self.assertRaisesRegex(ValueError, "堆叠上限"):
            self.edit(dict(op, count=1))
        self.assertEqual(ET.tostring(self.root), before)

    def test_quality_and_condition_for_new_and_existing_items(self):
        self.edit(dict(op="stock", container=1, slot=0, identifier="rod", count=1))
        first = self.root[-1]
        first.find("Quality").set("QualityLevel", "1")
        with self.assertRaisesRegex(ValueError, "品质"):
            self.room()
        first.find("Quality").set("QualityLevel", "0")
        first.set("conditionpercentage", "50")
        with self.assertRaisesRegex(ValueError, "耐久度"):
            self.room()
        first.set("conditionpercentage", "0")
        with self.assertRaisesRegex(ValueError, "耐久度"):
            self.edit(dict(op="stock", container=1, slot=0, identifier="rod", count=1))
        other = self.edit(dict(op="add", identifier="rod", attrs={"conditionpercentage": 0}))["created"][0]
        move = dict(id=other, container=1, slot=0)
        self.assertEqual(slot_capacity(self.root, self.catalog, move)["remaining"], 7)
        self.edit(dict(op="contain", **move))
        self.assertTrue(slot_capacity(self.root, self.catalog, move)["alreadyContained"])
        self.assertEqual(describe(self.root[0], self.catalog)["containers"][0]["slots"][0], [5, other])

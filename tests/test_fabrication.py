import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from catalog import Catalog
from fabrication import preview
from scene import Scene
from tests import test_editor as editor


class FabricationTests(unittest.TestCase):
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
            <Item identifier="bench" tags="fabricator"><Fabricator fabricationspeed="2"/>
              <ItemContainer capacity="3"/><ItemContainer capacity="1"/></Item>
            <Item identifier="recycler" tags="deconstructor"><Deconstructor deconstructitemssimultaneously="true"/>
              <ItemContainer capacity="3"/><ItemContainer capacity="2"/></Item>
            <Item identifier="locker"><ItemContainer capacity="3"/></Item>
            <Item identifier="iron" tags="metal"><Deconstruct time="5">
              <Item identifier="dust" amount="2"/><Item identifier="copper" mincondition=".5"/>
            </Deconstruct></Item>
            <Item identifier="copper" tags="metal"/>
            <Item identifier="dust"/>
            <Item identifier="rod"><Fabricate><RequiredItem identifier="dust" count="20"/></Fabricate></Item>
            <Item identifier="medicine"><Fabricate suitablefabricators="pharmacy"/></Item>
            <Item identifier="unknowninput"><Fabricate><RequiredItem identifier="missing"/></Fabricate></Item>
            <Item identifier="wrongmachine">
              <Deconstruct requireddeconstructor="separator"><Item identifier="dust"/></Deconstruct>
            </Item>
          </Items>""")
        (game / "mod_items.xml").write_text("""
          <Items>
            <Override>
              <Item identifier="rod">
                <Fabricate suitablefabricators="fabricator" amount="3" requiredtime="12" requiresrecipe="true">
                  <RequiredSkill identifier="mechanical" level="20"/>
                  <RequiredItem tag="metal"/>
                  <RequiredItem identifier="iron"/><RequiredItem identifier="iron"/>
                </Fabricate>
                <Fabricate suitablefabricators="bench" hidefornontraitors="true">
                  <RequiredItem identifier="iron" count="3"/>
                </Fabricate>
              </Item>
            </Override>
            <Item identifier="dustpack"><Fabricate suitablefabricators="bench"><RequiredItem identifier="iron"
              amount="1" mincondition="0.1" maxcondition="0.3" usecondition="false"/></Fabricate></Item>
            <Item identifier="scrap" health="200">
              <Deconstruct time="9" chooserandom="true" amount="1">
                <Item identifier="iron" amount="2" copycondition="true" commonness=".25" requiredotheritem="metal"/>
                <Item identifier="copper" mincondition=".5" commonness=".75" requiredotheritem="metal"/>
                <Item identifier="dust" requiredotheritem="metal" activatebuttontext="test"
                  infotext="test.ready" infotextonotheritemmissing="test.missing"/>
                <Item identifier="dust" requireddeconstructor="separator"/>
              </Deconstruct>
            </Item>
          </Items>""")
        self.game = game
        self.root = ET.fromstring("""
          <Submarine name="Recipe test">
            <Item ID="1" identifier="bench" rect="0,16,16,16" linked="2,3">
              <Fabricator/><ItemContainer contained="4,,"/><ItemContainer contained="5"/></Item>
            <Item ID="2" identifier="locker" rect="16,16,16,16"><ItemContainer contained="6,8,"/></Item>
            <Item ID="3" identifier="recycler" rect="32,16,16,16"><Deconstructor/>
              <ItemContainer contained="9,11,"/><ItemContainer contained="10,"/></Item>
            <Item ID="4" identifier="iron" rect="0,0,1,1"/>
            <Item ID="5" identifier="iron" rect="0,0,1,1"/>
            <Item ID="6" identifier="locker" rect="0,0,1,1"><ItemContainer contained="7,,"/></Item>
            <Item ID="7" identifier="copper" rect="0,0,1,1"/>
            <Item ID="8" identifier="iron" rect="0,0,1,1" conditionpercentage="20"/>
            <Item ID="9" identifier="iron" rect="0,0,1,1"/>
            <Item ID="10" identifier="iron" rect="0,0,1,1"/>
            <Item ID="11" identifier="scrap" rect="0,0,1,1" condition="80"/>
          </Submarine>""")
        self.catalog = Catalog(game)
        self.scene = Scene(self.root, self.catalog)

    def test_linked_stock_and_non_overlapping_ingredients(self):
        before = ET.tostring(self.root)
        result = preview(self.scene, {"id": 1, "q": "rod"})
        self.assertEqual([(s["id"], s["index"]) for s in result["sources"]], [(1, 0), (2, 0), (3, 1)])
        first = result["selected"]
        self.assertEqual(first["package"], "mod")
        self.assertEqual(first["seconds"], 6)
        self.assertEqual(first["amount"], 3)
        self.assertTrue(first["requiresRecipe"])
        self.assertEqual(first["skills"][0]["level"], 20)
        iron, metal = first["ingredients"]
        self.assertEqual(iron["ids"], [4, 10])
        self.assertEqual(iron["outsideCondition"], 1)
        self.assertEqual(metal["ids"], [7])
        self.assertEqual(metal["choices"], 2)
        self.assertEqual(result["readyCount"], 1)
        self.assertEqual(ET.tostring(self.root), before)
        second = preview(self.scene, {"id": 1, "key": "rod:2", "limit": 1})
        self.assertEqual(second["items"][0]["key"], "rod:2")
        self.assertTrue(second["selected"]["hideForNonTraitors"])
        self.assertEqual(second["selected"]["ingredients"][0]["missing"], 1)

    def test_filters_and_reloading_effective_definitions(self):
        items = preview(self.scene, {"id": 1, "ready": True})["items"]
        self.assertEqual({r["key"] for r in items}, {"rod", "dustpack"})
        detail = preview(self.scene, {"id": 1, "q": "dustpack"})["selected"]["ingredients"][0]
        self.assertEqual(detail["ids"], [8])
        self.assertFalse(detail["useCondition"])
        core = Scene(self.root, Catalog(self.game, regular_paths=[]))
        vanilla = preview(core, {"id": 1})["items"]
        self.assertEqual([a["key"] for a in vanilla], ["rod"])
        self.assertEqual(vanilla[0]["package"], "Vanilla")
        self.assertIsNone(preview(core, {"id": 1, "q": "rod", "ready": True})["selected"])
        self.assertIsNone(preview(core, {"id": 1, "key": "rod:2"})["selected"])
        with self.assertRaisesRegex(ValueError, "加工台"):
            preview(self.scene, {"id": 2})

    def test_machine_price_matches_item_amount_and_original_cost(self):
        (self.game / "Vanilla_items.xml").write_text("""
          <Items>
            <Item identifier="bench"><Fabricator/><ItemContainer/><ItemContainer/></Item>
            <Item identifier="token">
              <Fabricate suitablefabricators="bench" amount="1" requiredmoney="80"/>
              <Fabricate suitablefabricators="bench" amount="2" requiredmoney="80"/>
              <Fabricate suitablefabricators="bench" amount="2" requiredmoney="90"/>
              <Fabricate suitablefabricators="bench" amount="3" requiredmoney="80"/>
            </Item>
          </Items>""", encoding="utf-8")
        (self.game / "mod.xml").write_text(
            '<contentpackage name="Kiosk"><Other file="%ModDir%/offers.tsv"/>'
            '<Other file="%ModDir%/Machines.tsv"/></contentpackage>', encoding="utf-8"
        )
        (self.game / "Machines.tsv").write_text("标识符\t数量\t售价\t库存\ntoken\t2\t90\t21\n", encoding="utf-8")
        table = self.game / "offers.tsv"
        header = "标识符\t数量\t配方原价\t实付总价\n"
        table.write_text(header + "TOKEN\t1\t80\t12\ntoken\t2\t80\t20\ntoken\t3\t80\t0\n", encoding="utf-8-sig")

        def costs(paths):
            cat = Catalog(self.game, regular_paths=paths)
            scene = Scene(self.root, cat)
            rows = preview(scene, {"id": 1, "q": "token"})["items"]
            for row in rows:
                detail = preview(scene, {"id": 1, "key": row["key"]})["selected"]
                self.assertEqual(row["requiredMoney"], detail["requiredMoney"])
            return [row["requiredMoney"] for row in rows]

        self.assertEqual(costs(None), [12, 20, 90, 0])
        self.assertEqual(costs([]), [80, 80, 90, 80])
        table.write_text(header + "token\t2\t90\t43\n", encoding="utf-8")
        self.assertEqual(costs(None), [80, 80, 43, 80])
        (self.game / "extra.xml").write_text(
            '<contentpackage name="Extra"><Dependency identifier="base" names="Kiosk"/>'
            '<FileGroup><Conditional dependencies="base"/><Other File="prices.csv"/></FileGroup>'
            '</contentpackage>', encoding="utf-8"
        )
        (self.game / "prices.csv").write_text("final_price,amount,required_money,identifier\n33,2,90,token\n")
        paths = [self.game / "extra.xml", self.game / "mod.xml"]
        self.assertEqual(costs(paths[:1]), [80, 80, 90, 80])
        self.assertEqual(costs(paths), [80, 80, 33, 80])
        self.assertEqual(costs(paths[::-1]), [80, 80, 43, 80])

    def test_deconstruction_conditions_and_random_outputs(self):
        result = preview(self.scene, {"id": 3, "key": "scrap"})
        self.assertEqual({a["identifier"] for a in result["items"]}, {"iron", "scrap"})
        selected = result["selected"]
        self.assertEqual(selected["randomCount"], 1)
        self.assertEqual(selected["inputId"], 11)
        iron, copper, dust = selected["products"]
        self.assertEqual((iron["outMin"], iron["outMax"], iron["amount"]), (40, 40, 2))
        self.assertEqual((iron["weight"], copper["weight"]), (0.25, 0.75))
        self.assertFalse(copper["eligible"])
        self.assertEqual(dust["otherIds"], [9])
        self.root[2].find("ItemContainer").set("contained", ",11,")
        updated = preview(Scene(self.root, self.catalog), {"id": 3, "key": "scrap"})
        self.assertFalse(updated["selected"]["products"][2]["eligible"])

    def test_loaded_totals_follow_inventory_even_during_search(self):
        self.root[1].find("ItemContainer").set("contained", "6,,")
        self.root[2].find("ItemContainer").set("contained", "9,8,11")
        scene = Scene(self.root, self.catalog)
        result = preview(scene, {"id": 3, "q": "scrap"})
        self.assertEqual(result["selected"]["key"], "scrap")
        self.assertTrue(result["randomOutput"])
        self.assertEqual({r["identifier"]: r["amount"] for r in result["outputs"]}, {"dust": 4, "copper": 1})
        self.assertEqual(preview(scene, {"id": 3, "q": "absent"})["outputs"], result["outputs"])

    def test_hidden_outputs_use_localized_device_and_recipe_info(self):
        self.root[2].find("Deconstructor").attrib.update(ShowOutput="false", InfoText="test.empty")
        self.catalog.texts.update(
            {
                "test.empty": "Insert material",
                "test.ready": "Ready",
                "test.missing": "Add [itemname]",
                "entityname.metal": "Metal",
            }
        )
        for inputs, info in [(",,", "Insert material"), (",11,", "Add Metal"), ("9,11,", "Ready")]:
            self.root[2].find("ItemContainer").set("contained", inputs)
            result = preview(Scene(self.root, self.catalog), {"id": 3, "q": "iron"})
            self.assertFalse(result["showOutput"])
            self.assertEqual(result["outputs"], [])
            self.assertFalse(result["randomOutput"])
            self.assertEqual(result["infoText"], info)


@unittest.skipIf(
    getattr(editor.EditorTests, "__unittest_skip__", False)
    or not (editor.GAME / "Content/Submarines/Orca.sub").is_file(),
    "需要虎鲸级蓝图。",
)
class FabricationUITests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    edit = editor.EditorTests.edit
    wait_state = editor.EditorTests.wait_state

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 900})
        self.errors = []
        self.addCleanup(self.assertEqual, self.errors, [])
        self.addCleanup(self.context.close)
        self.page = editor.EditorTests.window(self, "?agent=1")
        ships = self.call("library", source="vanilla", kind="Player", q="Orca")["items"]
        self.call("open", key=next(s["key"] for s in ships if s["file"] == "Orca.sub"), discard=True)
        self.page.evaluate("SubStudio.ready()")
        self.panel = self.page.locator("#device")

    def use(self, item_id):
        self.call("focus", ids=[item_id], mode="design")
        self.page.mouse.move(4, 4)
        self.page.locator("#board").focus()
        self.page.keyboard.press("e")
        self.panel.locator("[data-recipe]").first.wait_for()

    def test_stock_and_browser_match_agent_inspection(self):
        p = self.page
        self.use(14)
        self.panel.locator("[data-fab-q]").fill("steel")
        self.panel.locator("[data-fab-part=iron]").filter(has_text="0 / 2").wait_for()
        p.evaluate("() => { for (let i=0; i<2; i++) window.dispatchEvent(new Event('resize')) }")
        self.panel.locator("[data-recipe=steel]").wait_for()
        self.assertEqual(self.panel.locator("[data-fab-q]").input_value(), "steel")
        self.panel.locator('[data-device-id="14"] [data-device="pins"]').click()
        self.panel.locator('[data-device-id="14"] [data-device="control"]').click()
        self.panel.locator("[data-fab-part=iron]").filter(has_text="0 / 2").wait_for()
        self.assertEqual(self.panel.locator("[data-fab-q]").input_value(), "steel")
        self.assertEqual(self.panel.locator(".device-unit").count(), 2)
        self.assertEqual(
            self.call("inspect", id=14, recipes=True, recipe="steel")["fabrication"]["selected"]["key"],
            "steel",
        )
        self.call(
            "edit",
            dryRun=False,
            operations=[
                {"op": "stock", "container": 13, "index": 0, "slot": 0, "identifier": "iron", "count": 2},
                {"op": "stock", "container": 13, "index": 0, "slot": 1, "identifier": "carbon", "count": 1},
            ],
        )
        self.panel.locator("[data-fab-part=iron]").filter(has_text="2 / 2").wait_for()
        self.panel.locator("[data-fab-ready]").click()
        self.panel.locator("[data-recipe=steel] .icon").wait_for()
        self.panel.locator("[data-fab-part=iron]").click()
        self.assertEqual(p.locator("#part-search").input_value(), "iron")
        with self.edit():
            source = self.panel.locator('[data-device-id="13"] .slot[data-slot="0"]')
            target = self.panel.locator('[data-device-id="14"] .slot[data-index="0"][data-slot="1"]')
            source.drag_to(target)
            p.locator("#confirm").click()
        self.panel.locator('[data-device-id="14"] .fab-stock').wait_for()
        self.assertEqual(self.panel.locator("[data-fab-q]").input_value(), "steel")
        self.assertIn("2 / 2", self.panel.locator("[data-fab-part=iron]").inner_text())
        recipe = self.call("inspect", id=14, recipes=True, recipe="steel")["fabrication"]["selected"]
        iron = next(row for row in recipe["ingredients"] if row["identifier"] == "iron")
        self.assertEqual(iron["sources"], {"13": 1, "14": 1})
        self.assertTrue(recipe["ready"])

    def test_deconstructor_follows_inserted_item_without_consuming_it(self):
        self.use(282)
        self.call(
            "edit",
            dryRun=False,
            operations=[
                {"op": "stock", "container": 282, "index": 0, "slot": 0, "identifier": "steel", "count": 2}
            ],
        )
        revision = self.state()["revision"]
        self.panel.locator("[data-recipe=steel][aria-pressed=true]").wait_for()
        self.assertTrue(self.panel.locator("[data-fab-part=carbon]").is_visible())
        self.assertTrue(self.panel.locator("[data-fab-part=iron]").is_visible())
        self.assertEqual(self.panel.locator("[data-fab-output=iron] b").inner_text(), "×2")
        self.assertEqual(self.panel.locator("[data-fab-output=carbon] b").inner_text(), "×2")
        self.panel.locator("[data-fab-q]").fill("scrap")
        self.panel.locator(".fab-subhead").filter(has_text="随机产出").wait_for()
        self.assertEqual(self.state()["revision"], revision)
        bins = self.call("inspect", id=282)["items"][0]["containers"]
        self.assertEqual(len(bins[0]["slots"][0]), 2)
        self.assertFalse(any(bins[1]["slots"]))

    def test_research_station_shows_instructions_instead_of_output(self):
        station = self.call(
            "edit",
            dryRun=False,
            operations=[{"op": "add", "identifier": "op_researchterminal", "x": 0, "y": 1100}],
        )["result"]["created"][0]
        self.use(station)
        info = self.panel.locator(".fab-info")
        info.wait_for()
        empty = info.inner_text()
        self.assertTrue(empty)
        self.assertEqual(self.panel.locator(".fab-part").count(), 0)
        self.call(
            "edit",
            dryRun=False,
            operations=[
                {
                    "op": "stock",
                    "container": station,
                    "slot": slot,
                    "identifier": "geneticmaterialcrawler",
                    "count": 1,
                }
                for slot in range(2)
            ],
        )
        self.panel.locator("[data-recipe=geneticmaterialcrawler][aria-pressed=true]").wait_for()
        self.assertNotIn("[type]", self.panel.locator(".fab-result").inner_text())
        self.assertTrue(info.inner_text())
        self.assertNotEqual(info.inner_text(), empty)
        self.assertEqual(self.panel.locator(".fab-part, [data-fab-output]").count(), 0)

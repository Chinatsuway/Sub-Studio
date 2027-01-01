import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from blueprint import decode, encode
from catalog import Catalog
from edits import apply
from scene import Scene
from tests import test_editor as editor


class WeaponSettingsTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(TemporaryDirectory()))
        (home / "config_player.xml").write_text(
            '<config><contentpackages><corepackage path="core.xml"/></contentpackages></config>'
        )
        (home / "core.xml").write_text(
            '<contentpackage name="Core"><Item file="items.xml"/><Structure file="walls.xml"/>'
            '<UpgradeModules file="upgrades.xml"/></contentpackage>'
        )
        (home / "items.xml").write_text("""
            <Items>
              <Item identifier="gun" tags="turret"><Turret reload="0.4" maxchargetime="1"/></Item>
              <Item identifier="pistol"><RangedWeapon reload="0.5"/></Item>
              <Item identifier="power" allowedupgrades="mechanical"><ElectricalDischarger/></Item>
            </Items>""")
        (home / "walls.xml").write_text('<Structures><Structure identifier="hull" body="true"/></Structures>')
        (home / "upgrades.xml").write_text("""
            <UpgradeModules>
              <UpgradeCategory identifier="weapons" items="turret"/>
              <UpgradeCategory identifier="mechanical"/>
              <UpgradeCategory identifier="walls" wallupgrade="true"/>
              <UpgradeModule identifier="efficiency" categories="weapons,mechanical"/>
              <UpgradeModule identifier="plating" categories="walls"/>
            </UpgradeModules>""")
        self.home = home
        self.catalog = Catalog(home)
        self.root = ET.fromstring("""
            <Submarine name="Test">
              <Item ID="1" identifier="gun" rect="0,0,50,50"><Turret Reload="0.7"/></Item>
              <Item ID="2" identifier="pistol" rect="50,0,40,10"/>
              <Item ID="3" identifier="power" rect="50,10,40,10"><ElectricalDischarger/></Item>
              <Structure ID="4" identifier="hull" rect="0,100,100,10"/>
            </Submarine>""")

    def inspect(self, n):
        return Scene(self.root, self.catalog).inspect(n)

    def test_timing_and_blocked_upgrades_round_trip(self):
        original = encode(self.root)
        self.assertEqual(self.inspect(1)["components"][0]["firing"], {
            "MaxChargeTime": "1", "Reload": "0.7", "ShotsPerBurst": "1", "DelayBetweenBursts": "0"
        })
        self.assertEqual(self.inspect(2)["components"][0]["firing"], {"MaxChargeTime": "0"})
        self.assertEqual(self.inspect(3)["upgradeCategories"][0]["id"], "mechanical")
        self.assertEqual(self.inspect(4)["upgradeCategories"][0]["upgrades"][0]["id"], "plating")
        self.assertEqual(encode(self.root), original)
        apply(self.root, self.catalog, [
            dict(op="set", id=1, component="Turret",
                 attrs=dict(MaxChargeTime=0, Reload=0.25, ShotsPerBurst=2, DelayBetweenBursts=0.125)),
            dict(op="set", id=1, attrs=dict(DisallowedUpgrades=["weapons", "custom"])),
            dict(op="set", id=2, component="RangedWeapon", attrs=dict(MaxChargeTime=0.5)),
            dict(op="set", id=4, attrs=dict(DisallowedUpgrades="plating")),
        ])
        self.root = decode(encode(self.root))
        self.assertEqual(self.inspect(1)["components"][0]["firing"], {
            "MaxChargeTime": "0", "Reload": "0.25", "ShotsPerBurst": "2", "DelayBetweenBursts": "0.125"
        })
        self.assertEqual(self.inspect(1)["attrs"]["DisallowedUpgrades"], "weapons,custom")
        self.assertEqual(self.inspect(2)["components"][0]["firing"]["MaxChargeTime"], "0.5")
        self.assertEqual(self.inspect(4)["attrs"]["DisallowedUpgrades"], "plating")

    def test_mod_defaults_and_categories(self):
        mod = self.home / "mod.xml"
        mod.write_text('<contentpackage name="Mod"><UpgradeModules file="extra.xml"/><Item file="gun.xml"/></contentpackage>')
        (self.home / "extra.xml").write_text("""
            <UpgradeModules>
              <Override><UpgradeModule identifier="efficiency" name="New" categories="weapons"/></Override>
              <UpgradeModule identifier="speed" categories="weapons"/>
            </UpgradeModules>""")
        (self.home / "gun.xml").write_text("""
            <Override><Item identifier="gun" tags="turret"><Turret reload="2"/></Item></Override>""")
        self.catalog = Catalog(self.home, regular_paths=[mod])
        gun = self.inspect(1)
        self.assertEqual(gun["components"][0]["firing"]["Reload"], "2")
        self.assertEqual([m["name"] for m in gun["upgradeCategories"][0]["upgrades"]], ["New", "speed"])
        self.assertNotIn("upgradeCategories", self.inspect(3))
        apply(self.root, self.catalog, [dict(op="set", id=1, component="Turret", attrs={"Reload": 0.7})])
        self.assertEqual(self.inspect(1)["components"][0]["firing"]["Reload"], "0.7")

    def test_firing_limits(self):
        for key, value in [("MaxChargeTime", -1), ("Reload", 1001), ("ShotsPerBurst", 1.5),
                           ("ShotsPerBurst", 0), ("DelayBetweenBursts", "nan")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                apply(self.root, self.catalog, [dict(op="set", id=1, component="Turret", attrs={key: value})])


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class WeaponSettingsUI(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    window = editor.EditorTests.window
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    edit = editor.EditorTests.edit
    wait_state = editor.EditorTests.wait_state
    inspect = editor.EditorTests.inspect

    def test_charge_and_upgrade_selection(self):
        p = self.page
        gun = editor.EditorTests.add_entities(self, dict(op="add", identifier="coilgun", x=50, y=900))[0]
        self.call("focus", ids=[gun], mode="design")
        delay = p.get_by_label("开火延迟", exact=True)
        delay.hover()
        p.locator("#property-help").filter(has_text="蓄力").wait_for()
        with self.edit():
            delay.fill("0.35")
            delay.press("Tab")
        self.assertEqual(delay.input_value(), "0.35")
        category = p.locator('[data-upgrade="weapons"]')
        item = p.locator('[data-upgrade="turretincreaserotationlowskill"]')
        p.locator("#weapon-settings summary").filter(has_text="禁止升级").click()
        with self.edit():
            item.check()
        with self.edit():
            category.check()
        self.assertTrue(item.is_disabled())
        with self.edit():
            category.uncheck()
        self.assertTrue(item.is_checked())
        self.assertFalse(item.is_disabled())
        self.assertEqual(self.inspect(gun)["attrs"]["DisallowedUpgrades"], "turretincreaserotationlowskill")
        saved = decode(Path(self.call("save", name="射击设置")["path"]).read_bytes())
        turret = saved.find(f"./Item[@ID='{gun}']")
        self.assertEqual(turret.get("DisallowedUpgrades"), "turretincreaserotationlowskill")
        self.assertEqual(turret.find("Turret").get("MaxChargeTime"), "0.35")

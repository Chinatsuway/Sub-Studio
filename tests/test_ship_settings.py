import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from blueprint import decode, encode, kind_of, new_design
from catalog import Catalog
from ship_settings import apply_ship_settings, ship_settings


class ShipSettingsTests(unittest.TestCase):
    def setUp(self):
        self.root = new_design("试验艇", "Player", "1.15.41.0", "Vanilla")
        self.catalog = SimpleNamespace(definitions={}, factions={})

    def test_price_uses_hulls_and_cheapest_store_on_main_sub(self):
        self.catalog.definitions["pump"] = ET.fromstring(
            '<Item><Price baseprice="1000"><Price storeidentifier="a" multiplier="0.8"/>'
            '<Price storeidentifier="a" multiplier="0.9"/><Price locationtype="outpost" multiplier="0.7"/>'
            '<Price multiplier="0.1"/></Price></Item>'
        )
        self.catalog.definitions["valve"] = ET.fromstring('<Item><Price buyprice="250" locationtype="a"/></Item>')
        ET.SubElement(self.root, "Hull", rect="0,0,800,500")
        ET.SubElement(self.root, "Hull", width="400", height="500")
        for key in ("pump", "pump", "valve", "unavailable"):
            ET.SubElement(self.root, "Item", identifier=key)
        linked = ET.SubElement(self.root, "LinkedSubmarine")
        ET.SubElement(linked, "Hull", rect="0,0,1000,500")
        ET.SubElement(linked, "Item", identifier="pump")
        state = ship_settings(self.root, self.catalog)
        self.assertEqual(state["minPrice"], 1216)
        self.assertEqual(state["price"], 1000)
        with self.assertRaisesRegex(ValueError, "1216"):
            apply_ship_settings(self.root, self.catalog, {"price": 1215})
        apply_ship_settings(self.root, self.catalog, {"price": 1216})
        self.assertEqual(self.root.get("price"), "1216")

    def test_player_round_trip_and_factions(self):
        home = Path(self.enterContext(TemporaryDirectory()))
        factions = home / "factions.xml"
        factions.write_text(
            '<Factions><Faction identifier="coalition"/><Faction identifier="custom"/>'
            '<Override><Faction identifier="custom" name="自建势力"/></Override></Factions>',
            encoding="utf-8",
        )
        (home / "config_player.xml").write_text(
            '<config><contentpackages><corepackage path="core.xml"/></contentpackages></config>', encoding="utf-8"
        )
        (home / "core.xml").write_text(
            '<contentpackage name="Core"><Factions file="factions.xml"/><Text file="zh.xml"/></contentpackage>',
            encoding="utf-8",
        )
        (home / "zh.xml").write_text(
            '<texts language="Simplified Chinese"><faction.coalition>木卫二联盟</faction.coalition></texts>',
            encoding="utf-8",
        )
        self.catalog = Catalog(home)
        values = {
            "price": 25000,
            "class": "Transport",
            "tier": 3,
            "ismanuallyoutfitted": True,
            "hideinmenus": True,
            "recommendedcrewsizemin": 4,
            "recommendedcrewsizemax": 10,
            "recommendedcrewexperience": "CrewExperienceHigh",
            "soldbyfaction": ["coalition", "missing"],
            "minreputationtobuy": 32,
        }
        apply_ship_settings(self.root, self.catalog, values)
        restored = decode(encode(self.root))
        self.assertEqual(restored.get("SoldByFaction"), "coalition,missing")
        self.assertEqual(restored.get("MinReputationToBuy"), "32")
        self.assertEqual(restored.get("initialsuppliesspawned"), "false")
        state = ship_settings(restored, self.catalog)
        self.assertEqual({key: state[key] for key in values}, values)
        self.assertEqual(
            {f["id"]: f["name"] for f in state["factions"]},
            {"coalition": "木卫二联盟", "custom": "自建势力", "missing": "missing"},
        )

    def test_shuttle_tags_and_legacy_metadata(self):
        root = ET.fromstring(
            '<Submarine type="Player" tags="3" price="500" recommendedcrewexperience="Intermediate"/>'
        )
        state = ship_settings(root, self.catalog)
        self.assertEqual(state["class"], "Shuttle")
        self.assertEqual(state["recommendedcrewexperience"], "CrewExperienceMid")
        self.assertTrue(state["hideinmenus"])
        apply_ship_settings(root, self.catalog, {"class": "Attack", "ismanuallyoutfitted": True})
        self.assertEqual(root.get("tags"), "HideInMenus")
        self.assertEqual(root.get("price"), "500")
        apply_ship_settings(root, self.catalog, {"class": "Shuttle", "hideinmenus": False})
        self.assertEqual(kind_of(root), "Shuttle")
        self.assertEqual(root.get("tags"), "Shuttle")
        self.assertNotIn("class", root.attrib)

    def test_crew_bounds_follow_a_single_edit(self):
        apply_ship_settings(self.root, self.catalog, {"recommendedcrewsizemin": 7})
        self.assertEqual(self.root.get("recommendedcrewsizemax"), "7")
        apply_ship_settings(self.root, self.catalog, {"recommendedcrewsizemax": 3})
        self.assertEqual(self.root.get("recommendedcrewsizemin"), "3")

    def test_invalid_changes_are_atomic(self):
        before = self.root.attrib.copy()
        for values in (
            {"price": 999},
            {"price": 1000000},
            {"price": 9999.5},
            {"class": "Cruiser"},
            {"tier": 4},
            {"minreputationtobuy": 101},
            {"recommendedcrewsizemin": 10, "recommendedcrewsizemax": 4},
            {"recommendedcrewsizemax": 129},
            {"soldbyfaction": ["a,b"]},
            {"ismanuallyoutfitted": "false"},
            {"unknown": True},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                apply_ship_settings(self.root, self.catalog, {"hideinmenus": True, **values})
            self.assertEqual(self.root.attrib, before)
        module = new_design("船厂", "OutpostModule", "1.15.41.0", "Vanilla")
        self.assertIsNone(ship_settings(module, self.catalog))
        with self.assertRaises(ValueError):
            apply_ship_settings(module, self.catalog, {"price": 2000})

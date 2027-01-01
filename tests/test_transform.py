import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from blueprint import DEFAULT_GAME, decode, encode
from edits import apply, effective_rect
from studio import Studio

GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME))


class SelectionTests(unittest.TestCase):
    def setUp(self):
        entries = ET.fromstring("""
            <Items>
                <Item identifier="box"><ItemContainer capacity="1"/></Item>
                <Item identifier="fixed" allowrotatingineditor="false"/>
                <Item identifier="label">
                    <ItemLabel TextScale="0.8"/>
                    <LightComponent Range="150"/><LightComponent Range="2400"/>
                </Item>
                <Item identifier="wire"><Wire Width="0.3"/></Item>
                <Item identifier="door"><Door/></Item>
                <Structure identifier="wall"/>
            </Items>""")
        defs = {e.get("identifier"): e for e in entries}
        self.catalog = SimpleNamespace(
            definitions=defs,
            prefabs={k: dict(scale=1, resizeX=k == "wall", resizeY=False, width=20, height=20) for k in defs},
            key=lambda kind, key: key,
        )

    def transform(self, source, ids, **params):
        root = ET.fromstring(source)
        apply(root, self.catalog, [dict(op="transform", ids=ids, **params)])
        return {int(e.get("ID")): e for e in root}

    def test_wires_components_and_nonrotating_position(self):
        group = self.transform(
            """
        <Submarine>
          <Item ID="1" identifier="fixed" rect="-50,10,20,20">
            <ConnectionPanel><output><link w="3" i="0"/></output></ConnectionPanel>
          </Item>
          <Item ID="2" identifier="label" rect="30,10,20,20">
            <ItemLabel Text="状态" TextScale="0.8"/><LightComponent Range="180"/>
            <ConnectionPanel><input><link w="3" i="1"/><link w="5"/></input></ConnectionPanel>
          </Item>
          <Item ID="3" identifier="wire" rect="-300,20,20,20"><Wire Width="0.4" nodes="-40;0;-10;12;40;0"/></Item>
          <Item ID="4" identifier="fixed" rect="90,10,20,20">
            <ConnectionPanel><output><link w="5"/></output></ConnectionPanel>
          </Item>
          <Item ID="5" identifier="wire" rect="0,0,20,20"><Wire Width="0.3" nodes="40;0;70;10;100;0"/></Item>
        </Submarine>""",
            [1, 2],
            rotation=90,
            scale=2,
        )
        self.assertEqual(effective_rect(group[1], self.catalog), [-20, 100, 40, 40])
        self.assertIsNone(group[1].get("Rotation"))
        self.assertEqual(effective_rect(group[2], self.catalog), [-20, -60, 40, 40])
        self.assertEqual(group[2].get("Rotation"), "90")
        self.assertEqual(group[2].find("ItemLabel").get("TextScale"), "1.6")
        self.assertEqual([c.get("Range") for c in group[2].findall("LightComponent")], ["360", "4096"])
        self.assertEqual(group[3].find("Wire").attrib, dict(Width="0.8", nodes="0;80;24;20;0;-80"))
        self.assertEqual(group[5].find("Wire").attrib, dict(Width="0.3", nodes="0;-80;70;10;100;0"))
        self.assertEqual(group[4].get("rect"), "90,10,20,20")

    def test_inventory_and_door_gap_are_transformed_once(self):
        group = self.transform(
            """
        <Submarine>
          <Item ID="1" identifier="box" rect="-50,10,20,20"><ItemContainer contained="2"/></Item>
          <Item ID="2" identifier="box" rect="10,10,20,20"><ItemContainer contained="3"/></Item>
          <Item ID="3" identifier="fixed" rect="90,10,20,20"/>
          <Item ID="4" identifier="door" rect="30,10,20,20" linked="5"><Door/></Item>
          <Gap ID="5" rect="30,10,20,20" horizontal="true"/>
        </Submarine>""",
            [1, 3, 4, 5, 4],
            rotation=90,
            scale=2,
        )
        self.assertEqual(effective_rect(group[1], self.catalog), [-20, 100, 40, 40])
        self.assertEqual(effective_rect(group[2], self.catalog), [-20, -20, 40, 40])
        self.assertEqual(effective_rect(group[3], self.catalog), [-20, -180, 40, 40])
        self.assertEqual(group[2].find("ItemContainer").get("contained"), "3")
        self.assertEqual(effective_rect(group[4], self.catalog), effective_rect(group[5], self.catalog))
        self.assertEqual(group[4].get("linked"), "5")

    def test_circuit_internals_move_with_the_box_without_rotating_or_resizing(self):
        for locked in ("true", "false"):
            with self.subTest(locked=locked):
                group = self.transform(
                    f"""
                    <Submarine>
                      <Item ID="1" identifier="box" rect="-50,10,20,20">
                        <ItemContainer contained="2"/><ItemContainer contained="3"/>
                        <CircuitBox Locked="{locked}"><Component id="0" position="81,17" backingitemid="0,0"/></CircuitBox>
                      </Item>
                      <Item ID="2" identifier="label" rect="-50,10,20,20" Rotation="20">
                        <ItemLabel TextScale="0.8"/><LightComponent Range="180"/>
                      </Item>
                      <Item ID="3" identifier="wire" rect="-50,10,20,20"><Wire Width="0.4"/></Item>
                      <Item ID="4" identifier="fixed" rect="30,10,20,20"/>
                    </Submarine>""",
                    [2, 1, 4],
                    rotation=90,
                    scale=2,
                )
                self.assertEqual(effective_rect(group[1], self.catalog), [-20, 100, 40, 40])
                self.assertEqual(group[1].find("CircuitBox/Component").get("position"), "81,17")
                for n in (2, 3):
                    self.assertEqual(effective_rect(group[n], self.catalog), [-10, 90, 20, 20])
                self.assertEqual(group[2].get("Rotation"), "20")
                self.assertEqual(group[2].find("ItemLabel").get("TextScale"), "0.8")
                self.assertEqual(group[2].find("LightComponent").get("Range"), "180")
                self.assertEqual(group[3].find("Wire").get("Width"), "0.4")

    def test_resizable_dimensions_flips_and_legacy_hulls(self):
        group = self.transform(
            """
        <Submarine>
          <Structure ID="1" identifier="wall" rect="-120,10,80,20" flippedx="true" TextureOffset="8,-4"/>
          <Hull ID="2" x="40" y="20" width="80" height="40" Oxygen="1600"/>
          <WayPoint ID="3" x="-8" y="8"/>
        </Submarine>""",
            [1, 2, 3],
            rotation=90,
            scale=1.5,
        )
        self.assertEqual(group[1].get("Rotation"), "-90")
        self.assertEqual(group[1].get("rect"), "-60,135,120,20")
        self.assertEqual(group[1].get("TextureOffset"), "12,-6")
        self.assertEqual(effective_rect(group[1], self.catalog), [-60, 135, 120, 30])
        self.assertEqual(effective_rect(group[2], self.catalog), [-60, -90, 120, 60])
        self.assertEqual(group[2].get("Oxygen"), "3600")
        self.assertEqual(effective_rect(group[3], self.catalog), [-8, 8, 16, 16])

    def test_rotation_respects_sprite_flip_permissions(self):
        self.catalog.prefabs["wall"]["canFlipX"] = False
        group = self.transform(
            """
        <Submarine>
          <Structure ID="1" identifier="wall" rect="0,20,20,20" Rotation="5" flippedx="true"/>
          <Structure ID="2" identifier="wall" rect="40,20,20,20" Rotation="5" flippedx="true" flippedy="true"/>
        </Submarine>""",
            [1, 2],
            rotation=10,
        )
        self.assertEqual(group[1].get("Rotation"), "15")
        self.assertEqual(group[2].get("Rotation"), "-5")

    def test_small_scale_keeps_narrow_gaps_and_crops_painted_cells(self):
        group = self.transform(
            """
        <Submarine>
          <Gap ID="1" rect="0,0,16,240" horizontal="true"/>
          <Hull ID="2" x="0" y="0" width="64" height="64" backgroundsections="15:0,255,0,255:1"/>
        </Submarine>""",
            [1, 2],
            scale=0.01,
        )
        self.assertEqual(effective_rect(group[1], self.catalog)[2:], [1, 2])
        self.assertEqual(group[1].get("horizontal"), "true")
        self.assertEqual(effective_rect(group[2], self.catalog)[2:], [1, 1])
        self.assertFalse(group[2].get("backgroundsections"))

    def test_pivot_uses_extremes_of_centers_including_half_pixels(self):
        group = self.transform(
            """
        <Submarine>
          <Item ID="1" identifier="fixed" rect="-10,8,21,16"/>
          <Item ID="2" identifier="box" rect="68,9,65,18"/>
          <WayPoint ID="3" x="-6" y="8"/>
        </Submarine>""",
            [1, 2, 3],
            rotation=180,
        )
        self.assertEqual(group[1].get("rect"), "90,8,21,16")
        self.assertEqual(group[2].get("rect"), "-32,9,65,18")
        self.assertEqual(group[3].get("x"), "91")

    def test_invalid_transform_and_identity(self):
        source = '<Submarine><Item ID="1" identifier="box" rect="0,0,20,20"/></Submarine>'
        for change in ({}, dict(scale=0), dict(rotation="nan"), dict(scale=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.transform(source, [1], **change)
        original = ET.fromstring(source)
        result = apply(original, self.catalog, [dict(op="transform", ids=[1], rotation=360, scale=1)])
        self.assertFalse(result["changed"])
        self.assertEqual(original.find("Item").attrib, ET.fromstring(source).find("Item").attrib)


@unittest.skipUnless((GAME / "Content/Submarines/Barsuk.sub").is_file(), "需要本机游戏蓝图")
class TransformSessionTests(unittest.TestCase):
    def test_rotated_turret_and_light_survive_preview_commit_undo(self):
        temp = Path(self.enterContext(TemporaryDirectory()))
        studio = Studio(GAME, temp / "Projects", temp / "originals")
        self.addCleanup(studio.pool.shutdown)
        studio._open(decode((GAME / "Content/Submarines/Barsuk.sub").read_bytes()), None, "import")
        original = studio.scene.get(4)
        stamp = dict(session=studio.session, revision=studio.revision)
        operations = [dict(op="transform", ids=[4], rotation=90, scale=0.5)]
        trial = studio.dispatch(dict(action="scene", operations=operations, **stamp))
        preview = next(e for e in trial["entities"] if e["id"] == 4)
        self.assertEqual(studio.revision, stamp["revision"])
        self.assertFalse(trial["result"]["committed"])
        self.assertEqual(preview["turret"]["limits"], [251.51106, 446.83768])
        self.assertEqual(preview["turret"]["baseRotation"], 90)
        self.assertEqual(preview["turret"]["scale"], 0.25)
        committed = studio.dispatch(dict(action="edit", operations=operations, dryRun=False, **stamp))
        self.assertEqual(preview["turret"], studio.scene.get(4)["turret"])
        saved = decode(encode(studio.root)).find("Item[@ID='4']")
        self.assertEqual(saved.find("Turret").get("RotationLimits"), "251.51106,446.83768")
        self.assertEqual(saved.find("LightComponent").get("Range"), "1024")
        studio.dispatch(dict(action="undo", session=studio.session, revision=committed["revision"]))
        self.assertEqual(studio.scene.get(4), original)

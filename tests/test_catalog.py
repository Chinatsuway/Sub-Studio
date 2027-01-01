import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from PIL import Image

from catalog import Catalog
from edits import apply, describe
from scene import components


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name).resolve()
        self.write(
            "config_player.xml",
            """
            <config language="Simplified Chinese"><contentpackages>
                <corepackage path="Content/Vanilla.xml"/>
                <regularpackages>
                    <package path="LocalMods/Patch/filelist.xml"/>
                    <package path="LocalMods/Source/filelist.xml"/>
                </regularpackages>
            </contentpackages></config>""",
        )
        self.write(
            "Content/Vanilla.xml",
            """
            <contentpackage name="Vanilla">
                <Item file="Content/items.xml"/><Structure file="Content/wall.xml"/>
                <Text file="Content/en.xml"/>
            </contentpackage>""",
        )
        self.write(
            "Content/items.xml",
            """
            <Items><Item identifier="ladder" aliases="oldladder" Scale="0.5">
                <Sprite texture="image.png" sourcerect="0,0,24,60" depth="0.51"/>
            </Item></Items>""",
        )
        self.write(
            "Content/wall.xml",
            """
            <prefabs><OpDeco identifier="ladder" width="12" height="32" Body="true"
                CastShadow="true" BodyHeight="26" BodyWidth="11" BodyOffset="0,-2"
                BodyRotation="30" Health="150" IsHorizontal="false">
                <Sprite texture="Content/image.png" sourcerect="8,0,16,24"/>
                <BackgroundSprite texture="Content/image.png" color="0,0,1,1"/>
                <Light range="20" lightcolor="125,100,30,200" PulseAmount="0.5">
                    <Sprite texture="Content/image.png" alpha="0.75"/>
                </Light>
            </OpDeco></prefabs>""",
        )
        self.write(
            "Content/en.xml",
            '<texts language="English"><entityname.ladder>Ladder</entityname.ladder></texts>',
        )
        self.write(
            "LocalMods/Source/filelist.xml",
            """
            <contentpackage name="Source" steamworkshopid="98765" steamappid="4321">
                <Item file="%ModDir%/items.xml"/>
                <Text file="%ModDir%/zh.xml"/>
            </contentpackage>""",
        )
        self.write(
            "LocalMods/Source/items.xml",
            """
            <Items>
                <Item identifier="base" scale="0.5" category="Machine" tags="tank">
                    <Sprite texture="%ModDir%/source.png" sourcerect="0,0,18,32"/>
                    <ContainedSprite texture="%ModDir%/source.png" sourcerect="20,0,24,32" allowedcontainertags="Rack"/>
                    <LightComponent IsOn="true" AlphaBlend="false">
                        <Sprite texture="%ModDir%/source.png" sourcerect="20,32,24,16" alpha="0.5"/>
                    </LightComponent>
                    <ItemContainer capacity="8"/><ItemContainer capacity="4"/>
                    <Pump MaxFlow="20"/><Fabricate/><Fabricate/>
                </Item>
                <Item identifier="spotlight">
                    <Sprite texture="%ModDir%/source.png" sourcerect="0,0,32,24"/>
                    <LightComponent LightColor="255,100,0,64" IsOn="true"/>
                    <Turret>
                        <LightComponent IsOn="true" LightOffset="3,-4" offset="1,2" rotation="35"
                            LightSpriteScale="1.5" scale="2" Directional="true" DrawBehindSubs="true"
                            PowerConsumption="25" MinVoltage="0.4" Range="1200" Flicker="0.35">
                            <LightTexture Texture="%ModDir%/source.png" origin="0,0.5" size="1,0.3"/>
                        </LightComponent>
                    </Turret>
                    <LightComponent IsOn="false" CastShadows="false" AlphaBlend="false">
                        <LightSprite texture="%ModDir%/source.png" alpha="1"/>
                    </LightComponent>
                    <StatusEffect><LightComponent range="700"/></StatusEffect>
                </Item>
                <Item identifier="hatch" tags="doors">
                    <Door Window="5,3,10,20" ShadowScale="0.8,1" AutoOrientGap="true" IsOpen="true"/>
                </Item>
                <Item identifier="laser">
                    <Turret>
                        <LineDrawer IsActive="false">
                            <LightComponent IsOn="true" Range="4000"/>
                        </LineDrawer>
                        <LightComponent IsOn="true"><LightTexture origin="0,0.5"/></LightComponent>
                    </Turret>
                    <Powered IsActive="false">
                        <LightComponent IsOn="true" InheritParentIsActive="false"/>
                    </Powered>
                </Item>
                <Override><Item identifier="pump"><Sprite texture="%ModDir%/source.png"/></Item></Override>
            </Items>""",
        )
        self.write(
            "LocalMods/Source/zh.xml",
            """
            <texts language="Simplified Chinese"><entityname.ladder>梯子</entityname.ladder>
             <entityname.pump>水泵</entityname.pump></texts>""",
        )
        self.write(
            "LocalMods/Patch/filelist.xml",
            """
            <contentpackage name="Patch">
                <Dependency identifier="source" ids="98765"/>
                <Dependency identifier="expansion" SteamAppIds="4321"/>
                <FileGroup><Conditional operator="And" dependencies="source,expansion,ne absent"/>
                    <Item file="%Moddir%/group.xml"/><OutpostModule file="%ModDir:source%/Clinic.sub"/>
                </FileGroup>
                <FileGroup><Conditional dependencies="neq source"/><Item file="no.xml"/></FileGroup>
                <Item file="%ModDir%/patch.xml"/>
                <ItemExtensions file="%ModDir%/extras.xml"/>
                <Text file="%ModDir%/zh.xml"/>
            </contentpackage>""",
        )
        self.write(
            "LocalMods/Patch/group.xml",
            """
            <Override><Item identifier="pump" scale="0.5">
                <Sprite texture="%ModDir:source%/source.png" sheetelementsize="16,8" sheetindex="1,3"/>
            </Item></Override>""",
        )
        self.write(
            "LocalMods/Patch/patch.xml",
            """
            <Items>
                <Override><Item identifier="pump"><Sprite texture="Content/image.png"/></Item></Override>
                <Item identifier="variant" variantof="base" Scale="*2">
                    <ItemContainer capacity="+2"/><ItemContainer/>
                    <Pump maxflow="*1.5"/><ClearAll><Fabricate/></ClearAll>
                </Item>
                <Item identifier="beam" variantof="spotlight">
                    <Turret><LightComponent range="*2" PulseAmount="0.6" PulseFrequency="2"/></Turret>
                </Item>
            </Items>""",
        )
        self.write(
            "LocalMods/Patch/extras.xml",
            """
            <ItemExtensions><ItemExtension identifier="glow" items="hatch" tags="doors">
                <LightComponent><LightTexture texture="%ModDir%/halo.png"/></LightComponent>
            </ItemExtension></ItemExtensions>""",
        )
        self.write(
            "LocalMods/Patch/zh.xml",
            """
            <texts language="Simplified Chinese"><Override><entityname.pump>主泵</entityname.pump></Override></texts>""",
        )
        self.source = self.game / "LocalMods/Source/source.png"
        self.point = self.game / "Content/Lights/pointlight_bright.png"
        self.point.parent.mkdir()
        self.halo = self.game / "LocalMods/Patch/halo.png"
        for path in (self.source, self.game / "Content/image.png", self.point, self.halo):
            Image.new("RGBA", (64, 64)).save(path)
        self.catalog = Catalog(self.game)
        self.assertEqual(self.catalog.warnings, [])

    def write(self, rel, xml):
        path = self.game / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(xml, encoding="utf-8")

    def test_named_colors_follow_ui_and_faction_overrides(self):
        self.write("Content/Vanilla.xml", """
            <contentpackage name="Vanilla">
              <UIStyle file="Content/style.xml"/>
              <Factions file="Content/factions.xml"/>
              <Item file="Content/lights.xml"/>
            </contentpackage>""")
        self.write("Content/style.xml", '<style><Red color="223,45,0"/></style>')
        self.write("Content/factions.xml", """
            <Factions><Faction identifier="crew"><Icon color="GUI.Red"/></Faction></Factions>""")
        self.write("Content/lights.xml", """
            <Items>
              <Item identifier="light" spritecolor="Transparent" inventoryiconcolor="Faction.crew">
                <LightComponent LightColor="{R:1 G:1 B:0 A:0}" range="10"/>
              </Item>
            </Items>""")
        self.write("LocalMods/Patch/filelist.xml", """
            <contentpackage name="Patch"><UIStyle file="%ModDir%/style.xml"/></contentpackage>""")
        self.write("LocalMods/Patch/style.xml", '<Override><Red color="#2A6E77AA"/></Override>')
        base = Catalog(self.game, regular_paths=[]).prefabs["light"]
        patched = Catalog(self.game).prefabs["light"]
        self.assertEqual(base["color"], [0, 0, 0, 0])
        self.assertEqual(base["lights"][0]["color"], [1, 1, 0, 0])
        self.assertEqual(base["iconColor"], [223, 45, 0, 255])
        self.assertEqual(patched["iconColor"], [42, 110, 119, 170])

    def test_priority_dependencies_translation_and_atlas(self):
        cat = self.catalog
        self.assertEqual([p["name"] for p in cat.packages], ["Vanilla", "Patch", "Source"])
        self.assertIn(("OutpostModule", self.source.parent / "Clinic.sub", "Patch"), cat.files)
        info = cat.prefabs["pump"]
        self.assertEqual((info["package"], info["name"]), ("Patch", "主泵"))
        self.assertEqual(info["sprite"]["src"], [16, 24, 16, 8])
        self.assertEqual((info["width"], info["height"]), (8, 4))
        self.assertEqual(cat.textures[info["sprite"]["texture"]], self.source)
        self.assertNotIn(self.game.as_posix(), json.dumps(cat.prefabs, allow_nan=False).replace("\\\\", "/"))

    def test_decoration_groups_preserve_empty_slots_and_attachment_conditions(self):
        self.write(
            "Content/items.xml",
            """<Items><Item identifier="cluster">
                <Sprite texture="Content/image.png" sourcerect="0,0,16,16"/>
                <Holdable attachable="true"/>
                <ContainedSprite texture="Content/image.png" usewhenattached="true"
                    decorativespritebehavior="HideWhenNotVisible" sourcerect="16,0,16,16"/>
                <DecorativeSprite randomgroupid="2"/>
                <DecorativeSprite randomgroupid="2" texture="Content/image.png" sourcerect="0,16,16,16">
                    <IsActiveConditional targetitemcomponent="Holdable" Attached="true"/>
                </DecorativeSprite>
                <DecorativeSprite randomgroupid="2" texture="Content/image.png"><Conditional X="1"/></DecorativeSprite>
                <DecorativeSprite randomgroupid="2" texture="Content/image.png" sourcerect="16,16,16,16"
                    randomrotation="-20,20" randomscale="0.8,1.5" randomoffset="15,30"/>
                <DecorativeSprite texture="Content/image.png" randomscale="2,2" randomrotation="3,3"/>
            </Item></Items>""",
        )
        part = Catalog(self.game).prefabs["cluster"]
        self.assertTrue(part["previewAttached"])
        self.assertEqual(part["attachedSprite"]["src"], [16, 0, 16, 16])
        first, second, fixed = part["decorations"]
        self.assertTrue(first["attached"])
        self.assertEqual([first["choice"], second["choice"]], [[1, 4], [3, 4]])
        self.assertEqual(second["randomOffset"], [15, 30])
        self.assertEqual(second["randomRotation"], [-20, 20])
        self.assertEqual(second["randomScale"], [0.8, 1.5])
        self.assertEqual((fixed["scale"], fixed["rotation"]), (2, 3))
        self.assertNotIn("randomScale", fixed)
        self.assertNotIn("randomRotation", fixed)

    def test_variant_merges_siblings_and_preserves_texture_owner(self):
        cat = self.catalog
        item = cat.definitions["variant"]
        self.assertEqual([e.get("capacity") for e in item.findall("ItemContainer")], ["10"])
        self.assertEqual(item.find("Pump").get("MaxFlow"), "30")
        self.assertEqual(item.findall("Fabricate"), [])
        self.assertEqual(len(cat.definitions["base"].findall("ItemContainer")), 2)
        variant = cat.prefabs["variant"]
        self.assertEqual(variant["width"], 18)
        self.assertEqual(cat.textures[variant["sprite"]["texture"]], self.source)
        self.assertEqual(variant["containedSprites"][0]["tags"], ["rack"])
        self.assertEqual(variant["lights"][0]["alpha"], 0.5)
        self.assertFalse(variant["lights"][0]["alphaBlend"])

    def test_item_structure_collision_and_alias(self):
        cat = self.catalog
        item = cat.prefabs[cat.key("Item", "oldladder")]
        structure = cat.prefabs[cat.key("Structure", "ladder")]
        self.assertEqual((item["name"], item["kind"], item["width"]), ("梯子", "Item", 12))
        self.assertEqual(structure["kind"], "Structure")
        self.assertTrue(structure["hasBody"])
        self.assertEqual(structure["background"]["src"], [8, 0, 16, 24])
        self.assertEqual(structure["background"]["color"], [0, 0, 255, 255])

    def test_projected_light_and_glow_sprites_have_independent_sources(self):
        cat = self.catalog
        point, cone, glow = cat.prefabs["beam"]["lights"]
        self.assertIsNone(point["sprite"])
        self.assertEqual(cat.textures[point["texture"]["texture"]], self.point)
        self.assertEqual((point["range"], point["on"], point["color"]), (100, True, [255, 100, 0, 64]))
        self.assertEqual((cone["parent"], cone["range"]), ("turret", 2400))
        self.assertEqual(cat.textures[cone["texture"]["texture"]], self.source)
        self.assertEqual(cone["texture"]["origin"], [0, 0.5])
        self.assertEqual(cone["texture"]["size"], [1, 0.3])
        self.assertEqual((cone["offset"], cone["textureOffset"], cone["rotation"]), ([3, -4], [1, 2], 35))
        self.assertEqual((cone["scale"], cone["sourceScale"]), (1.5, 2))
        self.assertEqual((cone["powerConsumption"], cone["minVoltage"]), (25, 0.4))
        self.assertTrue(cone["directional"] and cone["drawBehindSubs"])
        self.assertEqual((cone["flicker"], cone["pulseFrequency"], cone["pulseAmount"]), (0.35, 2, 0.6))
        self.assertEqual(cat.textures[glow["sprite"]["texture"]], self.source)
        self.assertFalse(glow["alphaBlend"] or glow["on"] or glow["castShadows"])
        self.assertEqual(glow["alpha"], 1)

    def test_turret_layers_and_missing_mod_texture(self):
        self.write(
            "Content/items.xml",
            """<Items><Item identifier="multi">
                <Sprite texture="Content/image.png"/>
                <Turret spinningbarreldistance="45">
                    <SpinningBarrelSprite spriteamount="5" texture="Content/image.png"/>
                    <ChargeSprite texture="Content/image.png" origin="-0.25,0.75"/>
                    <ChargeSprite texture="Content/missing.png"/>
                    <ChargeSprite texture="Content/image.png" origin="1.25,0.75"/>
                </Turret>
            </Item></Items>""",
        )
        catalog = Catalog(self.game)
        turret = catalog.prefabs["multi"]["turret"]
        self.assertEqual((len(turret["spinning"]), turret["spinningDistance"]), (5, 45))
        self.assertEqual([s["origin"] for s in turret["charge"]], [[-0.25, 0.75], [1.25, 0.75]])
        self.assertTrue(any("multi" in msg and "missing.png" in msg for msg in catalog.warnings))

    def test_turret_defaults_and_missing_saved_component(self):
        root = ET.Element("Submarine", name="炮塔")
        apply(root, self.catalog, [dict(op="add", identifier="beam", x=30, y=40)])
        item = root.find("Item")
        self.assertEqual(describe(item, self.catalog)["turret"]["limits"], [0, 0])
        item.remove(item.find("Turret"))
        self.assertEqual(describe(item, self.catalog)["turret"]["pivot"], [30, 40])
        apply(
            root,
            self.catalog,
            [dict(op="set", id=1, component="turret", attrs=dict(RotationLimits=[315, 405]))],
        )
        self.assertEqual(item.find("Turret").get("RotationLimits"), "315,405")
        self.assertEqual(describe(item, self.catalog)["turret"]["limits"], [315, 405])

    def test_laser_beam_inherits_parent_state_separately_from_turret_light(self):
        beam, cone, indicator = self.catalog.prefabs["laser"]["lights"]
        self.assertEqual((beam["parent"], beam["on"]), ("linedrawer", False))
        self.assertEqual((cone["parent"], cone["on"]), ("turret", True))
        self.assertEqual(cone["texture"]["origin"], [0, 0.5])
        self.assertEqual(self.catalog.textures[cone["texture"]["texture"]], self.point)
        self.assertTrue(indicator["on"])

    def test_add_and_edit_nested_light_preserves_flat_component_order(self):
        root = ET.Element("Submarine", name="灯光测试")
        apply(root, self.catalog, [dict(op="add", identifier="beam", x=0, y=0)])
        item = root.find("Item")
        lights = item.findall("LightComponent")
        self.assertEqual([float(c.get("Range")) for c in lights], [100, 2400, 100])
        self.assertEqual([c.get("IsOn") for c in lights], ["true", "true", "false"])
        item.remove(lights[1])
        item.remove(lights[2])
        apply(
            root,
            self.catalog,
            [
                dict(
                    op="set",
                    id=int(item.get("ID")),
                    component="LightComponent",
                    index=1,
                    attrs=dict(LightColor="50,170,200,135"),
                )
            ],
        )
        first, cone = root.find("Item").findall("LightComponent")
        self.assertEqual(first.get("LightColor"), "255,100,0,64")
        self.assertEqual(cone.get("LightColor"), "50,170,200,135")
        self.assertEqual(float(cone.get("Range")), 2400)

    def test_saved_light_fields_follow_component_order_and_override_rules(self):
        item = ET.fromstring("""
            <Item identifier="beam">
                <LightComponent IsActive="true" IsOn="false" Range="8000" LightColor="50,150,250,10"/>
                <LightComponent IsOn="true" IsActive="false" PulseAmount="3" BlinkFrequency="80"
                    FlickerSpeed="2" LightSpriteScale="2.5" DrawBehindSubs="false" CastShadows="false"
                    AlphaBlend="false" LightOffset="-10,4"/>
            </Item>""")
        first, second = components(item, self.catalog)
        self.assertEqual(first["effective"], {"range": 4096, "on": False, "color": [50, 150, 250, 10]})
        self.assertEqual(first["attrs"]["Range"], "8000")
        self.assertEqual(second["index"], 1)
        self.assertEqual(
            second["effective"],
            dict(
                on=False,
                pulseAmount=1,
                blinkFrequency=60,
                flickerSpeed=2,
                scale=2.5,
                drawBehindSubs=False,
                castShadows=False,
                alphaBlend=False,
                offset=[-10, 4],
            ),
        )
        item.set("isoverride", "true")
        second = components(item, self.catalog)[1]
        self.assertEqual(second["effective"], dict(on=True, drawBehindSubs=False, castShadows=False))

    def test_structures_extensions_and_shadow_geometry(self):
        cat = self.catalog
        hatch = cat.prefabs["hatch"]
        self.assertEqual(len(hatch["lights"]), 1)
        self.assertEqual(cat.textures[hatch["lights"][0]["texture"]["texture"]], self.halo)
        self.assertIn("light", hatch["tags"].split(","))
        door = hatch["door"]
        self.assertEqual((door["window"], door["shadowScale"]), ([5, 3, 10, 20], [0.8, 1]))
        self.assertTrue(door["autoOrientGap"] and door["isOpen"])
        wall = cat.prefabs["structure:ladder"]
        self.assertEqual((wall["bodyWidth"], wall["bodyHeight"], wall["bodyOffset"]), (11, 26, [0, -2]))
        self.assertEqual((wall["bodyRotation"], wall["maxHealth"]), (30, 150))
        self.assertTrue(wall["castShadow"])
        self.assertFalse(wall["isHorizontal"])
        light = wall["lights"][0]
        self.assertEqual((light["parent"], light["range"], light["texture"]), ("structure", 0, None))
        self.assertTrue(light["on"])
        self.assertFalse(light["castShadows"])
        self.assertEqual((light["alpha"], light["pulseAmount"]), (0.75, 0.5))
        structure = ET.fromstring('<Structure><section i="3" damage="99"/></Structure>')
        self.assertEqual(components(structure, cat)[0]["attrs"], {"i": "3", "damage": "99"})

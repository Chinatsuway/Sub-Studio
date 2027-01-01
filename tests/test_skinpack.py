import base64
import os
import shutil
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from PIL import Image

from blueprint import DEFAULT_GAME, decode, encode, new_design, write_package
from catalog import Catalog
from edits import apply, copy_selection, describe, effective_rect
from skinpack import build, read_pack, write_pack
from textures import Textures, asset_folder

GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME)).resolve()


def png(size=(65, 37), color=(240, 100, 20, 192)):
    stream = BytesIO()
    Image.new("RGBA", size, color).save(stream, "PNG")
    return stream.getvalue()


class SkinPackTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name).resolve()
        self.package = self.game / "LocalMods/贴图包"
        self.base = self.game / "LocalMods/Original"
        self.base.mkdir(parents=True)
        (self.game / "Content").mkdir()
        (self.game / "Content/Vanilla.xml").write_text('<contentpackage name="Vanilla"/>', encoding="utf-8")
        (self.base / "filelist.xml").write_text(
            """
            <contentpackage name="BasePack" modversion="1.0" corepackage="False" gameversion="1.15.41.0">
              <Item file="%ModDir%/items.xml"/>
              <Structure file="%ModDir%/walls.xml"/>
            </contentpackage>""",
            encoding="utf-8",
        )
        (self.base / "source.png").write_bytes(png((128, 128), (10, 30, 70, 255)))
        (self.base / "items.xml").write_text(
            """
            <Items>
              <Item identifier="testpump" name="Pump" nameidentifier="pump" scale="0.5" minscale="0.3"
                    maxscale="2.5" category="Machine" tags="pump">
                <Sprite texture="%ModDir%/source.png" sheetindex="1,1" sheetelementsize="64,32"
                        origin="0.3,0.7" depth="0.6">
                  <Override language="English" sheetindex="0,0" sheetelementsize="32,16"/>
                </Sprite>
                <InventoryIcon texture="%ModDir%/source.png" sheetindex="1,0" sheetelementsize="16,16"/>
                <BrokenSprite texture="%ModDir%/source.png" sourcerect="64,0,64,32" maxcondition="60"/>
                <ContainedSprite texture="%ModDir%/source.png" sourcerect="0,0,64,32" usewhenattached="true"/>
                <DecorativeSprite texture="%ModDir%/source.png" sourcerect="0,64,64,32"/>
                <Pump maxflow="875" powerconsumption="120"/>
                <ConnectionPanel><input name="power_in"/><input name="toggle"/></ConnectionPanel>
                <ItemContainer capacity="2"/>
              </Item>
            </Items>""",
            encoding="utf-8",
        )
        (self.base / "walls.xml").write_text(
            """
            <Structures>
              <shell identifier="sheet_wall" name="Wall" width="80" height="32" body="true"
                     bodyheight="15" castshadow="true" resizehorizontal="true">
                <sprite texture="%ModDir%/source.png" sheetindex="1,1" sheetelementsize="32,32" depth="0.14"/>
                <backgroundsprite texture="%ModDir%/source.png" depth="0.85"/>
              </shell>
            </Structures>""",
            encoding="utf-8",
        )
        self.open_catalog()

    def open_catalog(self, extra=""):
        (self.game / "config_player.xml").write_text(
            f"""
            <config language="English"><contentpackages>
                <corepackage path="Content/Vanilla.xml"/>
                <regularpackages>{extra}<package path="LocalMods/Original/filelist.xml"/></regularpackages>
            </contentpackages></config>""",
            encoding="utf-8",
        )
        self.catalog = Catalog(self.game)

    def test_item_inherits_mechanics_and_replaces_graphics(self):
        c = self.catalog
        source = ET.tostring(c.definitions["testpump"])
        skin = build(c, "testpump", png(), "水泵外观")
        self.assertEqual(skin.source_package, "BasePack")
        self.assertEqual(skin.xml.get("variantof"), "testpump")
        self.assertEqual(skin.xml.get("nameidentifier"), "pump")
        self.assertEqual(skin.definition.find("Pump").get("maxflow"), "875")
        self.assertEqual(skin.prefab["sprite"]["origin"], [0.3, 0.7])
        self.assertEqual(skin.prefab["sprite"]["src"], [0, 0, 32, 16])
        self.assertEqual(skin.prefab["icon"]["texture"], skin.identifier)
        self.assertNotIn("attachedSprite", skin.prefab)
        self.assertNotIn("decorations", skin.prefab)
        self.assertTrue(skin.prefab["hidden"])
        for key in ("minScale", "maxScale", "scale", "width", "height", "tags"):
            self.assertEqual(skin.prefab[key], c.prefabs["testpump"][key])
        for old in ("BrokenSprite", "ContainedSprite", "DecorativeSprite", "Sprite/Override"):
            self.assertIsNone(skin.definition.find(old))
        for tag in ("Sprite", "InventoryIcon"):
            node = skin.definition.find(tag)
            self.assertEqual(node.get("texture"), f"%ModDir%/Skins/{skin.identifier}.png")
            self.assertEqual(node.get("sheetindex"), "0,0")
            self.assertEqual(node.get("sheetelementsize"), "32,16")
        with Image.open(BytesIO(skin.png)) as image:
            self.assertEqual(image.size, (32, 16))
            self.assertEqual(image.getpixel((0, 0))[3], 192)
        self.assertEqual(ET.tostring(c.definitions["testpump"]), source)

    def test_structure_clone_and_decal(self):
        wall = build(self.catalog, "sheet_wall", png())
        self.assertNotIn("variantof", wall.xml.attrib)
        self.assertEqual(wall.xml.get("bodyheight"), "15")
        self.assertEqual(wall.xml.get("body"), "true")
        self.assertTrue(wall.prefab["resizeX"])
        self.assertEqual(wall.prefab["width"], 80)
        self.assertEqual(wall.prefab["sprite"]["src"], [0, 0, 32, 32])
        self.assertEqual(wall.prefab["background"]["texture"], wall.identifier)
        graphic = build(self.catalog, "", png(), "装饰 & 标牌")
        self.assertFalse(graphic.prefab["hasBody"] or graphic.prefab["platform"])
        self.assertFalse(graphic.prefab["resizeX"] or graphic.prefab["resizeY"])
        self.assertEqual(graphic.prefab["sprite"]["src"], [0, 0, 65, 37])
        self.assertNotEqual(graphic.identifier, build(self.catalog, "", png(), "标牌二").identifier)
        self.assertEqual(graphic.identifier, build(self.catalog, "", graphic.png, graphic.name).identifier)
        self.catalog.prefabs[graphic.identifier] = graphic.prefab
        self.catalog.definitions[graphic.identifier] = graphic.definition
        root = ET.Element("Submarine")
        apply(root, self.catalog, [dict(op="add", identifier=graphic.identifier, attrs={"Scale": 2})])
        self.assertEqual(effective_rect(root[0], self.catalog), [0, 0, 130, 74])

    def test_connected_wire_keeps_line_thickness(self):
        doc = ET.parse(self.base / "items.xml")
        item = ET.SubElement(doc.getroot(), "Item", identifier="samplewire", tags="wire")
        ET.SubElement(item, "Sprite", texture="%ModDir%/source.png", sourcerect="0,0,82,32")
        component = ET.SubElement(item, "Wire", width="0.5")
        ET.SubElement(component, "WireSprite", texture="%ModDir%/source.png", sourcerect="0,0,16,12")
        doc.write(self.base / "items.xml", encoding="utf-8")
        self.open_catalog()
        skin = build(self.catalog, "samplewire", png())
        self.assertEqual(skin.prefab["wire"]["src"], [0, 10, 82, 12])
        self.assertEqual(skin.definition.find("Wire/WireSprite").get("sourcerect"), "0,10,82,12")
        self.assertEqual(skin.definition.find("Wire").get("width"), "0.5")

    def make_package(self):
        root = new_design("贴图包", "Player", "1.15.41.0", "Vanilla")
        skins = [
            build(self.catalog, k, png(), name)
            for k, name in (("testpump", "彩色水泵"), ("sheet_wall", "船壳"), ("", "标牌"))
        ]
        for skin in skins:
            self.catalog.prefabs[skin.identifier] = skin.prefab
            self.catalog.definitions[skin.identifier] = skin.definition
            apply(root, self.catalog, [dict(op="add", identifier=skin.identifier)])
        write_package(self.package, root, "1.15.41.0", skins + skins[:1])
        return skins

    def test_reopen_project_and_enable_exported_package(self):
        skins = self.make_package()
        self.assertEqual(len(list((self.package / "Skins").glob("*.png"))), 3)
        self.assertEqual(
            [x.tag for x in ET.parse(self.package / "filelist.xml").getroot()],
            ["Item", "Structure", "Submarine"],
        )
        self.open_catalog()
        restored = read_pack(self.package, self.catalog)
        for before, after in zip(skins, restored, strict=True):
            self.assertEqual(before.identifier, after.identifier)
            self.assertEqual(before.prefab, after.prefab)
            self.assertEqual(ET.tostring(before.definition), ET.tostring(after.definition))
        self.open_catalog('<package path="LocalMods/贴图包/filelist.xml"/>')
        for skin in skins:
            info = self.catalog.prefabs[skin.identifier]
            self.assertEqual(info["sprite"]["src"], skin.prefab["sprite"]["src"])
            self.assertEqual(
                self.catalog.textures[info["sprite"]["texture"]],
                self.package / "Skins" / (skin.identifier + ".png"),
            )
        item = ET.Element("Item", identifier=skins[0].identifier)
        self.assertEqual(
            describe(item, self.catalog), describe(ET.Element("Item", identifier="testpump"), self.catalog)
        )

    def test_bad_image_and_unavailable_prefab(self):
        self.assertEqual(write_pack(self.package, []), [])
        self.assertEqual(read_pack(self.package, self.catalog), [])
        with self.assertRaisesRegex(ValueError, "贴图"):
            build(self.catalog, "", b"not an image")
        with self.assertRaisesRegex(ValueError, "预制件"):
            build(self.catalog, "missing", png())

    def test_clipboard_artwork_preview_save_and_reopen(self):
        source = Textures()
        pump = build(self.catalog, "testpump", png(), "自制水泵")
        wall = build(self.catalog, "sheet_wall", png(), "彩色船壳")
        unused = build(self.catalog, "", png(), "未选装饰")
        for skin in (pump, wall, unused):
            source.register(self.catalog, skin)
        original = new_design("来源蓝图", "Player", "1.15.41.0", "Vanilla")
        selection = apply(
            original, self.catalog, [dict(op="add", identifier=skin.identifier) for skin in (pump, wall)]
        )["created"]
        clip = copy_selection(original, self.catalog, selection)
        copied = source.capture(clip.entities)
        self.assertEqual(set(copied), {pump.identifier, wall.identifier})
        self.assertIsNot(copied[pump.identifier].prefab, pump.prefab)
        catalog = source.base_catalog(self.catalog)
        destination = Textures()
        sign = build(catalog, "", png(), "目标标牌")
        destination.register(catalog, sign)
        target = self.game / "目标蓝图.sub"
        root = new_design("目标蓝图", "Player", "1.15.41.0", "Vanilla")
        apply(root, catalog, [dict(op="add", identifier=sign.identifier)])
        destination.save(target, root, False, encode(root))

        candidate, textures = destination.with_imports(catalog, copied)
        self.assertNotIn(pump.identifier, catalog.prefabs)
        self.assertNotIn(wall.identifier, catalog.definitions)
        self.assertEqual(list(destination.skins), [sign.identifier])
        self.assertFalse((asset_folder(target) / "Skins/Items.xml").exists())
        custom = textures.preview_imports(copied)
        for key, sprite in ((pump.identifier, "icon"), (wall.identifier, "background")):
            data = custom[key][sprite]["texture"]
            self.assertEqual(base64.b64decode(data.split(",")[1]), copied[key].png)
            self.assertEqual(candidate.prefabs[key][sprite]["texture"], key)
        unchanged, same = textures.with_imports(candidate, copied)
        self.assertIs(unchanged, candidate)
        self.assertIs(same, textures)
        apply(root, candidate, [dict(op="paste", x=200, y=-40)], clipboard=clip)
        self.assertIn("BasePack", root.get("requiredcontentpackages"))
        textures.save(target, root, True, encode(root))
        reopened = Textures()
        reopened.restore(textures.base_catalog(candidate), target, decode(target.read_bytes()))
        self.assertEqual(set(reopened.skins), {pump.identifier, wall.identifier, sign.identifier})
        self.assertEqual(reopened.skins[pump.identifier].png, pump.png)
        self.assertEqual(reopened.skins[pump.identifier].definition.find("Pump").get("maxflow"), "875")

    def test_clipboard_conflict_keeps_existing_pixels(self):
        skin = build(self.catalog, "", png(), "标牌")
        write_pack(self.package, [skin])
        (self.package / "Skins" / (skin.identifier + ".png")).write_bytes(png(color=(10, 20, 30, 255)))
        target = Textures()
        changed = read_pack(self.package, self.catalog)[0]
        target.register(self.catalog, changed)
        another = build(self.catalog, "testpump", png())
        with self.assertRaisesRegex(ValueError, "同标识符"):
            target.with_imports(self.catalog, {another.identifier: another, skin.identifier: skin})
        self.assertEqual(list(target.skins), [skin.identifier])
        self.assertIs(self.catalog.prefabs[skin.identifier], changed.prefab)
        self.assertNotIn(another.identifier, self.catalog.prefabs)

    def test_clipboard_import_when_source_export_is_enabled(self):
        skins = self.make_package()
        self.open_catalog('<package path="LocalMods/贴图包/filelist.xml"/>')
        copied = {s.identifier: s for s in skins}
        candidate, destination = Textures().with_imports(self.catalog, copied)
        self.assertEqual(set(destination.skins), set(copied))
        base = destination.base_catalog(candidate)
        for key in copied:
            self.assertTrue(candidate.prefabs[key]["custom"])
            self.assertIs(base.prefabs[key], self.catalog.prefabs[key])
        (self.package / "Skins" / (skins[0].identifier + ".png")).write_bytes(png())
        with self.assertRaisesRegex(ValueError, "冲突"):
            Textures().with_imports(self.catalog, copied)

    def test_mod_asset_aliases_and_extension_components(self):
        manifest = ET.parse(self.base / "filelist.xml")
        ET.SubElement(manifest.getroot(), "Dependency", identifier="vanilla_art", names="Vanilla")
        ET.SubElement(manifest.getroot(), "ItemExtensions", file="%ModDir%/extensions.xml")
        manifest.write(self.base / "filelist.xml", encoding="utf-8")
        (self.base / "extensions.xml").write_text(
            """
            <ItemExtensions>
              <Extension identifier="testpump"><WorkstationComponent JobTitle="test"/></Extension>
              <Extension identifier="for_pumps" tags="pump"><Controller Output="on"/></Extension>
            </ItemExtensions>""",
            encoding="utf-8",
        )
        doc = ET.parse(self.base / "items.xml")
        item = doc.getroot().find("Item")
        ET.SubElement(item, "LightComponent", range="42")
        light = ET.SubElement(item, "LightComponent", range="80")
        ET.SubElement(light, "LightTexture", texture="%ModDir:vanilla_art%/image.png")
        doc.write(self.base / "items.xml", encoding="utf-8")
        self.open_catalog()
        skin = build(self.catalog, "testpump", png())
        one, two = skin.definition.findall("LightComponent")
        self.assertEqual(one.get("range"), "42")
        self.assertEqual(two.find("LightTexture").get("texture"), "%ModDir:Vanilla%/image.png")
        self.assertEqual(skin.xml.find("WorkstationComponent").get("JobTitle"), "test")
        self.assertIsNone(skin.xml.find("Controller"))
        self.assertEqual(len(skin.definition.findall("Controller")), 1)

    @unittest.skipUnless(
        shutil.which("pwsh") and (GAME / "Barotrauma.dll").is_file(), "需要 PowerShell 7 和已安装的游戏程序集"
    )
    def test_real_game_loads_export_and_mod_parent(self):
        skins = self.make_package()
        command = r"""
            $ErrorActionPreference = 'Stop'
            [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
            [Environment]::CurrentDirectory = $env:GAME
            $null = [Reflection.Assembly]::LoadFrom("$env:GAME\Barotrauma.dll")
            foreach ($dir in $env:BASE, $env:PACK) {
                $load = [Barotrauma.ContentPackage]::TryLoad("$dir\filelist.xml")
                if (!$load.IsSuccess -or $load.Value.FatalLoadErrors.Length) { throw "Invalid package $dir" }
                foreach ($file in $load.Value.AllFiles) {
                    if ($file -is [Barotrauma.ItemFile] -or $file -is [Barotrauma.StructureFile]) { $file.LoadFile() }
                    if ($file -is [Barotrauma.SubmarineFile]) { $doc = [Barotrauma.SubmarineInfo]::OpenFile($file.Path.FullPath) }
                }
            }
            if (@($doc.Root.Elements()).Count -ne 3) { throw 'Wrong entity count' }
            $item = [Barotrauma.ItemPrefab]::Prefabs.get_Item($env:ITEM)
            $wall = [Barotrauma.StructurePrefab]::Prefabs.get_Item($env:WALL)
            $decal = [Barotrauma.StructurePrefab]::Prefabs.get_Item($env:DECAL)
            foreach ($p in $item, $wall, $decal) {
                if (![IO.File]::Exists($p.Sprite.FilePath.FullPath)) { throw 'Missing game texture' }
            }
            if ($item.ParentPrefab.Identifier.Value -ne 'testpump' -or
                $item.ConfigElement.GetChildElement('Pump').Element.Attribute('maxflow').Value -ne '875' -or
                @($item.ConfigElement.GetChildElement('ConnectionPanel').Elements()).Count -ne 2 -or
                $item.MinScale -ne [single]0.3 -or $item.MaxScale -ne [single]2.5 -or
                $item.Sprite.SourceRect.Width -ne 32 -or $item.InventoryIcon.SourceRect.Height -ne 16 -or
                $item.BrokenSprites.Length -ne 0 -or $item.DecorativeSprites.Length -ne 0) { throw 'Wrong variant' }
            if (!$wall.Body -or $wall.BodyHeight -ne 15 -or $decal.Body -or $decal.ResizeHorizontal) { throw 'Wrong body' }
        """
        env = dict(
            os.environ,
            GAME=str(GAME),
            BASE=str(self.base),
            PACK=str(self.package),
            ITEM=skins[0].identifier,
            WALL=skins[1].identifier,
            DECAL=skins[2].identifier,
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
            env=env,
            text=True,
            encoding="utf-8",
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

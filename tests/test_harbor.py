import base64
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image

from blueprint import decode, encode, new_design
from harbor import connectors
from studio import Conflict, Studio
from textures import asset_folder


class HarborTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        core = self.home / "Content"
        core.mkdir()
        (core / "Vanilla.xml").write_text('<contentpackage name="Vanilla"/>', encoding="utf-8")
        dlc = self.home / "DLC" / "Harbor"
        dlc.mkdir(parents=True)
        (dlc / "filelist.xml").write_text(
            '<contentpackage name="Home &amp; Harbor Expansion" steamappid="3714450">'
            '<Technology file="%ModDir%/Research.xml"/><Item file="%ModDir%/Items.xml"/>'
            '<PurchasableOutpostModules file="%ModDir%/Store.xml"/>'
            '<OutpostModule file="%ModDir%/Clinic.sub"/></contentpackage>',
            encoding="utf-8",
        )
        (dlc / "Research.xml").write_text(
            '<Technologies><Technology identifier="medicine"/></Technologies>', encoding="utf-8"
        )
        (dlc / "Items.xml").write_text(
            '<Items><Item identifier="steel" category="Material"><Sprite sourcerect="0,0,16,16"/></Item></Items>',
            encoding="utf-8",
        )
        (dlc / "Store.xml").write_text(
            '<PurchasableOutpostModules><PurchasableOutpostModule identifier="clinic" category="medical" '
            'modulefile="%ModDir%/Clinic.sub" price="600" TimeStepsToBuild="2" MaxCountPerCategory="1">'
            '<ResourceCost item="steel" amount="3"/><RequiredResearch identifier="medicine"/>'
            '</PurchasableOutpostModule></PurchasableOutpostModules>',
            encoding="utf-8",
        )
        self.original = dlc / "Clinic.sub"
        root = new_design("Clinic", "OutpostModule", "1.0", "Vanilla")
        ET.SubElement(root, "Hull", ID="1", rect="0,100,200,100")
        ET.SubElement(root, "Gap", ID="2", rect="-4,90,8,80", horizontal="true")
        self.original.write_bytes(encode(root))
        (self.home / "config_player.xml").write_text(
            '<config><contentpackages><corepackage path="Content/Vanilla.xml"/>'
            '<regularpackages><package path="DLC/Harbor/filelist.xml"/></regularpackages></contentpackages></config>',
            encoding="utf-8",
        )
        self.editor = Studio(
            self.home, self.home / "Projects", self.home / "Originals", "1.0", workshop=self.home / "Workshop"
        )
        self.addCleanup(self.editor.pool.shutdown)
        self.open("Clinic", "mod")

    def call(self, action, **args):
        return self.editor.dispatch(
            dict(session=self.editor.session, revision=self.editor.revision, action=action, **args)
        )

    def open(self, name, source):
        row = next(r for r in self.call("library", source=source)["items"] if r["name"] == name)
        return self.call("open", key=row["key"], discard=True)

    def test_project_and_package_roundtrip(self):
        old = self.original.read_bytes()
        first = self.call("save_options")
        self.assertTrue(first["dlcEnabled"])
        self.assertEqual(first["directions"], ["Left"])
        self.assertEqual(first["harbor"]["price"], 600)
        self.assertEqual(first["harbor"]["requiredResearch"], "medicine")
        self.assertEqual(first["harbor"]["materials"], [dict(item="steel", amount=3)])
        patch = dict(price=750, timeStepsToBuild=0, maxCountPerCategory=3, requiredResearch="",
                     materials=[dict(item="steel", amount=1), dict(item="steel", amount=4)])
        preview = self.call("save_options", harbor=patch)
        self.assertFalse(preview["committed"])
        self.assertEqual(self.call("save_options"), first)
        saved = self.call("save", name="北港诊所", harbor=patch, description="医疗与急救")
        self.assertTrue((asset_folder(Path(saved["path"])) / "Harbor.json").is_file())
        self.open("北港诊所", "project")
        settings = self.call("save_options")["harbor"]
        self.assertEqual(settings["price"], 750)
        self.assertEqual(settings["materials"], [dict(item="steel", amount=5)])
        with ZipFile(BytesIO(self.call("export", pack=True))) as archive:
            manifest = ET.fromstring(archive.read("北港诊所/filelist.xml"))
            self.assertEqual(manifest.find("Dependency").get("steamappids"), "3714450")
            self.assertEqual(manifest.find("OutpostModule").get("file"), "%ModDir%/北港诊所.sub")
            self.assertEqual(manifest.find("PurchasableOutpostModules").get("file"), "%ModDir%/Harbor.xml")
            module = ET.fromstring(archive.read("北港诊所/Harbor.xml"))[0]
            self.assertEqual(module.get("Sold"), "true")
            self.assertEqual(module.get("TimeStepsToBuild"), "0")
            self.assertIsNone(module.find("RequiredResearch"))
            self.assertEqual(module.get("modulefile"), "%ModDir%/北港诊所.sub")
            self.assertEqual(module.get("MaxCountPerCategory"), "3")
            text = ET.fromstring(archive.read("北港诊所/Harbor.zh.xml"))
            self.assertEqual(text.findtext(module.get("name")), "北港诊所")
            self.assertEqual(text.findtext(module.get("description")), "医疗与急救")
        target = Path(self.call("publish")["path"])
        self.assertEqual(decode(target.read_bytes()).get("GapPositions"), "Left")
        self.open("北港诊所", "local")
        self.assertEqual(self.call("save_options")["harbor"], settings)
        options = dict(update=True, harbor=dict(price=0, requiredResearch="medicine"))
        plan = self.call("publish", **options)
        self.call("publish", confirmation=plan["confirmation"], **options)
        updated = ET.parse(target.parent / "Harbor.xml").getroot()[0]
        self.assertEqual(updated.get("identifier"), module.get("identifier"))
        self.assertEqual(updated.find("RequiredResearch").get("identifier"), "medicine")
        self.assertEqual(updated.get("price"), "0")
        self.assertEqual(decode(target.read_bytes()).get("price"), "0")
        self.assertEqual(self.original.read_bytes(), old)

    def test_purchase_override_follows_enabled_packages(self):
        folder = self.home / "LocalMods" / "Price"
        folder.mkdir(parents=True)
        (folder / "filelist.xml").write_text(
            '<contentpackage name="Price"><PurchasableOutpostModules file="%ModDir%/store.xml"/></contentpackage>',
            encoding="utf-8",
        )
        store = folder / "store.xml"

        def change(attrs):
            store.write_text(
                '<PurchasableOutpostModules><Override><PurchasableOutpostModule identifier="clinic" '
                f'category="medical" modulefile="DLC/Harbor/Clinic.sub" {attrs}/></Override></PurchasableOutpostModules>',
                encoding="utf-8",
            )
            mods = self.call("mods")
            key = next(row["key"] for row in mods["items"] if row["name"] == "Price")
            self.call("apply_mods", enabled=[*mods["gameEnabled"], key], token=mods["token"])
            return self.call("save_options")["harbor"]

        self.assertEqual(change('price="47"')["price"], 47)
        self.assertFalse(change('Sold="false"')["enabled"])
        settings = self.call("mods")
        self.call("apply_mods", enabled=settings["gameEnabled"], token=settings["token"])
        self.assertEqual(self.call("save_options")["harbor"]["price"], 600)
        self.call("save_options", harbor={"price": 330}, dryRun=False)
        self.assertEqual(change('price="79"')["price"], 330)
        self.call("undo")
        self.assertEqual(self.call("save_options")["harbor"]["price"], 79)
        self.call("redo")
        self.assertEqual(self.call("save_options")["harbor"]["price"], 330)

    def test_module_collisions_follow_filenames_with_or_without_harbor(self):
        module = decode(self.original.read_bytes())
        module.set("name", "内部名称")
        self.original.write_bytes(encode(module))
        self.call("reload")
        for kind in ("OutpostModule", "Ruin"):
            self.call("new", kind=kind, name="Clinic", discard=True)
            with self.assertRaisesRegex(ValueError, "同名"):
                self.call("publish")
            with self.assertRaisesRegex(ValueError, "同名"):
                self.call("export", pack=True)
        self.open("内部名称", "mod")
        self.call("save", name="本地诊所")
        self.call("publish")
        self.assertFalse(self.call("save_options")["nameInUse"])
        self.assertTrue(self.call("publish", review=True)["unchanged"])
        with ZipFile(BytesIO(self.call("export", pack=True))) as archive:
            self.assertIn("本地诊所/Harbor.xml", archive.namelist())

    def test_local_harbor_preserves_player_text_and_custom_settings(self):
        target = Path(self.call("publish", name="本地诊所")["path"])
        en = target.parent / "Harbor.en.xml"
        text = ET.parse(en)
        text.getroot()[1].text = "A local clinic"
        ET.SubElement(text.getroot(), "player.note").text = "keep"
        text.write(en, encoding="utf-8")
        original = en.read_bytes()
        self.open("本地诊所", "local")
        args = dict(update=True, harbor={"price": 450}, description="医疗站")
        plan = self.call("publish", **args)
        self.assertNotIn(en.name, plan["replacement"]["files"])
        self.call("publish", **args, confirmation=plan["confirmation"])
        self.assertEqual(en.read_bytes(), original)
        self.assertEqual(ET.parse(target.parent / "Harbor.zh.xml").getroot()[1].text, "医疗站")
        cfg = target.parent / "Harbor.xml"
        data = ET.parse(cfg)
        data.getroot()[0].set("custom", "keep")
        data.write(cfg, encoding="utf-8")
        self.open("本地诊所", "local")
        with self.assertRaisesRegex(ValueError, "自定义港口配置"):
            self.call("publish", update=True, harbor={"price": 460})
        self.assertEqual(ET.parse(cfg).getroot()[0].get("custom"), "keep")

    def test_guard_undo_and_conflicts(self):
        first = self.call("save_options")
        self.call("save_options", harbor={"timeStepsToBuild": 5}, dryRun=False)
        with self.assertRaises(Conflict):
            self.editor.dispatch(dict(action="save_options", harbor={"price": 220}, dryRun=False,
                                      session=first["session"], revision=first["revision"]))
        self.call("undo")
        self.assertEqual(self.call("save_options")["harbor"]["timeStepsToBuild"], 2)
        self.call("redo")
        self.assertEqual(self.call("save_options")["harbor"]["timeStepsToBuild"], 5)
        self.assertRaises(ValueError, self.call, "publish")
        self.assertRaises(ValueError, self.call, "publish", name="诊所", harbor=dict(requiredResearch="missing"))
        with self.assertRaises(ValueError):
            self.call("publish", name="诊所", harbor=dict(materials=[dict(item="missing", amount=1)]))
        self.assertRaises(ValueError, self.call, "save", name="诊所", harbor=dict(timeStepsToBuild=-1))
        self.assertFalse((self.home / "LocalMods" / "诊所").exists())
        saved = Path(self.call("save", name="诊所")["path"])
        (asset_folder(saved) / "Harbor.json").write_text("{}", encoding="utf-8")
        self.assertRaises(ValueError, self.call, "save")
        local = Path(self.call("publish")["path"])
        self.open("诊所", "local")
        config = local.parent / "Harbor.xml"
        config.write_text("<Other/>", encoding="utf-8")
        self.assertRaises(ValueError, self.call, "publish", update=True, harbor=dict(price=111))
        self.assertEqual(config.read_text(encoding="utf-8"), "<Other/>")

    def test_connections_and_unfinished_project(self):
        root = decode(self.original.read_bytes())
        ET.SubElement(root, "Hull", ID="3", rect="200,100,200,100")
        ET.SubElement(root, "Gap", ID="4", rect="196,90,8,80")
        ET.SubElement(root, "Gap", ID="5", rect="60,104,60,8")
        door = ET.SubElement(root, "Item", linked="2")
        ET.SubElement(door, "Door", UseBetweenOutpostModules="false")
        self.assertEqual(connectors(root), ["Top"])
        port = ET.SubElement(root, "Item", rect="80,110,20,20")
        ET.SubElement(port, "DockingPort")
        self.assertEqual(connectors(root), [])
        self.call("new", kind="OutpostModule", name="草稿")
        self.call("save", harbor={"enabled": True})
        self.open("草稿", "project")
        self.assertTrue(self.call("save_options")["issues"])
        self.assertRaisesRegex(ValueError, "舱室", self.call, "publish")
        local = Path(self.call("publish", harbor={"enabled": False})["path"])
        self.assertIsNone(ET.parse(local.parent / "filelist.xml").find("PurchasableOutpostModules"))

    def test_module_with_textures_and_local_update(self):
        image = BytesIO()
        Image.new("RGBA", (14, 8), "navy").save(image, "PNG")
        skin = self.call("texture", name="门牌", data=base64.b64encode(image.getvalue()).decode())["key"]
        self.call("edit", operations=[dict(op="add", identifier=skin, x=32, y=20)], dryRun=False)
        path = Path(self.call("save", name="门诊室")["path"])
        assets = asset_folder(path)
        self.assertTrue((assets / "Skins" / (skin + ".png")).is_file())
        self.assertTrue((assets / "Harbor.json").is_file())
        self.open("门诊室", "project")
        self.call("save", harbor={"price": 2200})
        self.open("门诊室", "project")
        self.assertEqual(self.call("save_options")["harbor"]["price"], 2200)
        target = Path(self.call("publish")["path"])
        self.assertTrue((target.parent / "Skins" / (skin + ".png")).is_file())
        self.assertTrue((target.parent / "Harbor.xml").is_file())
        options = dict(update=True, harbor={"price": 2280})
        before = {f.relative_to(target.parent): f.read_bytes() for f in target.parent.rglob("*") if f.is_file()}
        plan = self.call("publish", **options)
        result = self.call("publish", confirmation=plan["confirmation"], **options)
        self.assertEqual(ET.parse(target.parent / "Harbor.xml").getroot()[0].get("price"), "2280")
        for path, data in before.items():
            self.assertEqual((Path(result["backup"]) / path).read_bytes(), data)
            if path.parts[0] == "Skins":
                self.assertEqual((target.parent / path).read_bytes(), data)
        self.open("门诊室", "local")
        options = dict(update=True, harbor={"price": 2350})
        plan = self.call("publish", **options)
        self.call("publish", confirmation=plan["confirmation"], **options)
        self.assertEqual(ET.parse(target.parent / "Harbor.xml").getroot()[0].get("price"), "2350")

    def test_submarine_sale_settings(self):
        self.call("new", name="远帆", kind="Player")
        options = dict(price=12345, ismanuallyoutfitted=True, tier=2, recommendedcrewsizemin=4)
        self.call("save", ship=options)
        self.open("远帆", "project")
        result = self.call("save_options")["ship"]
        for key, value in options.items():
            self.assertEqual(result[key], value)
        target = Path(self.call("publish")["path"])
        root = decode(target.read_bytes())
        self.assertEqual(root.get("price"), "12345")
        self.assertEqual(root.get("ismanuallyoutfitted"), "true")
        self.assertEqual(root.get("initialsuppliesspawned"), "false")

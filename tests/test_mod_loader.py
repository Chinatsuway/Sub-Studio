import codecs
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

from mod_loader import ModList, package_key


class ModListTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.game = home / "游戏"
        self.workshop = home / "WorkshopMods/Installed"
        self.cfg = self.game / "config_player.xml"
        self.core = self.manifest("Content/Vanilla.xml", 'name="Vanilla" corepackage="true"')
        attrs = 'name="A &amp; B" steamworkshopid="9999" modversion="1.4"'
        self.local = self.manifest("LocalMods/本地 & 测试/filelist.xml", attrs + ' altnames="Old Mod"')
        self.remote = self.manifest(self.workshop / "9999/filelist.xml", attrs)
        self.dlc = self.manifest("DLC/Home & Harbor/filelist.xml", 'name="扩展"')
        self.manifest("LocalMods/核心包/filelist.xml", 'name="Other Core" corepackage="True"')

    def manifest(self, path, attrs):
        path = self.game / path
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(f"<ContentPackage {attrs}/>", encoding="utf-8")
        return path

    def scan(self):
        return ModList(self.game, self.workshop)

    def config(self, regular, encoding="utf-8-sig"):
        prefix = (
            '<config language="English" autoordermodlist="true">\r\n'
            '  <!--ignore <regularpackages/>--><audio volume="0.5"/>\r\n'
            '  <contentpackages>\r\n    <!--Vanilla--><corepackage path="Content/Vanilla.xml" />\r\n    '
        )
        suffix = '\r\n  </contentpackages>\r\n  <player name="中文 &amp; English" />\r\n</config>\r\n'
        self.cfg.write_bytes((prefix + regular + suffix).encode(encoding))
        return prefix, suffix

    def test_discover_distinct_sources_and_explicit_paths(self):
        custom = self.manifest("extra.xml", 'name="定制"')
        self.config(
            '<regularpackages><package path="extra.xml"/><package name="Old Mod"/>'
            f'<package path="{self.remote.as_posix()}"/></regularpackages>'
        )
        mods = self.scan()
        self.assertEqual(mods.language, "english")
        self.assertTrue(mods.auto_order and mods.can_write)
        self.assertEqual(mods.core, self.core)
        self.assertEqual(mods.paths(mods.enabled), [custom, self.local, self.remote])
        self.assertEqual(len(mods.items), 4)
        copies = [item for item in mods.items if item["workshopId"] == "9999"]
        self.assertEqual([item["source"] for item in copies], ["local", "workshop"])
        self.assertNotEqual(copies[0]["key"], copies[1]["key"])
        self.assertEqual(copies[0]["version"], "1.4")
        self.assertEqual(mods.token, self.scan().token)
        self.remote.write_text('<contentpackage name="更新"/>', encoding="utf-8")
        self.assertNotEqual(mods.token, self.scan().token)

    def test_write_preserves_user_data_and_package_paths(self):
        prefix, suffix = self.config(
            "<regularpackages>\r\n      <!--包说明-->\r\n      <package\r\n"
            '        path="LocalMods\\本地 &amp; 测试\\filelist.xml" note="keep" />\r\n'
            "      <!--保留尾注-->\r\n    </regularpackages>"
        )
        mods = self.scan()
        raw = self.cfg.read_bytes()
        mods.write(mods.enabled)
        self.assertEqual(self.cfg.read_bytes(), raw)
        selection = [self.remote, self.dlc, self.local]
        mods.write([package_key(path) for path in selection])
        raw = self.cfg.read_bytes()
        self.assertTrue(raw.startswith(codecs.BOM_UTF8 + prefix.encode()))
        self.assertTrue(raw.endswith(suffix.encode()))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        items = ET.fromstring(raw).findall("contentpackages/regularpackages/package")
        self.assertEqual(
            [item.get("path") for item in items],
            [
                self.remote.as_posix(),
                "DLC/Home & Harbor/filelist.xml",
                "LocalMods\\本地 & 测试\\filelist.xml",
            ],
        )
        self.assertEqual(items[-1].get("note"), "keep")
        self.assertIn("<!--包说明-->", raw.decode())
        self.assertIn("<!--保留尾注-->", raw.decode())
        reread = self.scan()
        self.assertEqual(reread.paths(reread.enabled), selection)
        reread.write([])
        self.assertFalse(self.scan().enabled)
        self.assertTrue(all(path.is_file() for path in selection))

    def test_missing_enabled_package_is_retained_until_removed(self):
        self.config(
            '<regularpackages><!--丢失的包--><package path="LocalMods/Gone/filelist.xml"/></regularpackages>'
        )
        self.remote.write_text("<contentpackage>")
        mods = self.scan()
        gone = mods.enabled[0]
        item = next(row for row in mods.items if row["key"] == gone)
        self.assertEqual(item["name"], "丢失的包")
        self.assertTrue(item["error"])
        valid = package_key(self.local)
        before = self.cfg.read_bytes()
        for invalid in (
            [package_key(self.remote)],
            [package_key(self.core)],
            ["../filelist.xml"],
            [valid] * 2,
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                mods.write(invalid)
        self.assertEqual(self.cfg.read_bytes(), before)
        mods.write([valid, gone])
        reread = self.scan()
        self.assertEqual(reread.enabled, [valid, gone])
        reread.write([valid])
        self.assertEqual(self.scan().enabled, [valid])

    def test_empty_utf16_list_and_external_change(self):
        self.config("<RegularPackages />", encoding="utf-16")
        selection = [package_key(self.dlc)]
        self.scan().write(selection)
        self.assertTrue(self.cfg.read_bytes().startswith(codecs.BOM_UTF16_LE))
        mods = self.scan()
        self.assertEqual(mods.enabled, selection)
        newer = self.cfg.read_bytes().replace("0.5".encode("utf-16-le"), "0.4".encode("utf-16-le"))
        self.cfg.write_bytes(newer)
        with self.assertRaisesRegex(ValueError, "重新读取"):
            mods.write([])
        self.assertEqual(self.cfg.read_bytes(), newer)

    def test_compact_list_last_package_self_closing(self):
        self.config('<regularpackages><package path="DLC/Home &amp; Harbor/filelist.xml"/></regularpackages>')
        self.scan().write([package_key(self.local)])
        self.assertEqual(self.scan().enabled, [package_key(self.local)])

    def test_unreadable_disabled_manifest_does_not_prevent_other_mods_loading(self):
        self.config("<regularpackages/>")
        self.remote.write_bytes(b'<?xml version="1.0" encoding="unknown-encoding"?><contentpackage/>')
        mods = self.scan()
        invalid = next(item for item in mods.items if item["key"] == package_key(self.remote))
        self.assertTrue(invalid["error"])
        mods.write([package_key(self.local)])
        self.assertEqual(self.scan().enabled, [package_key(self.local)])

    def test_missing_or_ambiguous_config_is_not_overwritten(self):
        mods = self.scan()
        self.assertFalse(mods.can_write)
        self.assertEqual(mods.paths([package_key(self.local)]), [self.local])
        with self.assertRaisesRegex(ValueError, "先启动"):
            mods.write([])
        self.assertFalse(self.cfg.exists())
        self.config("<regularpackages/><regularpackages/>")
        previous = self.cfg.read_bytes()
        self.assertFalse(self.scan().can_write)
        with self.assertRaises(ValueError):
            self.scan().write([package_key(self.local)])
        self.assertEqual(self.cfg.read_bytes(), previous)

    def test_failed_replacement_retains_original_and_removes_temporary_file(self):
        self.config("<regularpackages/>")
        previous = self.cfg.read_bytes()
        with patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.scan().write([package_key(self.local)])
        self.assertEqual(self.cfg.read_bytes(), previous)
        self.assertFalse(list(self.game.glob(".substudio-*")))

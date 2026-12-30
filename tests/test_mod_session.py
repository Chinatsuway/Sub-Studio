import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from blueprint import encode, new_design
from studio import Studio


class ModSessionTests(unittest.TestCase):
    def setUp(self):
        self.prepare_game()
        self.editor = self.start_editor()
        state = self.call("mods")
        keys = {mod["name"]: mod["key"] for mod in state["items"]}
        self.first, self.second = keys["甲"], keys["乙"]

    def prepare_game(self):
        self.home = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.game = self.home / "Game"
        self.workshop = self.home / "Workshop"
        self.workshop.mkdir()
        content = self.game / "Content"
        (content / "ContentPackages").mkdir(parents=True)
        (content / "ContentPackages/Vanilla.xml").write_text(
            '<contentpackage name="Vanilla" corepackage="true"><Item file="Content/items.xml"/></contentpackage>',
            encoding="utf-8",
        )
        pump = '<Item identifier="pump"><Sprite sourcerect="0,0,32,16"/></Item>'
        (content / "items.xml").write_text(f"<Items>{pump}</Items>", encoding="utf-8")
        (content / "Test.sub").write_bytes(encode(new_design("Test", "Player", "1.0", "Vanilla")))
        for name in ("甲", "乙"):
            folder = self.game / "LocalMods" / name
            folder.mkdir(parents=True)
            (folder / "filelist.xml").write_text(
                f'<contentpackage name="{name}" modversion="1.0" corepackage="false">'
                '<Item file="%ModDir%/items.xml"/><Text file="%ModDir%/names.xml"/></contentpackage>',
                encoding="utf-8",
            )
            (folder / "items.xml").write_text(f"<Override>{pump}</Override>", encoding="utf-8")
            (folder / "names.xml").write_text(
                f'<texts language="Simplified Chinese"><submarine.name.test>{name}艇</submarine.name.test></texts>',
                encoding="utf-8",
            )
        self.config = self.game / "config_player.xml"
        self.config.write_text(
            '<config><contentpackages><corepackage path="Content/ContentPackages/Vanilla.xml"/>'
            '<regularpackages><package path="LocalMods/甲/filelist.xml"/></regularpackages>'
            "</contentpackages></config>",
            encoding="utf-8",
        )

    def start_editor(self):
        editor = Studio(
            self.game,
            projects=self.home / "Projects",
            extracted=self.home / "Save/sub",
            version="1.0",
            workshop=self.workshop,
        )
        self.addCleanup(editor.pool.shutdown)
        return editor

    def call(self, action, **args):
        return self.editor.dispatch(
            dict(action=action, session=self.editor.session, revision=self.editor.revision, **args)
        )

    def apply(self, enabled, *, write=False, token=None):
        if token is None:
            token = self.call("mods")["token"]
        return self.call("apply_mods", enabled=enabled, writeGame=write, token=token)

    def assert_resources(self, package, display):
        self.assertEqual(self.call("prefabs", q="pump")["items"][0]["package"], package)
        self.assertEqual(self.call("library")["items"][0]["display"], display)

    def test_session_order_rebuilds_prefabs_and_library_until_following_game_again(self):
        before = self.config.read_bytes()
        initial = self.call("mods")
        self.assertTrue(initial["followsGame"])
        self.assertEqual(initial["enabled"], [self.first])
        self.assert_resources("甲", "甲艇")
        changed = self.apply([self.second, self.first])
        self.assertFalse(changed["gameWritten"])
        self.assertGreater(changed["catalogRevision"], initial["catalogRevision"])
        self.assert_resources("乙", "乙艇")
        self.call("reload")
        state = self.call("mods")
        self.assertFalse(state["followsGame"])
        self.assertEqual(state["gameEnabled"], [self.first])
        self.assertEqual(state["enabled"], [self.second, self.first])
        self.assert_resources("乙", "乙艇")
        self.apply([self.first, self.second])
        self.assert_resources("甲", "甲艇")
        self.apply([])
        self.call("reload")
        self.assert_resources("Vanilla", "Test")
        self.apply(state["gameEnabled"])
        self.assertTrue(self.call("mods")["followsGame"])
        self.assert_resources("甲", "甲艇")
        self.assertEqual(self.config.read_bytes(), before)

    def test_write_session_selection_and_preserve_unsaved_edits_and_undo(self):
        self.call("open", key=self.call("library")["items"][0]["key"])
        edited = self.call(
            "edit", operations=[{"op": "add", "identifier": "pump", "x": 8, "y": 16}], dryRun=False
        )
        self.assertEqual(self.call("scene")["entities"][0]["package"], "甲")
        enabled = [self.second, self.first]
        self.apply(enabled)
        saved = self.apply(enabled, write=True)
        self.assertTrue(saved["gameWritten"])
        self.assertEqual(saved["document"], edited["document"])
        self.assertTrue(saved["dirty"])
        self.assertTrue(saved["canUndo"])
        self.assertEqual(self.call("scene")["entities"][0]["package"], "乙")
        self.assertFalse(self.call("undo")["dirty"])
        self.assertEqual(self.call("scene")["entities"], [])
        self.call("redo")
        self.assertEqual(self.call("scene")["entities"][0]["package"], "乙")
        restarted = self.start_editor().dispatch({"action": "mods"})
        self.assertTrue(restarted["followsGame"])
        self.assertEqual(restarted["enabled"], enabled)
        self.assertEqual(restarted["gameEnabled"], enabled)

    def test_invalid_key_and_external_changes_do_not_replace_state(self):
        self.assert_resources("甲", "甲艇")
        state = self.call("status")
        original = self.config.read_bytes()
        with self.assertRaises(ValueError):
            self.apply([self.second, "unknown"], write=True)
        self.assertEqual(self.call("status"), state)
        self.assertEqual(self.config.read_bytes(), original)
        old = self.call("mods")
        external = original.replace("甲".encode(), "乙".encode())
        self.config.write_bytes(external)
        with self.assertRaises(ValueError):
            self.apply([], write=True, token=old["token"])
        self.assertEqual(self.config.read_bytes(), external)
        self.assertEqual(self.call("status"), state)
        self.assert_resources("甲", "甲艇")
        self.call("reload")
        self.assert_resources("乙", "乙艇")

    @unittest.skipUnless(os.name == "nt", "Windows prevents replacement while this file is open.")
    def test_locked_game_config_does_not_commit_a_catalog_change(self):
        self.assert_resources("甲", "甲艇")
        before = self.call("status")
        original = self.config.read_bytes()
        with self.config.open("rb"), self.assertRaises((OSError, ValueError)):
            self.apply([self.second], write=True)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertEqual(self.call("status"), before)
        self.assert_resources("甲", "甲艇")
        self.assertTrue(self.apply([self.second], write=True)["gameWritten"])
        self.assert_resources("乙", "乙艇")

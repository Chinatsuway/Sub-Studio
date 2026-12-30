import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from preferences import DEFAULTS, Preferences
from tests import test_editor as editor


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "preferences/editor.json"
        self.prefs = Preferences(self.path)

    def test_patch_is_persistent_and_independent_of_caller(self):
        initial = self.prefs.read()
        self.assertEqual(initial, DEFAULTS)
        initial["snapping"]["grid"] = False
        self.assertTrue(self.prefs.read()["snapping"]["grid"])
        self.assertEqual(self.prefs.update({"snapping": {"grid": True}}), DEFAULTS)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.prefs.revision, 0)
        changed = self.prefs.update(
            {"snapping": {"grid": False, "tolerance": 12}, "circuit": {"columnGap": 0}}
        )
        self.assertEqual(changed["arrange"], DEFAULTS["arrange"])
        self.assertEqual(changed["circuit"]["rowGap"], DEFAULTS["circuit"]["rowGap"])
        self.assertEqual(self.prefs.revision, 1)
        self.assertEqual(Preferences(self.path).read(), changed)
        changed["arrange"]["spacing"] = 0
        self.assertEqual(self.prefs.read()["arrange"]["spacing"], DEFAULTS["arrange"]["spacing"])
        with patch("preferences.atomic_save") as save:
            self.prefs.update({"snapping": {"tolerance": 12}})
            save.assert_not_called()
        self.assertEqual(self.prefs.revision, 1)

    def test_rejected_patch_changes_nothing(self):
        self.prefs.update({"arrange": {"fixed": True, "reference": "room", "spacing": 24}})
        initial = self.prefs.read()
        for changes in (
            None,
            [],
            {"other": {}},
            {"snapping": None},
            {"circuit": {"tolerance": 4}},
            {"arrange": {"reference": "none"}},
            {"arrange": {"axis": "both"}},
            {"arrange": {"spacing": -1}},
            {"snapping": {"tolerance": 1}},
            {"snapping": {"tolerance": 15}},
            {"snapping": {"grid": 1}},
            {"circuit": {"columnGap": True}},
            {"circuit": {"route": "false"}},
            {"circuit": {"columnGap": 64, "rowGap": 1025}},
            {"circuit": {"rowGap": 3.2}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.prefs.update(changes)
        with (
            patch("preferences.atomic_save", side_effect=OSError("磁盘暂时不可用")),
            self.assertRaises(OSError),
        ):
            self.prefs.update({"arrange": {"spacing": 88}})
        self.assertEqual(self.prefs.revision, 1)
        self.assertEqual(initial, self.prefs.read())
        self.assertEqual(json.loads(self.path.read_text("utf8")), initial)


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class PreferenceWindows(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call

    def window(self):
        return editor.EditorTests.window(self, "?agent=1")

    def test_ordered_writes_external_sync_and_recovery(self):
        from playwright.sync_api import expect

        p = self.page
        other = self.window()
        p.locator("#snap-settings").click()
        other.locator("#snap-settings").click()
        before = self.call("status")
        p.locator("#snap-options [name=tolerance]").evaluate("""el=>{
            for(const n of [9,4,12,3,11]){
                el.value=n
                el.dispatchEvent(new Event('input',{bubbles:true}))
            }
        }""")
        self.assertEqual(p.locator("#snap-options output").text_content(), "11 px")
        expect(other.locator("#snap-options [name=tolerance]")).to_have_value("11")
        settings = self.call("settings")
        self.assertEqual(settings["settings"]["snapping"]["tolerance"], 11)
        with self.assertRaisesRegex(Exception, "tolerance"):
            p.evaluate("SubStudio.settings({snapping:{tolerance:28}})")
        self.assertEqual(p.locator("#snap-options output").text_content(), "11 px")
        p.evaluate("SubStudio.settings({snapping:{edges:false}})")
        self.assertFalse(self.call("settings")["settings"]["snapping"]["edges"])
        from_agent = self.call(
            "settings", changes={"snapping": {"surfaces": False}, "circuit": {"rowGap": 29}}
        )
        expect(other.locator("#snap-options [name=surfaces]")).not_to_be_checked()
        self.assertEqual(other.evaluate("SubStudio.settings()"), from_agent["settings"])
        stale = self.context.request.post(
            self.url + "api",
            data=dict(
                action="settings",
                session=before["session"],
                revision=before["revision"] - 1,
                changes={"arrange": {"spacing": 70}},
            ),
        )
        self.assertEqual(stale.status, 409)
        after = self.call("status")
        for key in ("revision", "session", "dirty", "canUndo", "canRedo"):
            self.assertEqual(after[key], before[key])
        self.assertGreater(after["settingsRevision"], before["settingsRevision"])
        self.assertEqual(self.call("settings")["settings"], from_agent["settings"])

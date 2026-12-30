import unittest

from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class CoverageUiTests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    window = editor.EditorTests.window
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call

    def report(self):
        self.page.locator("#analysis-bar .sector-keys").wait_for()
        self.page.locator("#right-content .coverage-report").wait_for()
        self.page.evaluate("SubStudio.ready()")
        state = self.state()
        self.assertEqual(state["analysis"]["mode"], "coverage")
        return state["analysis"]["report"]

    def original(self):
        ids = [2, 4, 6]
        rows = self.call("inspect", ids=ids, xml=True)["items"]
        state = self.state()
        return state["revision"], state["dirty"], [row["xml"] for row in rows]

    def test_selection_and_whole_ship(self):
        p = self.page
        before = self.original()
        self.call("focus", ids=[4, 6], mode="design")
        data = self.report()
        self.assertEqual(sorted(t["id"] for t in data["turrets"]), [4, 6])
        self.assertTrue(data["blind"])
        self.assertGreater(data["coveredPercent"], 0)
        sector = p.locator("[data-sector]").first
        initial = self.state()["rect"]
        sector.click()
        self.assertNotEqual(initial, self.state()["rect"])
        p.locator("#analysis-bar [data-action=analysis-fit]").click()
        p.keyboard.press("Escape")
        self.assertNotIn("analysis", self.state())
        self.assertFalse(p.locator("#analysis-bar").is_visible())
        self.assertEqual(self.state()["selected"], [4, 6])
        self.call("focus", ids=[4], mode="design")
        p.locator("[data-action=coverage-all]").first.click()
        self.assertEqual(self.report()["turrets"], data["turrets"])
        p.locator("#analysis-bar [data-action=analysis-close]").click()
        self.assertEqual(self.state()["selected"], [4])
        self.assertEqual(self.original(), before)

    def test_preview_swap_and_compare_without_editing(self):
        p = self.page
        before = self.original()
        self.call("focus", ids=[2], mode="design")
        p.locator("[data-action=coverage-all]").first.click()
        initial = self.report()
        self.assertFalse(initial.get("hypothetical"))
        self.assertEqual([slot["id"] for slot in initial["mounts"]], [2])
        picker = p.locator('[data-mount="2"]')
        self.assertEqual(picker.input_value(), "")
        self.assertTrue(picker.locator('option[value="coilgun"]').count())
        self.assertFalse(picker.locator('option[value="railgun"], option[value="searchlight"]').count())
        picker.select_option("coilgun")
        p.locator('[data-compare="trial"][aria-pressed="true"]').wait_for()
        trial = self.report()
        self.assertEqual(trial["hypothetical"], {"2": "coilgun"})
        self.assertEqual(trial["comparison"]["before"]["coveredPercent"], initial["coveredPercent"])
        self.assertGreater(trial["comparison"]["coveredDelta"], 0)
        self.assertEqual(len(trial["turrets"]), 3)
        self.assertEqual(trial["origin"], initial["origin"])
        p.locator('[data-compare="current"]').click()
        self.assertEqual(self.report()["coveredPercent"], initial["coveredPercent"])
        self.assertEqual(picker.input_value(), "coilgun")
        p.locator('[data-compare="trial"]').click()
        self.assertEqual(self.report()["coveredPercent"], trial["coveredPercent"])
        requested = p.evaluate("SubStudio.analyze({mode:'coverage',hypothetical:{2:'coilgun'},image:false})")
        self.assertEqual(requested["coverage"]["turrets"], trial["turrets"])
        self.assertNotIn("png", requested)
        p.locator("[data-trial-reset]").click()
        self.assertFalse(self.report().get("hypothetical"))
        self.assertEqual(picker.input_value(), "")
        self.assertEqual(self.original(), before)
        p.keyboard.press("Escape")
        self.assertNotIn("analysis", self.state())
        self.assertEqual(self.state()["selected"], [2])
        self.assertEqual(self.original(), before)

    def test_mixed_hardpoints_on_an_empty_blueprint(self):
        self.call("new", name="预留炮座", kind="Player", discard=True)
        added = self.call(
            "edit",
            dryRun=False,
            operations=[
                dict(op="add", identifier="turrethardpoint", x=-300, y=96),
                dict(op="add", identifier="largeturrethardpoint", x=100, y=96),
                dict(op="add", identifier="searchlight", x=-60, y=-80),
            ],
        )
        small, large, lamp = added["result"]["created"]
        self.call("focus", ids=[small, large], mode="design")
        initial = self.report()
        self.assertFalse(initial["turrets"])
        self.assertEqual(initial["blindPercent"], 100)
        self.assertEqual(initial["coveredPercent"], 0)
        self.assertNotIn(lamp, [s["id"] for s in initial["mounts"]])
        for key, choice in ((small, "coilgun"), (large, "railgun")):
            self.page.locator(f'[data-mount="{key}"]').select_option(choice)
            self.report()
        trial = self.report()
        self.assertEqual(trial["hypothetical"], {str(small): "coilgun", str(large): "railgun"})
        self.assertEqual(len(trial["turrets"]), 2)
        self.assertTrue(all(t["hypothetical"] for t in trial["turrets"]))
        self.assertEqual(trial["origin"], initial["origin"])
        self.assertGreater(trial["coveredPercent"], 0)
        self.assertEqual(self.state()["revision"], added["revision"])
        self.page.keyboard.press("Escape")
        self.assertNotIn("analysis", self.state())

import unittest

from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class CircuitUITests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    window = editor.EditorTests.window
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    edit = editor.EditorTests.edit
    wait_state = editor.EditorTests.wait_state
    screen = editor.EditorTests.screen

    def menu(self, action):
        self.page.locator(f'#popup [data-menu="{action}"]').click()

    def wire(self):
        self.page.locator("#right-content .trace-terminal").first.wait_for()
        view = self.state()["analysis"]
        self.assertEqual((view["mode"], view["ids"]), ("wire", [591]))
        self.assertEqual({e["id"] for e in view["report"]["ends"]}, {203, 329})
        self.assertEqual(view["report"]["direction"], [329, 203])

    def trace(self):
        p = self.page
        branches = p.locator("#right-content .supply-branch")
        branches.first.wait_for()
        view = self.state()["analysis"]
        self.assertEqual(view["mode"], "trace")
        report = view["report"]
        self.assertEqual(report["kind"], "power")
        self.assertEqual(set(report["sources"]), {267, 373, 374})
        self.assertEqual(branches.count(), 3)
        self.assertTrue(all(e["power"] for e in report["edges"]))
        return report

    def test_oxygen_generator_inspection_from_panel_and_pin(self):
        p = self.page
        self.call("focus", ids=[203], mode="wires")
        initial = self.state()
        original = self.call("scene")
        self.board.focus()
        p.mouse.move(*self.screen([697, -297]))
        p.keyboard.press("e")
        peer = p.locator('#device [data-device-id="203"] .cable-peer[data-wire="591"]')
        peer.click(button="right")
        self.menu("wire-only")
        self.wire()
        self.assertTrue(p.locator("#device").is_hidden())
        p.locator('#analysis-bar [data-action="trace-active"]').click()
        report = self.trace()
        self.assertEqual(report["ids"], [591])
        branch = p.locator("#right-content .supply-branch").filter(has_text="267")
        branch.click()
        self.assertEqual(branch.get_attribute("aria-pressed"), "true")
        self.assertEqual(
            p.locator("#right-content [data-inspect-wire]").evaluate_all(
                "els=>els.map(e=>+e.dataset.inspectWire)"
            ),
            [557, 558, 568, 570, 591],
        )
        p.locator('#right-content [data-branch="-1"]').click()
        self.assertEqual(p.locator("#right-content [data-inspect-wire]").count(), len(report["edges"]))
        p.locator('#right-content [data-inspect-wire="591"]').click()
        self.wire()
        p.keyboard.press("Escape")
        peer.wait_for()
        self.assertNotIn("analysis", self.state())
        self.assertEqual(self.state()["selected"], initial["selected"])
        peer.click(button="right")
        self.menu("trace")
        self.assertEqual(self.trace()["ids"], [591])
        p.locator('#right-content [data-inspect-wire="557"]').click()
        p.locator("#right-content .trace-terminal").first.wait_for()
        self.assertEqual(self.state()["analysis"]["ids"], [557])
        p.keyboard.press("Escape")
        peer.wait_for()
        p.locator('#device [data-device-id="203"] [data-pin="power_in"]').click(button="right")
        self.menu("trace")
        report = self.trace()
        self.assertEqual((report["ids"], report["pin"]), ([203], "power_in"))
        p.keyboard.press("Escape")
        peer.wait_for()
        self.assertEqual(self.state()["revision"], initial["revision"])
        self.assertFalse(self.state()["dirty"])
        self.assertEqual(self.call("scene")["entities"], original["entities"])

    def test_wire_menu_on_canvas_and_inspector(self):
        p = self.page
        self.call("focus", ids=[591], mode="wires")
        initial = self.state()
        point = self.screen([552, -168])
        p.mouse.click(*point, button="right")
        self.menu("wire-only")
        self.wire()
        p.mouse.click(*self.screen([552, -168]), button="right")
        self.menu("restore-wires")
        self.assertNotIn("analysis", self.state())
        p.mouse.click(*self.screen([552, -168]), button="right")
        self.menu("trace")
        self.assertEqual(self.trace()["ids"], [591])
        p.mouse.click(*self.screen([552, -168]))
        self.wire()
        crossing = self.screen([400, -168])
        hits = p.evaluate("point => SubStudio.pick(...point).map(e => e.id)", crossing)
        self.assertTrue({591, 606} <= set(hits))
        p.keyboard.down("Alt")
        try:
            p.mouse.click(*crossing)
        finally:
            p.keyboard.up("Alt")
        self.assertNotEqual(self.state()["analysis"]["ids"], [591])
        self.assertIn(self.state()["analysis"]["ids"][0], hits)
        p.keyboard.press("Escape")
        self.assertEqual(self.state()["selected"], [591])
        self.call("focus", ids=[203], mode="wires")
        link = p.locator('#right-content .wire-link [data-select="591"]')
        link.click(button="right")
        self.menu("trace")
        self.assertEqual(self.trace()["ids"], [591])
        p.keyboard.press("Escape")
        self.assertNotIn("analysis", self.state())
        link.click(button="right")
        self.menu("wire-only")
        self.wire()
        p.locator('#analysis-bar [data-action="analysis-close"]').click()
        self.assertNotIn("analysis", self.state())
        self.assertEqual(self.state()["selected"], [203])
        self.assertEqual(self.state()["revision"], initial["revision"])
        self.assertFalse(self.state()["dirty"])

    def test_circuit_preview_commit_and_undo(self):
        p = self.page
        rows = self.call("library", source="vanilla", kind="Player", q="Typhon2")["items"]
        key = next(r["key"] for r in rows if r["file"] == "Typhon2.sub")
        self.call("open", key=key, discard=True)
        ids = [914, 915, 1357, 1358, 1360, 1363, 1364, 1366, 1367, 1368]
        self.call("focus", ids=ids, mode="wires")
        initial = self.call("scene")
        panel = p.locator("#layout-panel.circuit-tool")
        apply = panel.locator("[data-apply]")

        def preview():
            panel.locator(".layout-result:not([aria-busy]) [data-total=move]").wait_for()
            p.evaluate("SubStudio.ready()")

        def open_panel():
            p.locator('#right-content [data-action="arrange-circuit"]').click()
            preview()

        open_panel()
        self.assertTrue(apply.is_enabled())
        self.assertEqual(panel.locator("[name=columnGap]").input_value(), "32")
        self.assertEqual(panel.locator("[name=rowGap]").input_value(), "16")
        self.assertEqual(panel.locator("[data-part]").count(), len(ids))
        self.assertEqual(panel.locator(".logic-column").count(), 5)
        self.assertEqual(int(panel.locator("[data-total=route] strong").inner_text()), 11)
        panel.locator("[data-before]").click()
        self.assertEqual(panel.locator("[data-before]").get_attribute("aria-pressed"), "true")
        panel.locator("[data-cancel]").click()
        panel.wait_for(state="detached")
        self.assertEqual(self.call("scene")["entities"], initial["entities"])
        self.assertEqual(initial["revision"], self.state()["revision"])
        open_panel()
        self.assertTrue(apply.is_enabled())
        with self.edit():
            apply.click()
        panel.wait_for(state="detached")
        result = self.call("scene")
        before = {e["id"]: e for e in initial["entities"]}
        after = {e["id"]: e for e in result["entities"]}
        self.assertEqual(before.keys(), after.keys())
        self.assertTrue(any(after[n]["rect"] != before[n]["rect"] for n in ids))
        for n, e in after.items():
            self.assertEqual(e.get("pins"), before[n].get("pins"))
            self.assertEqual(e.get("endpoints"), before[n].get("endpoints"))
        self.assertTrue(all(after[n]["room"] == 472 for n in ids))
        self.assertLess(after[914]["rect"][0], after[1358]["rect"][0])
        self.assertLess(after[1358]["rect"][0], after[1364]["rect"][0])
        with self.edit():
            p.keyboard.press("Control+z")
        self.assertEqual(self.call("scene")["entities"], initial["entities"])

    def test_inspection_restores_layers_and_leaves_no_stale_controls(self):
        p = self.page
        revision = self.state()["revision"]

        def isolate(hide=False):
            self.call("focus", ids=[203], mode="wires")
            p.locator('[data-left="layers"]').click()
            if hide:
                p.locator('[data-eye="@Wire"]').click()
            p.locator('#right-content .wire-link [data-select="591"]').click(button="right")
            self.menu("wire-only")
            self.wire()

        isolate(hide=True)
        p.locator('[data-tool="hand"]').click()
        self.assertIn("@Wire", self.state()["layers"]["hidden"])
        self.assertFalse(self.state()["selected"])
        isolate()
        lock = p.locator('[data-lock="@Item"]')
        lock.click()
        p.keyboard.press("Escape")
        self.assertFalse(self.state()["selected"])
        self.board.focus()
        p.keyboard.press("ArrowRight")
        lock.click()
        isolate()
        p.locator('[data-action="clean"]').click()
        self.assertNotIn("analysis", self.state())
        self.assertFalse(p.locator("#right-content .trace-panel").count())
        self.assertEqual(self.state()["revision"], revision)

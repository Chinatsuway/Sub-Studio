import unittest

from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class ArrangeCanvasTests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    wait_state = editor.EditorTests.wait_state
    inspect = editor.EditorTests.inspect
    add_entities = editor.EditorTests.add_entities
    add_wired_devices = editor.EditorTests.add_wired_devices
    edit = editor.EditorTests.edit
    screen = editor.EditorTests.screen

    def setUp(self):
        editor.EditorTests.setUp(self)
        self.call("new", name="排列与镜像", kind="Player", discard=True)

    def window(self):
        return editor.EditorTests.window(self, "?agent=1")

    def row(self):
        _, *ids = self.add_entities(
            dict(op="add", kind="Hull", rect=[-380, 240, 760, 480]),
            *(
                dict(op="add", identifier="junctionbox", x=x, y=y)
                for x, y in [(-270, 100), (-174, 60), (-90, 120)]
            ),
        )
        self.call("focus", ids=ids, mode="design", rect=[-420, 250, 840, 520])
        self.page.evaluate("SubStudio.ready()")
        return ids

    def positions(self, ids):
        return [self.inspect(i)["rect"] for i in ids]

    def preview(self):
        p = self.page
        p.locator("#mirror-preview [data-apply-mirror]:enabled").wait_for()
        p.evaluate("SubStudio.ready()")

    def test_preview_and_wire_inspection_do_not_edit_the_selection(self):
        p = self.page
        a, b, wire = self.add_entities(
            {"op": "add", "identifier": "memorycomponent", "x": -64, "y": 32, "as": "a"},
            {"op": "add", "identifier": "notcomponent", "x": -190, "y": 90, "as": "b"},
            {"op": "connect", "from": ["a", "signal_out"], "to": ["b", "signal_in"]},
        )
        ids = [a, b]
        self.call("focus", ids=ids, mode="design", rect=[-420, 250, 840, 520])
        initial = self.call("scene")

        def verify(panel):
            self.board.focus()
            for key in (
                "ArrowRight",
                "Shift+ArrowDown",
                "Control+x",
                "Control+v",
                "Control+d",
                "Control+z",
                "Control+Shift+z",
                "Control+y",
                "Delete",
                "Backspace",
            ):
                p.keyboard.press(key)
            self.assertFalse(p.locator("dialog[open]").count())
            self.assertTrue(panel.is_visible())
            self.assertEqual(self.call("scene")["entities"], initial["entities"])
            self.assertEqual(self.state()["revision"], initial["revision"])
            p.keyboard.press("Escape")
            self.assertFalse(panel.is_visible())

        p.locator("[data-mirror]").click()
        self.preview()
        self.board.focus()
        with p.expect_response(
            lambda r: r.request.method == "POST" and r.request.post_data_json["action"] == "copy"
        ):
            p.keyboard.press("Control+c")
        verify(p.locator("#mirror-preview"))
        p.locator('[data-action="arrange-circuit"]').click()
        panel = p.locator("#layout-panel.circuit-tool")
        panel.locator(".layout-result:not([aria-busy]) [data-total=move]").wait_for()
        verify(panel)
        self.call("focus", ids=[wire], mode="wires")
        p.locator('#right-content [data-action="wire-only"]').click()
        p.locator("#analysis-bar").wait_for()
        verify(p.locator("#analysis-bar"))

    def test_reference_distribution_and_fixed_spacing(self):
        ids = self.row()
        p = self.page
        options = p.locator("#arrange-options:popover-open")
        trigger = p.locator("[data-arrange-settings]")
        trigger.click()
        options.locator("[name=reference]").select_option("last")
        p.keyboard.press("Escape")
        self.assertFalse(options.count())
        with self.edit():
            p.locator("[data-action=align-top]").click()
        self.assertEqual([r[1] for r in self.positions(ids)], [120, 120, 120])
        with self.edit():
            p.locator("[data-action=align-dx]").click()
        self.assertEqual([r[0] for r in self.positions(ids)], [-270, -180, -90])
        trigger.click()
        fixed = options.locator("[name=fixed]")
        fixed.check()
        options.locator("[name=spacing]").fill("24")
        p.keyboard.press("Escape")
        with self.edit():
            p.locator("[data-action=align-dx]").click()
        a, b, c = self.positions(ids)
        self.assertEqual([b[0] - a[0] - a[2], c[0] - b[0] - b[2]], [24, 24])
        trigger.click()
        self.assertEqual(options.locator("[name=reference]").input_value(), "last")
        options.locator("[name=basis]").select_option("centers")
        options.locator("[name=spacing]").fill("120")
        trigger.click()
        self.assertFalse(options.count())
        with self.edit():
            p.locator("[data-action=align-dx]").click()
        self.assertEqual([r[0] for r in self.positions(ids)], [-270, -150, -30])
        p.reload(wait_until="domcontentloaded")
        self.wait_for_workspace(p)
        self.call("focus", ids=ids, mode="design")
        trigger.click()
        self.assertEqual(options.locator("[name=spacing]").input_value(), "120")
        self.assertEqual(options.locator("[name=basis]").input_value(), "centers")
        options.locator("[data-restore]").click()
        self.assertFalse(fixed.is_checked())
        self.assertTrue(options.locator("[name=spacing]").is_disabled())

    def test_group_and_single_centering(self):
        ids = self.row()
        p = self.page
        original = self.positions(ids)
        with self.edit():
            p.locator("[data-action=align-center]").click()
        after = self.positions(ids)
        self.assertEqual(len({(b[0] - a[0], b[1] - a[1]) for a, b in zip(original, after)}), 1)
        self.assertLessEqual(abs(min(r[0] for r in after) + max(r[0] + r[2] for r in after)), 1)
        self.assertLessEqual(abs(max(r[1] for r in after) + min(r[1] - r[3] for r in after)), 1)
        self.call("undo")
        self.assertEqual(self.positions(ids), original)
        self.call("focus", ids=[ids[0]], mode="design")
        p.locator("[data-arrange-settings]").click()
        p.locator("#arrange-options [name=centerAxis]").select_option("x")
        p.keyboard.press("Escape")
        with self.edit():
            p.locator("[data-action=align-center]").click()
        rect = self.inspect(ids[0])["rect"]
        self.assertLessEqual(abs(rect[0] + rect[2] / 2), 0.5)
        self.assertEqual(rect[1], original[0][1])

    def test_pick_axis_preview_cancel_and_undo(self):
        p = self.page
        ids = self.row()
        before = self.call("scene")
        panel = p.locator("#mirror-preview")
        p.locator("[data-mirror]").click()
        self.preview()
        self.assertEqual(self.state()["revision"], before["revision"])
        panel.locator("[data-axis=y]").click()
        panel.locator("[data-pick-axis]").click()
        p.mouse.move(*self.screen([50, -70]))
        p.mouse.click(*self.screen([50, -70]))
        self.preview()
        self.assertAlmostEqual(float(panel.locator("input").input_value()), -70, delta=1)
        p.mouse.click(*self.screen([60, -120]), button="right")
        self.assertFalse(panel.count())
        self.assertEqual(self.call("scene")["entities"], before["entities"])
        p.locator("[data-mirror]").click()
        self.preview()
        field = panel.locator("input")
        field.fill("-30.1")
        self.assertTrue(panel.locator("[data-apply-mirror]").is_disabled())
        field.fill("-30.5")
        self.preview()
        p.keyboard.press("Escape")
        self.assertFalse(panel.count())
        self.assertEqual(self.state()["revision"], before["revision"])
        p.locator("[data-mirror]").click()
        panel.locator("[data-axis=x]").click()
        field.fill("10.5")
        self.preview()
        original = self.positions(ids)
        with self.edit():
            panel.locator("[data-apply-mirror]").click()
        self.assertFalse(panel.count())
        copies = self.state()["selected"]
        self.assertEqual(len(copies), len(ids))
        self.assertEqual(self.positions(copies), [[21 - x - w, y, w, h] for x, y, w, h in original])
        self.assertEqual(self.positions(ids), original)
        with self.edit():
            p.keyboard.press("Control+z")
        self.assertEqual(self.call("scene")["entities"], before["entities"])

    def test_mirrored_wiring_and_locked_dependent(self):
        p = self.page
        a, b, wire = self.add_wired_devices()
        self.call("focus", ids=[a, b], mode="wires", rect=[-300, 1250, 600, 500])
        original = self.inspect(wire)
        p.locator('[data-left="layers"]').click()
        lock = p.locator('[data-lock="@Wire"]')
        lock.click()
        stamp = self.state()["revision"]
        p.locator("[data-mirror]").click()
        panel = p.locator("#mirror-preview")
        panel.locator(".mirror-status.danger").wait_for()
        self.assertTrue(panel.locator("[data-apply-mirror]").is_disabled())
        self.assertEqual(self.state()["revision"], stamp)
        panel.locator("[data-cancel-mirror]").click()
        lock.click()
        p.locator("[data-mirror]").click()
        panel.locator("input").fill("25")
        self.preview()
        with self.edit():
            panel.locator("[data-apply-mirror]").click()
        ids = self.state()["selected"]
        self.assertEqual(len(ids), 2)
        replacement = self.inspect(ids[0])["pins"][0]["wires"]
        self.assertEqual(len(replacement), 1)
        self.assertNotEqual(replacement[0], wire)
        copy = self.inspect(replacement[0])
        self.assertEqual({p["id"] for p in copy["endpoints"]}, set(ids))
        self.assertEqual(copy["nodes"], [[50 - x, y] for x, y in original["nodes"]])
        self.assertEqual(self.inspect(wire)["nodes"], original["nodes"])

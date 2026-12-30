import unittest

from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class InstrumentTests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    add_entities = editor.EditorTests.add_entities
    inspect = editor.EditorTests.inspect
    edit = editor.EditorTests.edit
    wait_state = editor.EditorTests.wait_state

    def window(self):
        return editor.EditorTests.window(self, "?agent=1")

    def use(self, *ids, mode="design"):
        self.call("focus", ids=list(ids), mode=mode)
        self.page.mouse.move(4, 4)
        self.board.focus()
        self.page.keyboard.press("e")
        self.panel = self.page.locator("#device")
        self.panel.wait_for()
        for item_id in ids:
            self.unit(item_id).wait_for()

    def unit(self, item_id):
        return self.panel.locator(f'[data-device-id="{item_id}"]')

    def test_inventory_rows_and_slot_icons(self):
        mods = self.call("mods")
        if mods["enabled"]:
            self.call("apply_mods", enabled=[], token=mods["token"], writeGame=False)
            self.addCleanup(
                self.call, "apply_mods", enabled=mods["enabled"], token=mods["token"], writeGame=False
            )
        keys = ("mediumsteelcabinet", "coilgunammoshelf", "divingsuitlocker2", "suppliescabinet")
        cabinet, ammo, locker, supplies = self.add_entities(
            *(dict(op="add", identifier=key, x=i * 190, y=1100) for i, key in enumerate(keys))
        )

        def rows(item):
            return (
                self.unit(item)
                .locator(".slot")
                .evaluate_all("""slots => {
                const rows = new Map()
                for (const slot of slots) {
                    const {x, y, width} = slot.getBoundingClientRect()
                    if (!rows.has(y)) rows.set(y, [])
                    rows.get(y).push(x + width / 2)
                }
                return [...rows.values()]
            }""")
            )

        def guide_slots(item):
            icons = self.unit(item).locator(".slot-guide")
            return icons.evaluate_all("""async icons => {
                await Promise.all(icons.map(icon => icon.decode()))
                return icons.map(icon => +icon.closest('.slot').dataset.slot)
            }""")

        self.use(cabinet, ammo)
        layout = rows(cabinet)
        self.assertEqual(list(map(len, layout)), [5, 5, 5, 5, 3])
        self.assertAlmostEqual(layout[0][2], layout[-1][1], delta=1)
        self.assertEqual(guide_slots(cabinet), [20, 21, 22])
        self.assertEqual(list(map(len, rows(ammo))), [1, 1, 1])
        self.unit(cabinet).locator("[data-slot-size]").click()
        self.assertEqual(list(map(len, rows(cabinet))), [5, 5, 5, 5, 3])
        self.use(locker, supplies)
        self.assertEqual(guide_slots(locker), [0])
        self.assertEqual(list(map(len, rows(supplies))), [3, 3])

    def test_split_stack_between_same_numbered_slots(self):
        first, second = self.add_entities(
            *[dict(op="add", identifier="mediumwindowedsteelcabinet", x=x, y=1100) for x in (-300, -110)]
        )
        self.add_entities(dict(op="stock", identifier="steel", container=first, index=0, slot=1, count=3))
        self.use(first, second)
        left, right = self.unit(first), self.unit(second)
        right.locator("[data-slot-size]").click()
        with self.edit():
            left.locator('.slot[data-slot="1"]').first.drag_to(right.locator('.slot[data-slot="1"]').first)
            self.page.locator("#stock-count").fill("2")
            self.page.locator("#confirm").click()
        self.assertEqual(len(self.inspect(first)["containers"][0]["slots"][1]), 1)
        self.assertEqual(len(self.inspect(second)["containers"][0]["slots"][1]), 2)
        self.assertEqual(left.locator(".compact-slots").count(), 0)
        self.assertEqual(right.locator(".compact-slots").count(), 1)
        right.locator("[data-unpair]").click()
        self.assertEqual(left.locator(".compact-slots").count(), 0)
        self.use(first, second)
        with self.edit():
            right.locator('.slot[data-slot="1"]').first.click(button="right")
            self.page.locator("[data-menu=take-one]").click()
        self.assertEqual(len(self.inspect(second)["containers"][0]["slots"][1]), 1)

    def test_wire_across_two_devices(self):
        j, pump = self.add_entities(
            dict(op="add", identifier="junctionbox", x=80, y=1100),
            dict(op="add", identifier="pump", x=270, y=1100),
        )
        self.use(j, pump, mode="wires")
        left, right = self.unit(j), self.unit(pump)
        with self.edit():
            left.locator("[data-pin=power]").click()
            right.locator("[data-pin=power_in]").click()
        self.assertEqual(len(self.inspect(j)["pins"][0]["wires"]), 1)
        with self.edit():
            right.locator(".cable-peer").click(button="right")
            self.page.locator("[data-menu=delete-wire]").click()
        self.assertFalse(self.inspect(j)["pins"][0]["wires"])
        with self.edit():
            right.locator("[data-pin=power_in] i").drag_to(left.locator("[data-pin=power] i"))
        self.assertEqual(len(self.inspect(j)["pins"][0]["wires"]), 1)
        right.locator("[data-device=control]").click()
        self.assertTrue(left.locator(".jack-board").is_visible())

    def test_drag_connected_plug_and_click_for_another_wire(self):
        a, b = self.add_entities(*(dict(op="add", identifier="junctionbox", x=x, y=1100) for x in (80, 270)))
        self.use(a, b, mode="wires")

        def plug(item, n):
            return self.unit(item).locator(f'[data-pin="signal_{n}"] i')

        def wires(n):
            return next(p["wires"] for p in self.inspect(a)["pins"] if p["name"] == f"signal_{n}")

        plug(a, 0).hover()
        self.page.mouse.down()
        plug(b, 0).hover()
        self.assertTrue(self.page.locator("#hint").is_visible())
        self.page.keyboard.press("Escape")
        self.page.mouse.up()
        self.assertTrue(self.panel.is_visible())
        self.assertFalse(self.page.locator("#hint").is_visible())
        self.assertEqual(wires(0), [])
        with self.edit():
            plug(a, 0).drag_to(plug(b, 0))
        (first,) = wires(0)
        with self.edit():
            plug(a, 0).drag_to(plug(a, 1))
        self.assertEqual(wires(0), [])
        self.assertEqual(wires(1), [first])
        with self.edit():
            plug(a, 1).click()
            plug(b, 1).click()
        self.assertEqual(len(wires(1)), 2)
        line = self.unit(a).locator(f'.cable-span[data-wire="{first}"]')
        line.hover()
        self.assertEqual(self.unit(a).locator(".cable-peer.lit").get_attribute("data-wire"), str(first))
        with self.edit():
            line.drag_to(plug(a, 2))
        self.assertNotIn(first, wires(1))
        self.assertEqual(wires(2), [first])

    def test_drag_from_full_socket(self):
        (other,) = self.add_entities(dict(op="add", identifier="junctionbox", x=270, y=1100))
        self.page.close()
        self.context = self.browser.new_context(
            viewport={"width": 1440, "height": 900}, device_scale_factor=1.5
        )
        self.addCleanup(self.context.close)
        self.page = self.window()
        self.board = self.page.locator("#board")
        self.use(240, other, mode="wires")
        for item in (240, other):
            panel = self.unit(item)
            self.assertTrue(
                panel.locator(".jack-art").evaluate(
                    "c => c.clientWidth === c.parentElement.clientWidth && c.clientHeight === c.parentElement.clientHeight"
                )
            )
        full = self.unit(240).locator("[data-pin=power]")
        self.assertTrue(full.is_disabled())
        full.locator("i").hover()
        selected = int(self.unit(240).locator(".cable-peer.lit").get_attribute("data-wire"))
        with self.edit():
            full.locator("i").drag_to(self.unit(other).locator("[data-pin=power] i"))
        self.assertEqual(self.inspect(other)["pins"][0]["wires"], [selected])
        self.assertEqual(len(self.inspect(240)["pins"][0]["wires"]), 4)

    def test_edit_pump_and_restore(self):
        self.use(273)
        slider = self.unit(273).locator('[data-control="set_speed"]')
        lamp = self.unit(273).locator('[data-lamp="supply"]')
        self.assertTrue(lamp.evaluate("e => e.classList.contains('flicker')"))
        with self.edit():
            self.unit(273).locator('[data-control="set_active"]').click()
        self.assertTrue(slider.is_disabled())
        self.assertFalse(lamp.evaluate("e => e.classList.contains('lit')"))
        self.call("undo")
        self.assertTrue(slider.is_enabled())
        with self.edit():
            slider.press("Home")
        pump = next(c for c in self.inspect(273)["components"] if c["name"] == "Pump")
        self.assertEqual(float(pump["attrs"]["FlowPercentage"]), -100)
        self.call("undo")
        self.assertFalse(self.state()["dirty"])

    def test_slider_keeps_keyboard_focus_and_refreshes_after_hidden_undo(self):
        self.use(152, 273)
        pump = self.unit(273)
        slider = pump.locator('[data-control="set_speed"]')
        original = slider.input_value()
        with self.edit():
            slider.press("Home")
        with self.edit():
            self.page.keyboard.press("ArrowRight")
        self.assertEqual(slider.input_value(), "-90")
        self.assertEqual(pump.locator('[data-read="flow"]').inner_text(), "-90")
        with self.edit():
            self.page.keyboard.press("Control+z")
        self.assertEqual(slider.input_value(), "-100")
        self.board.focus()
        self.page.keyboard.press("p")
        self.assertFalse(self.panel.is_visible())
        self.call("undo")
        self.page.keyboard.press("p")
        self.assertEqual(slider.input_value(), original)
        self.assertEqual(pump.locator('[data-read="flow"]').inner_text(), original)
        self.assertFalse(self.state()["dirty"])

    def test_mark_and_restore_single_check(self):
        p = self.page
        self.add_entities(
            dict(op="add", kind="Hull", rect=[-160, 1120, 320, 144]),
            dict(op="add", kind="Hull", rect=[-45, 1100, 220, 160]),
        )
        tab = p.locator("[data-right=checks]")
        tab.click()
        checks = p.locator("#right-content")
        row = checks.locator("[data-check]").filter(has_text="重叠").last
        text = row.inner_text()
        initial = self.call("diagnose")["issues"]
        row.click(button="right")
        with self.edit():
            p.locator('[data-menu="mark-unimportant"]').click()
        count = len(initial) - 1
        self.assertEqual(tab.locator("small").all_inner_texts(), [str(count)] if count else [])
        checks.locator('details[data-findings="unimportant"] > summary').click()
        marked = checks.locator("[data-unimportant]").filter(has_text=text)
        marked.click(button="right")
        with self.edit():
            p.locator('[data-menu="restore-issue"]').click()
        self.assertEqual(self.call("diagnose")["issues"], initial)
        self.assertEqual(checks.locator("[data-unimportant]").count(), 0)

    def test_hover_check_highlights_without_selecting(self):
        p = self.page
        self.add_entities(
            dict(op="add", kind="Hull", rect=[-160, 1120, 320, 144]),
            dict(op="add", kind="Hull", rect=[-45, 1100, 220, 160]),
        )
        p.locator("[data-right=checks]").click()
        issue = p.locator("[data-check]").filter(has_text="重叠").last
        self.call("focus", ids=[], rect=[-245, 1220, 490, 400], mode="design")
        p.locator("[data-right=checks]").click()
        p.mouse.move(5, 5)
        p.wait_for_timeout(120)
        start = self.state()

        def pixels():
            return self.board.evaluate("e=>e.toDataURL()")

        before = pixels()
        issue.hover()
        p.wait_for_timeout(100)
        marked = pixels()
        self.assertNotEqual(marked, before)
        p.wait_for_timeout(290)
        self.assertNotEqual(marked, pixels())
        p.mouse.move(5, 5)
        p.wait_for_timeout(140)
        self.assertEqual(pixels(), before)
        self.assertEqual(self.state()["revision"], start["revision"])
        self.assertEqual(self.state()["selected"], start["selected"])

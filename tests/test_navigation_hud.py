import unittest

from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class NavigationHudTests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    call = editor.EditorTests.call
    state = editor.EditorTests.state

    def window(self):
        return editor.EditorTests.window(self, "?agent=1")

    def test_navigation_and_monitor_are_local_to_the_editor(self):
        self.call("focus", ids=[154, 155], openDevices=True)
        root = self.page.locator("#device")
        helm = root.locator(".navigation-hud")
        helm.wait_for()
        revision = self.state()["revision"]
        self.assertTrue(
            helm.locator(".sonar-layer").first.evaluate("async n=>{await n.decode();return n.naturalWidth>0}")
        )
        self.assertEqual(helm.locator("input[type=range]").count(), 1)
        helm.locator("[data-nav-switch=direction]").click()
        self.assertEqual(helm.locator("[data-nav-switch=ping]").get_attribute("aria-pressed"), "false")
        helm.locator("[data-nav-switch=ping]").click()
        self.assertEqual(helm.locator("[data-nav-switch=ping]").get_attribute("aria-pressed"), "true")
        self.assertEqual(helm.locator("[data-nav-switch=direction]").get_attribute("aria-pressed"), "true")
        helm.locator("[data-nav-zoom]").press("End")
        self.assertEqual(helm.locator("[data-nav-zoom]").input_value(), "4")
        helm.locator("[data-nav-switch=pilot]").click()
        self.assertTrue(helm.locator("[data-hold]").is_enabled())
        helm.locator("[data-nav-switch=pilot]").click()
        area = helm.locator("[data-steer]").bounding_box()
        self.page.mouse.click(area["x"] + area["width"] * 0.72, area["y"] + area["height"] * 0.47)
        self.assertGreater(helm.locator(".helm-request").bounding_box()["width"], 10)
        root.locator('[data-room="211"]').click()
        self.assertTrue(root.locator('[data-room="211"].room-current').is_visible())
        root.locator("[data-monitor=ItemFinder]").click()
        root.locator("[data-monitor-search]").fill("#23")
        self.assertTrue(root.locator('[data-found="23"]').is_visible())
        root.locator("[data-monitor=ElectricalView]").click()
        self.assertTrue(root.locator('[data-grid-device="240"]').is_visible())
        root.locator("[data-grid-device]").last.click()
        root.wait_for(state="hidden")
        self.assertEqual(self.state()["revision"], revision)

    def test_orca_monitor(self):
        ships = self.call("library", source="vanilla", kind="Player", q="Orca2")["items"]
        key = next(s["key"] for s in ships if s["file"] == "Orca2.sub")
        self.call("open", key=key, discard=True)
        self.page.evaluate("SubStudio.ready()")
        self.call("focus", ids=[450], openDevices=True)
        root = self.page.locator('[data-device-id="450"]')
        root.locator("[data-door]").first.wait_for()
        self.assertTrue(root.locator(".monitor-weapon").first.is_visible())
        root.locator('[data-room="868"]').click()
        self.assertTrue(root.locator('[data-room="869"].room-current').is_visible())
        self.assertEqual(root.locator(".ship-room.room-current").count(), 2)
        root.locator("[data-monitor=ItemFinder]").click()
        search = root.locator("[data-monitor-search]")
        search.fill("fuelrod")
        root.locator("[data-match]").first.wait_for()
        search.press("Enter")
        self.assertTrue(root.locator('[data-found="579"]').is_visible())
        root.locator("[data-monitor=ElectricalView]").click()
        self.assertFalse(root.locator(".ship-room").first.is_visible())
        self.assertFalse(root.locator(".monitor-search").is_visible())
        self.assertTrue(root.locator(".monitor-blueprint").is_visible())
        self.assertFalse(root.locator('[data-grid-device="993"]').count())
        rack = [root.locator(f'[data-grid-device="{i}"]') for i in range(590, 584, -1)]
        boxes = [node.bounding_box() for node in rack]
        for a, b in zip(boxes, boxes[1:]):
            self.assertLessEqual(a["x"] + a["width"], b["x"])
            self.assertAlmostEqual(a["y"], b["y"], delta=0.5)
        target = rack[2]
        self.assertIn("/hud/", target.evaluate("e => getComputedStyle(e).backgroundImage"))
        target.hover()
        self.assertIn("耐久", root.locator(".monitor-info").inner_text())
        self.page.mouse.wheel(0, -400)
        self.page.wait_for_function(
            """w => document.querySelector('[data-grid-device="588"]').getBoundingClientRect().width > w""",
            arg=boxes[2]["width"] * 1.2,
        )
        target.click()
        self.assertEqual(self.state()["selected"], [588])
        self.assertFalse(self.state()["dirty"])

    def test_helm_target_follows_zoom_and_resets_on_manual_control(self):
        self.call("focus", ids=[154, 155], openDevices=True)
        helm = self.page.locator('[data-device-id="154"]')
        pilot = helm.locator("[data-nav-switch=pilot]")
        pilot.click()
        screen = helm.locator("[data-steer]")
        area = screen.bounding_box()
        self.page.mouse.click(area["x"] + area["width"] * 0.56, area["y"] + area["height"] / 2)

        def target_x():
            return helm.locator(".helm-point").evaluate("n => parseFloat(n.style.left)")

        self.assertAlmostEqual(target_x(), 56, delta=0.5)
        zoom = helm.locator("[data-nav-zoom]")
        zoom.press("End")
        self.assertAlmostEqual(target_x(), 74, delta=1)
        helm.locator("[data-device=pins]").click()
        helm.locator("[data-device=control]").click()
        self.assertEqual(zoom.input_value(), "4")
        self.assertAlmostEqual(target_x(), 74, delta=1)
        helm.locator("[data-hold]").click()
        self.assertEqual(pilot.get_attribute("aria-pressed"), "false")
        pilot.click()
        self.assertAlmostEqual(target_x(), 50)
        self.assertFalse(self.state()["dirty"])

    def test_release_outside_the_helm_keeps_the_last_valid_input(self):
        self.call("focus", ids=[154, 155], openDevices=True)
        helm = self.page.locator('[data-device-id="154"]')
        helm.locator("[data-nav-switch=direction]").click()
        screen = helm.locator("[data-steer]")
        area = screen.bounding_box()
        mouse = self.page.mouse

        def move(x, y):
            mouse.move(area["x"] + area["width"] * x, area["y"] + area["height"] * y)

        move(0.95, 0.5)
        mouse.down()
        move(0.5, 0.95)
        mouse.up()
        angle = helm.locator(".navigation-hud").evaluate(
            "n => parseFloat(n.style.getPropertyValue('--sonar-angle'))"
        )
        self.assertAlmostEqual(angle, 1.57, delta=0.02)
        self.assertFalse(helm.locator(".aiming, .adjusting").count())
        move(0.5, 0.5)
        mouse.down()
        move(0.58, 0.5)
        pointer = helm.locator(".helm-request")
        before = pointer.get_attribute("style")
        move(1.2, 0.2)
        mouse.up()
        self.assertEqual(pointer.get_attribute("style"), before)
        self.assertFalse(helm.locator(".adjusting").count())
        self.assertFalse(self.state()["dirty"])

    def test_navigation_signal_opens_its_port_and_respects_disabled_interface(self):
        self.call("focus", ids=[155, 154], openDevices=True)
        helm = self.page.locator('[data-device-id="154"]')
        signal = helm.locator("[data-signal-port=signal_out2]")
        self.assertEqual(signal.inner_text(), "放电线圈")
        signal.click()
        self.assertTrue(helm.locator("[data-pin=signal_out2]:focus").is_visible())
        self.assertTrue(self.page.locator('[data-device-id="155"] .game-monitor').is_visible())
        self.assertFalse(self.state()["dirty"])
        helm.locator("[data-device=control]").click()
        self.call(
            "edit",
            dryRun=False,
            operations=[dict(op="set", id=154, component="CustomInterface", attrs={"IsEnabled": False})],
        )
        self.assertTrue(signal.is_disabled())
        self.call("undo")
        self.assertTrue(signal.is_enabled())

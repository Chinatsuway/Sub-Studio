import base64
import unittest
from xml.etree import ElementTree as ET

from blueprint import encode, new_design
from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class AutoLayoutTests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    setUp = editor.EditorTests.setUp
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    window = editor.EditorTests.window
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    wait_state = editor.EditorTests.wait_state
    edit = editor.EditorTests.edit
    drag = editor.EditorTests.drag
    screen = editor.EditorTests.screen

    def preview(self):
        self.page.locator("#layout-panel .layout-result:not([aria-busy])").wait_for()
        self.page.evaluate("SubStudio.ready()")

    def open(self):
        self.page.locator("[data-action=generate]").click()
        self.preview()

    def count(self, key):
        return int(self.page.locator(f'[data-total="{key}"] strong').text_content().replace("−", "-"))

    def colors(self):
        return self.board.evaluate("""canvas => {
            const pixels = new Uint32Array(canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.buffer)
            const rgb = new Set(pixels)
            return [0xfffff165, 0xff6af9bc, 0xff6765ff].map(c => rgb.has(c))
        }""")

    def test_generation_hints_cover_the_whole_control(self):
        p = self.page
        self.assertEqual(p.locator("[data-action=generate]").inner_text(), "生成")
        self.board.click(button="right", position={"x": 65, "y": 65})
        menu = p.locator("[data-menu=generate]")
        self.assertEqual(menu.inner_text().strip(), "生成")
        menu.click()
        self.preview()
        self.assertEqual(p.locator("#layout-panel h2").inner_text(), "生成")
        tip = p.locator("#property-help:popover-open")
        for selector, text in (
            ('[data-help-key="gaps"] span', "水和空气"),
            ("#path-spacing", "越密"),
            ("[name=exterior]", "艇外寻路"),
            ("[name=rebuildPaths]", "保留出生点"),
        ):
            field = p.locator("#layout-panel " + selector)
            field.hover()
            self.assertFalse(tip.count())
            tip.wait_for(timeout=2300)
            self.assertIn(text, tip.inner_text())
            self.assertLess(tip.bounding_box()["x"] + tip.bounding_box()["width"], field.bounding_box()["x"])
            p.mouse.move(100, 120)
            self.assertFalse(tip.count())
        p.locator(".layout-spacing input[type=range]").hover()
        tip.wait_for(timeout=2300)
        p.mouse.down()
        self.assertFalse(tip.count())
        p.mouse.up()
        p.keyboard.press("Escape")
        self.assertFalse(p.locator("#layout-panel").count())

    def test_rebuild_paths_preview_cancel_commit_and_undo(self):
        p = self.page
        initial = self.call("scene")
        paths = {e["id"]: e for e in initial["entities"] if e["kind"] == "WayPoint"}
        spawns = {n: e["rect"] for n, e in paths.items() if e["attrs"].get("spawn", "Path") != "Path"}
        self.assertTrue(spawns)
        p.keyboard.press("n")
        self.open()
        self.assertFalse(p.locator("[name=rebuildPaths]").is_checked())
        self.assertTrue(p.locator("[data-layout-apply]").is_disabled())
        p.locator("[name=rebuildPaths]").check()
        self.preview()
        self.assertGreater(self.count("waypoints"), 0)
        self.assertLess(self.count("removedPaths"), 0)
        self.assertEqual(self.colors(), [False, True, True])
        p.locator("#path-spacing").fill("201")
        self.assertTrue(p.locator("[data-layout-apply]").is_disabled())
        self.assertIn("60", p.locator(".layout-result").inner_text())
        p.keyboard.press("Escape")
        self.assertEqual(self.state()["revision"], initial["revision"])
        self.assertFalse(self.state()["dirty"])
        self.assertFalse(p.locator("#layout-panel").count())
        self.open()
        p.locator("[name=rebuildPaths]").check()
        p.locator("#path-spacing").fill("120")
        self.preview()
        added, removed = self.count("waypoints"), self.count("removedPaths")
        with self.edit():
            p.locator("[data-layout-apply]").evaluate("button => { button.click(); button.click() }")
        after = self.call("scene")
        self.assertEqual(after["revision"], initial["revision"] + 1)
        self.assertEqual(after["counts"]["WayPoint"], len(paths) + added + removed)
        by_id = {e["id"]: e["rect"] for e in after["entities"]}
        self.assertEqual({n: by_id[n] for n in spawns}, spawns)
        self.assertEqual(self.state()["layers"]["mode"], "paths")
        with self.edit():
            p.keyboard.press("Control+z")
        self.assertEqual(self.call("scene")["entities"], initial["entities"])

    def test_local_coordinates_pan_zoom_and_agent_window(self):
        p = self.page
        p.keyboard.press("n")
        self.open()
        p.locator("[name=exterior]").check()
        p.locator("[data-area=rect]").click()
        self.assertTrue(p.locator("[data-layout-apply]").is_disabled())
        self.assertFalse(p.locator("[name=exterior]").is_visible())
        self.drag((450, -250), (-450, 330))
        self.preview()
        self.assertIn("900 × 580", p.locator(".layout-coords").inner_text())
        p.locator("[name=rebuildPaths]").check()
        self.preview()
        before = self.state()
        self.drag((120, 10), (440, -40), "Space")
        self.assertNotEqual(before["rect"], self.state()["rect"])
        p.locator("[data-action=in]").click()
        self.assertGreater(self.state()["zoom"], before["zoom"])
        p.locator("[data-area=all]").click()
        self.preview()
        self.assertFalse(p.locator("[name=rebuildPaths]").is_checked())
        self.assertEqual(before["revision"], self.state()["revision"])
        p.locator("[data-layout-cancel]").click()
        agent = self.window("?agent=1")
        self.assertEqual(agent.locator("[data-action=generate],#layout-panel").count(), 0)

    def test_agent_canvas_preview_and_commit_need_the_same_revision(self):
        self.call("edit", dryRun=False, operations=[dict(op="remove", ids=[207])])
        page = self.window("?agent=1")
        options = dict(target="hulls", rect=[-480, -212, 40, 80])
        draft = page.evaluate("options => SubStudio.generate(options)", options)
        self.assertTrue(base64.b64decode(draft["png"]).startswith(b"\x89PNG"))
        (room,) = draft["result"]["generation"]["rooms"]
        self.assertEqual(draft["labels"][0]["id"], room["id"])
        checks = draft["result"]["generation"]["checks"]
        self.assertIn("missing-hull", checks["before"])
        self.assertEqual(checks["after"], {})
        self.assertEqual(self.state(page)["revision"], draft["revision"])
        options.update(session=draft["session"], revision=draft["revision"], dryRun=False)
        saved = page.evaluate("options => SubStudio.generate(options)", options)
        self.assertTrue(saved["result"]["committed"])
        self.assertEqual(saved["result"]["generation"], draft["result"]["generation"])
        self.assertTrue(
            page.evaluate("opts => SubStudio.generate(opts).then(() => false, () => true)", options)
        )
        self.assertEqual(self.state(page)["revision"], draft["revision"] + 1)

    def test_late_preview_and_external_edits_do_not_change_the_document(self):
        p = self.page
        p.keyboard.press("n")
        self.open()
        held = []

        def intercept(route):
            data = route.request.post_data_json
            if data["action"] == "edit" or (
                data["action"] == "scene" and data.get("operations", [{}])[0].get("spacing") == 125
            ):
                held.append(route)
            else:
                route.continue_()

        p.route("**/api", intercept)
        step = p.locator("#path-spacing")
        p.locator("[name=rebuildPaths]").check()
        self.preview()
        with p.expect_request(lambda r: r.method == "POST" and '"spacing":125' in r.post_data):
            step.fill("125")
        step.fill("150")
        self.preview()
        expected = self.count("waypoints")
        self.assertEqual(len(held), 1)
        with p.expect_response(lambda r: r.request == held[0].request):
            held[0].continue_()
        p.evaluate("SubStudio.ready()")
        self.assertEqual(self.count("waypoints"), expected)
        original = self.call("scene")
        with p.expect_request(lambda r: r.method == "POST" and r.post_data_json["action"] == "edit"):
            p.locator("[data-layout-apply]").click()
        external = self.context.request.post(
            self.url + "api",
            data=dict(
                action="edit",
                session=original["session"],
                revision=original["revision"],
                dryRun=False,
                operations=[dict(op="meta", attrs={"description": "外部修改"})],
            ),
        )
        self.assertTrue(external.ok)
        self.assertEqual(len(held), 2)
        with p.expect_response(lambda r: r.request == held[1].request) as conflict:
            held[1].continue_()
        self.assertEqual(conflict.value.status, 409)
        self.wait_state(revision=original["revision"] + 1, tool="select")
        self.assertFalse(p.locator("#layout-panel").count())
        self.assertEqual(self.call("scene")["entities"], original["entities"])
        self.open()
        self.call("close", discard=True)
        self.assertFalse(p.locator("#layout-panel").count())
        self.assertFalse(self.state()["hasDocument"])

    def test_scope_switch_and_empty_layout(self):
        root = new_design("主艇", "Player", "1.0", "Vanilla")
        ET.SubElement(root, "LinkedSubmarine", name="附艇", dimensions="0,0")
        self.call("import", data=base64.b64encode(encode(root)).decode(), discard=True)
        self.page.keyboard.press("n")
        self.open()
        self.assertIn("舱室", self.page.locator(".layout-result").inner_text())
        self.assertTrue(self.page.locator("[data-layout-apply]").is_disabled())
        self.call("scope", scope=0)
        self.assertEqual(self.state()["scope"], 0)
        self.assertFalse(self.page.locator("#layout-panel").count())
        self.assertFalse(self.call("scene")["entities"])

    def test_hull_diagnosis_repair_and_undo(self):
        p = self.page
        self.call("edit", dryRun=False, operations=[dict(op="remove", ids=[207])])
        before = self.call("scene")
        missing = next(
            i
            for i, issue in enumerate(before["issues"])
            if issue["code"] == "missing-hull" and issue.get("rect")
        )
        p.locator("[data-right=checks]").click()
        p.locator(f'[data-layout-hull="{missing}"]').click()
        self.preview()
        self.assertTrue(p.locator("[data-area=rect].active").is_visible())
        self.assertTrue(p.locator("[data-target=hulls].active").is_visible())
        self.assertEqual(self.count("hulls"), 1)
        self.assertIn("反应堆", p.locator(".layout-room").inner_text())
        self.assertEqual(self.colors(), [True, False, False])
        with self.edit():
            p.locator("[data-layout-apply]").click()
        self.assertNotIn("missing-hull", {i["code"] for i in self.call("diagnose")["issues"]})
        self.assertEqual(self.state()["layers"]["mode"], "rooms")
        with self.edit():
            p.keyboard.press("Control+z")
        self.assertEqual(self.call("scene")["entities"], before["entities"])

    def test_restore_door_link_without_creating_another_gap(self):
        p = self.page
        self.call("edit", dryRun=False, operations=[{"op": "link", "from": 27, "to": 30, "remove": True}])
        before = self.call("scene")
        self.board.click(position={"x": 60, "y": 60}, button="right")
        p.locator("[data-menu=generate]").click()
        p.locator("[data-target=hulls]").click()
        p.locator("[data-area=rect]").click()
        self.drag([0, 155], [180, -140])
        self.preview()
        self.assertEqual(self.count("gaps"), 0)
        self.assertEqual(self.count("doorLinks"), 1)
        self.assertTrue(p.locator("[data-locate]").is_visible())
        p.locator("[name=gaps]").uncheck()
        self.preview()
        self.assertTrue(p.locator("[data-layout-apply]").is_disabled())
        p.locator("[name=gaps]").check()
        self.preview()
        with self.edit():
            p.locator("[data-layout-apply]").click()
        after = self.call("scene")
        self.assertEqual(after["counts"], before["counts"])
        self.assertEqual(next(e["gapId"] for e in after["entities"] if e["id"] == 27), 30)

    def test_local_binding_only_preserves_the_waypoint_and_shows_the_target(self):
        p = self.page
        labels = {"gap": "间隙", "ladders": "梯子"}
        for expected in ({"gap": "3"}, {"ladders": "6"}, {"gap": "3", "ladders": "6"}):
            with self.subTest(expected=expected):
                root = new_design("路径点关联", "Player", "1.0", "Vanilla")
                if len(expected) == 2:
                    ET.SubElement(root, "Hull", ID="1", rect="0,350,600,240")
                    ET.SubElement(root, "Hull", ID="2", rect="0,110,600,240")
                    ET.SubElement(root, "Gap", ID="3", rect="236,126,128,32", horizontal="false")
                elif "gap" in expected:
                    ET.SubElement(root, "Hull", ID="1", rect="0,240,300,240")
                    ET.SubElement(root, "Hull", ID="2", rect="300,240,300,240")
                    ET.SubElement(root, "Gap", ID="3", rect="284,208,32,208", horizontal="true")
                    door = ET.SubElement(
                        root, "Item", ID="4", identifier="doorwbuttons", rect="288,208,24,208", linked="3"
                    )
                    ET.SubElement(door, "Door")
                else:
                    ET.SubElement(root, "Hull", ID="1", rect="0,240,600,240")
                if "ladders" in expected:
                    ladder = ET.SubElement(root, "Item", ID="6", identifier="ladder", rect="295,240,11,240")
                    ET.SubElement(ladder, "Ladder")
                ET.SubElement(root, "WayPoint", ID="5", x="292", y="118", spawn="Path")
                self.call("import", data=base64.b64encode(encode(root)).decode(), discard=True)
                before = self.call("scene")
                p.keyboard.press("n")
                self.open()
                p.locator("[data-area=rect]").click()
                self.drag([290, 130], [310, 90])
                self.preview()
                self.assertEqual((self.count("waypoints"), self.count("links")), (0, 0))
                self.assertEqual(self.count("bindings"), len(expected))
                for field in expected:
                    self.assertIn(labels[field], p.locator("[data-total=bindings]").inner_text())
                self.assertTrue(self.colors()[1])
                previous = self.state()
                p.locator("[data-locate]").click()
                self.assertGreater(self.state()["zoom"], previous["zoom"])
                with self.edit():
                    p.locator("[data-layout-apply]").click()
                self.assertEqual(self.state()["layers"]["mode"], "paths")
                self.assertIn(f"{len(expected)} 处路径点关联", p.locator("#toast").inner_text())
                after = self.call("scene")
                self.assertEqual(before["counts"], after["counts"])
                point = next(e for e in after["entities"] if e["id"] == 5)
                self.assertEqual({field: point["attrs"][field] for field in expected}, expected)
                with self.edit():
                    p.keyboard.press("Control+z")
                self.assertEqual(before["entities"], self.call("scene")["entities"])

    def test_joint_generation_exclusions_locks_and_commit(self):
        p = self.page
        self.call("new", name="双舱", kind="Player", discard=True)
        walls = [dict(op="add", identifier="shella0deg", rect=[-48, y, 1376, 96]) for y in (368, 48)]
        walls += [dict(op="add", identifier="shella90deg", rect=[x, 368, 96, 416]) for x in (-48, 592, 1232)]
        self.call("edit", dryRun=False, operations=walls)
        before = self.call("scene")
        p.locator("[data-left=layers]").click()
        lock = p.locator('[data-lock="@Hull"]')
        lock.click()
        self.open()
        self.assertIn("已锁定", p.locator(".layout-result").inner_text())
        self.assertTrue(p.locator("[data-layout-apply]").is_disabled())
        p.keyboard.press("Escape")
        lock.click()
        self.open()
        self.assertEqual(self.count("hulls"), 2)
        self.assertEqual(self.colors(), [True, True, False])
        full = self.count("waypoints")
        self.assertGreater(full, 0)
        self.assertTrue(p.locator("[data-layout-issue]").count())
        initial_zoom = self.state()["zoom"]
        p.locator("[data-layout-issue]").first.click()
        self.assertGreater(self.state()["zoom"], initial_zoom)
        p.locator("#zoom [data-action=fit]").click()
        p.mouse.click(*self.screen([320, 160]))
        self.preview()
        self.assertEqual(self.count("hulls"), 1)
        self.assertLess(self.count("waypoints"), full)
        self.assertEqual(p.locator(".layout-room input:not(:checked)").count(), 1)
        p.locator(".layout-room input:not(:checked)").click()
        self.preview()
        self.assertEqual(self.count("hulls"), 2)
        self.assertEqual(self.count("waypoints"), full)
        p.locator("[data-area=rect]").click()
        self.drag([100, 275], [550, 50])
        self.preview()
        self.assertEqual(self.count("hulls"), 1)
        n = self.count("waypoints")
        self.assertGreater(n, 0)
        self.assertEqual(self.state()["revision"], before["revision"])
        with self.edit():
            p.locator("[data-layout-apply]").click()
        after = self.call("scene")
        self.assertEqual(after["counts"]["Hull"], 1)
        self.assertEqual(after["counts"]["WayPoint"], n)
        self.assertTrue(
            all(e["rect"][0] < 640 for e in after["entities"] if e["kind"] in ("Hull", "WayPoint"))
        )
        with self.edit():
            p.keyboard.press("Control+z")
        self.assertEqual(self.call("scene")["entities"], before["entities"])

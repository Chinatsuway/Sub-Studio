import base64
import unittest
from io import BytesIO
from pathlib import Path

from PIL import Image

from scene import center
from tests import test_editor as editor


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要本机游戏。")
class TransparentItemTests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    window = editor.EditorTests.window
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    call = editor.EditorTests.call
    edit = editor.EditorTests.edit
    wait_state = editor.EditorTests.wait_state
    screen = editor.EditorTests.screen
    inspect = editor.EditorTests.inspect
    add_entities = editor.EditorTests.add_entities
    drag = editor.EditorTests.drag

    def setUp(self):
        editor.EditorTests.setUp(self)
        self.call("new", kind="Player", name="透明设备", discard=True)

    def focus(self, mode="design"):
        self.call("focus", ids=[], mode=mode, rect=[-200, 160, 400, 320])
        self.page.evaluate("SubStudio.ready()")

    def hits(self, point):
        return self.page.evaluate("xy => SubStudio.pick(...xy).map(e => e.id)", self.screen(point))

    def test_alternate_colors_keep_alpha_in_picker_and_preview(self):
        (box,) = self.add_entities(dict(op="add", identifier="junctionbox", x=0, y=0))
        for tint in ("Transparent", "#0000", "{R:100 G:80 B:60 A:0}"):
            with self.subTest(tint=tint):
                self.add_entities(dict(op="set", id=box, attrs={"SpriteColor": tint}))
                self.focus()
                p = self.page
                point = center(self.inspect(box)["rect"])
                self.assertEqual(self.hits(point), [box])
                shot = p.evaluate("SubStudio.snapshot({mode:'clean', transparent:true, width:400, height:320})")
                with Image.open(BytesIO(base64.b64decode(shot["png"]))) as image:
                    self.assertIsNone(image.getchannel("A").getbbox())
                p.mouse.click(*self.screen(point))
                swatch = p.locator('input[data-tint]:has(+ input[data-field="SpriteColor"])')
                with self.edit():
                    swatch.evaluate("el=>{el.value='#6094ba';el.dispatchEvent(new Event('change',{bubbles:true}))}")
                self.assertEqual(self.inspect(box)["attrs"]["SpriteColor"], "96,148,186,0")

    def test_change_alpha_import_and_use(self):
        p = self.page
        (box,) = self.add_entities(dict(op="add", identifier="junctionbox", x=0, y=0))
        rect = self.inspect(box)["rect"]
        point = center(rect)
        self.focus()
        p.mouse.click(*self.screen(point))
        field = p.locator('input[data-field="SpriteColor"]')
        with self.edit():
            field.fill("255,128,0,0")
            field.press("Enter")
        self.focus()
        self.assertEqual(self.hits(point), [box])
        shot = p.evaluate("SubStudio.snapshot({mode:'clean', transparent:true, width:400, height:320})")
        with Image.open(BytesIO(base64.b64decode(shot["png"]))) as image:
            self.assertIsNone(image.getchannel("A").getbbox())
        path = Path(self.call("save", name="透明设备")["path"])
        self.call("close")
        p.locator("#input").set_input_files(path)
        self.wait_state(name="透明设备")
        self.focus("wires")
        self.assertEqual(self.inspect(box)["attrs"]["SpriteColor"], "255,128,0,0")
        self.board.focus()
        p.mouse.move(*self.screen(point))
        p.keyboard.press("e")
        p.locator(f'#device [data-device-id="{box}"]').wait_for()
        p.locator('[data-action="device-close"]').click()
        self.focus()
        p.mouse.click(*self.screen(point), button="right")
        p.locator('[data-menu="device-pins"]').wait_for()
        self.assertEqual(self.state()["selected"], [box])
        p.keyboard.press("Escape")
        with self.edit():
            self.drag(point, [point[0] - 64, point[1]])
        self.assertEqual(self.inspect(box)["rect"], [rect[0] - 64, *rect[1:]])
        self.assertEqual(self.hits(point), [])

    def test_overlapping_devices_respect_layers(self):
        p = self.page
        front, back = self.add_entities(
            dict(
                op="add", identifier="junctionbox", x=0, y=0,
                attrs={"SpriteColor": "0,0,0,0", "SpriteDepth": 0.1, "Layer": "透明"},
            ),
            dict(op="add", identifier="junctionbox", x=0, y=0, attrs={"SpriteDepth": 0.8}),
        )
        self.focus()
        point = center(self.inspect(front)["rect"])
        self.assertEqual(self.hits(point), [back, front])
        p.mouse.click(*self.screen(point), button="right")
        p.locator('[data-menu="select-under"]').click()
        self.wait_state(selected=[front])
        with self.edit():
            self.drag(point, [point[0] + 80, point[1]])
        self.assertEqual(self.inspect(front)["rect"][0], 80)
        self.assertEqual(self.inspect(back)["rect"][0], 0)
        self.call("undo")
        p.keyboard.down("Alt")
        for target in [back, front, back]:
            p.mouse.click(*self.screen(point))
            self.wait_state(selected=[target])
        p.keyboard.up("Alt")
        self.focus("clean")
        self.assertEqual(self.hits(point), [back])
        self.focus()
        p.locator('[data-left="layers"]').click()
        lock = p.locator('[data-lock="透明"]')
        lock.click()
        self.assertEqual(self.hits(point), [back])
        lock.click()
        p.locator('[data-eye="透明"]').click()
        self.assertEqual(self.hits(point), [back])

    def test_transparent_device_over_a_wall(self):
        p = self.page
        wall, box = self.add_entities(
            dict(op="add", kind="Structure", identifier="bwbc", rect=[-120, 90, 260, 210]),
            dict(op="add", identifier="junctionbox", x=0, y=0, attrs=dict(SpriteColor="0,0,0,0", SpriteDepth=0.1, Rotation=45)),
        )
        point = center(self.inspect(box)["rect"])
        self.focus()
        self.assertEqual(self.hits(point), [wall, box])
        p.keyboard.down("Alt")
        for target in (wall, box, wall):
            p.mouse.click(*self.screen(point))
            self.wait_state(selected=[target])
        p.keyboard.up("Alt")
        self.drag([-55, 50], [130, -128], "Control")
        self.wait_state(selected=[box])
        self.assertEqual(self.hits(point), [box, wall])
        self.focus("wires")
        self.drag([20, -35], [36, -51], "Control", "Alt")
        self.assertCountEqual(self.state()["selected"], [wall, box])
        self.focus("clean")
        self.drag([20, -35], [36, -51], "Control", "Alt")
        self.wait_state(selected=[wall])
        (other,) = self.add_entities(
            dict(op="add", identifier="junctionbox", x=0, y=0, attrs=dict(SpriteColor="0,0,0,0", SpriteDepth=0.4))
        )
        self.focus()
        for target in (box, other, wall):
            p.mouse.click(*self.screen(point), button="right")
            p.locator('[data-menu="select-under"]').click()
            self.wait_state(selected=[target])

    def test_scrolling_preserves_texture_hit_testing(self):
        p = self.page
        cabinet, display = self.add_entities(
            dict(op="add", identifier="mediumwindowedsteelcabinet", x=10, y=200, attrs=dict(Scale=1, flippedx=True)),
            {"op": "add", "identifier": "textdisplay", "x": -140, "y": 80, "as": "lcd"},
            dict(op="set", id="lcd", component="ItemLabel", attrs=dict(Text="0123456789" * 4, ScrollSpeed=80)),
        )
        self.call("focus", ids=[display], mode="design", rect=[-250, 260, 600, 520])
        p.evaluate("SubStudio.ready()")
        self.assertFalse(p.locator('.inspected [data-rotation], .inspected [data-field="Rotation"]:not([data-component])').count())
        x, y, w, h = self.inspect(cabinet)["rect"]
        point = [x + w / 2 - 73, y - h / 2 + 164.5]
        self.assertEqual(self.hits(point), [])
        p.evaluate("""async () => {
            const {View} = await import('./view.js')
            const draw = View.prototype.draw
            window.framesDrawn = 0
            View.prototype.draw = function(...args) {
              if (this.scrolling) window.framesDrawn++
              return draw.apply(this, args)
            }
        }""")
        p.wait_for_function("() => framesDrawn >= 20")
        self.assertEqual(self.hits(point), [])
        x, y = point
        self.drag([x - 2, y + 3], [x + 2, y - 4], "Control", "Alt")
        self.wait_state(selected=[])

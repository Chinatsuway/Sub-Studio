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

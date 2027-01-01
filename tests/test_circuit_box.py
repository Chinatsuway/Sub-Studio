import os
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from agent import schema
from blueprint import DEFAULT_GAME, decode, encode, new_design
from catalog import Catalog
from edits import apply, copy_selection
from scene import Scene
from studio import Studio

from tests import test_editor as editor

GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME))


def circuit(action, **args):
    return dict(op="circuit", id=1, action=action, **args)


def connect(a, b, wire="redwire"):
    return circuit("connect", wire=wire, **{"from": [a, "signal_out"], "to": [b, "signal_in"]})


@unittest.skipUnless((GAME / "Content/ContentPackages/Vanilla.xml").is_file(), "需要游戏内容包")
class CircuitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(GAME, regular_paths=[])

    def setUp(self):
        self.root = new_design("延迟器", "Player", "1.0", "Vanilla")
        self.ops = schema()["circuitBox"]["operations"]
        apply(self.root, self.catalog, self.ops)

    def scene(self):
        return Scene(decode(encode(self.root)), self.catalog)

    def test_slot_indices_survive_removal_reuse_and_paste(self):
        ops = [
            circuit("add", identifier="notcomponent", position=[i * 160, 160])
            for i in range(3)
        ]
        apply(self.root, self.catalog, [*ops, connect(2, 3), connect(3, 4), connect(4, 5)])
        original = self.scene()
        wires = original.circuit(1)["wires"]
        self.assertEqual([w["wire"] for w in wires], [None, None, 6, 7, 8])
        self.assertEqual(original.get(1)["containers"][1]["slots"][0], [6, 7, 8])
        apply(self.root, self.catalog, [circuit("disconnect", local=wires[3]["local"])])
        scene = self.scene()
        self.assertNotIn(7, scene.entities)
        self.assertEqual(scene.get(1)["containers"][1]["slots"][0], [6, 8])
        self.assertEqual(scene.circuit(1)["wires"][-1], wires[-1])
        self.assertEqual([e["id"] for e in scene.endpoints[8]], [4, 5])
        self.assertNotIn(7, scene.endpoints)

        apply(self.root, self.catalog, [circuit("remove", component=2), connect(3, 4)])
        scene = self.scene()
        self.assertEqual(set(scene.get(1)["contents"]), {3, 4, 5, 8, 9})
        self.assertEqual([w["wire"] for w in scene.circuit(1)["wires"]], [8, 9])
        clip = copy_selection(self.root, self.catalog, [1])
        target = new_design("副本", "Player", "1.0", "Vanilla")
        result = apply(target, self.catalog, [dict(op="add", kind="Hull"), dict(op="paste")], clipboard=clip)
        copy = Scene(decode(encode(target)), self.catalog)
        box = result["pasted"][0]
        for link in copy.circuit(box)["wires"]:
            self.assertEqual(copy.get(link["wire"])["parent"], box)
            self.assertCountEqual([e["id"] for e in copy.endpoints[link["wire"]]], [link["from"][0], link["to"][0]])

    def test_label_and_external_connections(self):
        apply(self.root, self.catalog, [
            circuit("label", position=[12, 144], header="泵房", body="开门", color="#ffab67"),
            circuit("move", component="input", position=[-600, 50]),
            circuit("move", component=2, position=[25.5, 37]),
            circuit("rename", pin="signal_out0", value=""),
            dict(op="add", identifier="button", **{"as": "button"}),
            {"op": "connect", "from": ["button", "signal_out"], "to": [1, "signal_in0"]},
        ])
        scene = self.scene()
        state = scene.circuit(1)
        self.assertEqual(state["labels"], {})
        self.assertEqual(state["notes"][0]["body"], "开门")
        self.assertEqual(state["input"], [-600, 50])
        self.assertEqual(state["components"][0]["position"], [25.5, 37])
        self.assertEqual(state["wires"][0]["from"], [1, "signal_in0"])
        self.assertEqual(scene.get(1)["contents"], [2])
        apply(self.root, self.catalog, [circuit("remove_label", local=0), circuit("remove", component=2)])
        updated = self.scene()
        self.assertFalse(updated.circuit(1)["wires"])
        self.assertFalse(updated.circuit(1)["notes"])
        self.assertEqual(updated.get(1)["pins"], scene.get(1)["pins"])
        self.assertEqual(updated.endpoints, scene.endpoints)

    def test_reject_bad_links_and_locked_edits(self):
        apply(self.root, self.catalog, [dict(op="add", identifier="notcomponent")])
        for op in (
            connect(2, 3), connect(2, 2),
            circuit("connect", **{"from": [1, "signal_in0"], "to": [2, "signal_in"]}),
            circuit("connect", **{"from": [1, "signal_in1"], "to": [2, "signal_out"]}),
            circuit("add", identifier="batterycell", position=[0, 0]),
            dict(op="set", id=2, component="DelayComponent", attrs={"Delay": 61}),
        ):
            with self.subTest(op=op), self.assertRaises(ValueError):
                apply(deepcopy(self.root), self.catalog, [op])
        apply(self.root, self.catalog, [dict(op="set", id=1, component="CircuitBox", attrs={"Locked": True})])
        for op in (circuit("remove", component=2), circuit("disconnect", local=0),
                   dict(op="set", id=2, component="DelayComponent", attrs={"Delay": 8})):
            with self.assertRaisesRegex(ValueError, "锁定"):
                apply(self.root, self.catalog, [op])
        self.assertTrue(self.scene().circuit(1)["locked"])

    def test_atomic_preview_and_restore(self):
        home = Path(self.enterContext(TemporaryDirectory()))
        studio = Studio(GAME, home / "editor/Projects", home / "Originals", workshop=home / "Workshop")
        self.addCleanup(studio.pool.shutdown)

        def call(action, **args):
            return studio.dispatch(dict(action=action, session=studio.session, revision=studio.revision, **args))

        call("new", name="测试", kind="Player")
        with self.assertRaises(ValueError):
            call("edit", operations=[*self.ops, connect(2, 2)], dryRun=False)
        self.assertFalse(studio.scene.entities)
        preview = call("edit", operations=self.ops, dryRun=True)
        self.assertFalse(preview["result"]["committed"])
        self.assertFalse(studio.scene.entities)
        call("edit", operations=self.ops, dryRun=False)
        original = studio.scene.circuit(1)
        call("edit", operations=[circuit("remove", component=2)], dryRun=False)
        self.assertEqual(studio.scene.get(1)["contents"], [])
        call("undo")
        self.assertEqual(original, studio.scene.circuit(1))
        saved = call("save")
        reopened = Scene(decode(Path(saved["path"]).read_bytes()), self.catalog)
        self.assertEqual(original, reopened.circuit(1))
        call("redo")
        self.assertFalse(studio.scene.circuit(1)["wires"])


@unittest.skipIf(getattr(editor.EditorTests, "__unittest_skip__", False), "需要游戏蓝图")
class CircuitUITests(unittest.TestCase):
    setUpClass = classmethod(editor.EditorTests.setUpClass.__func__)
    window = editor.EditorTests.window
    wait_for_workspace = editor.EditorTests.wait_for_workspace
    state = editor.EditorTests.state
    edit = editor.EditorTests.edit
    call = editor.EditorTests.call
    inspect = editor.EditorTests.inspect
    wait_state = editor.EditorTests.wait_state

    def setUp(self):
        editor.EditorTests.setUp(self)
        self.call("new", name="电路试验", kind="Player", discard=True)
        self.call("edit", operations=schema()["circuitBox"]["operations"], dryRun=False)
        self.call("focus", ids=[1], mode="design")
        self.board.focus()
        self.page.keyboard.press("e")
        self.canvas = self.page.locator(".box-viewport canvas")
        self.canvas.wait_for()

    def test_connect_inside_and_edit_delay(self):
        p = self.page
        p.locator('.box-editor [data-box-action="adding"]').click()
        size = self.canvas.bounding_box()
        with self.edit():
            p.locator('[data-part="notcomponent"]').drag_to(
                self.canvas, target_position={"x": size["width"] * .55, "y": size["height"] * .75}
            )
        shot = self.call("snapshot", mode="circuit", ids=[1], width=round(size["width"]), height=round(size["height"]))
        self.assertFalse(shot["failed"])
        nodes = {n["id"]: n for n in shot["labels"]}
        p.locator('.box-editor [data-spool="bluewire"]').click()
        with self.edit():
            for n, pin in [(2, "signal_out"), (3, "signal_in")]:
                x, y = nodes[n]["pins"][pin]
                self.canvas.click(position={"x": x, "y": y})
        circuit_state = self.inspect(1)["circuit"]
        self.assertEqual(circuit_state["wires"][-1]["prefab"], "bluewire")
        self.assertEqual(circuit_state["wires"][-1]["to"], [3, "signal_in"])
        x, y = nodes[2]["point"]
        self.canvas.click(position={"x": x, "y": y})
        delay = p.locator('.box-editor [data-field="Delay"]')
        with self.edit():
            delay.fill("2.5")
            delay.press("Enter")
        self.assertEqual(next(c for c in self.inspect(2)["components"] if c["name"] == "DelayComponent")["attrs"]["Delay"], "2.5")
        with self.edit():
            p.keyboard.press("Delete")
        self.assertEqual(self.inspect(1)["contents"], [3])
        with self.edit():
            p.keyboard.press("Control+z")
        self.assertEqual(self.inspect(1)["circuit"], circuit_state)
        p.locator('[data-device="pins"]').click()
        p.locator('.socket-target').first.wait_for()
        p.locator('[data-device="circuit"]').click()
        self.canvas.wait_for()

import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from blueprint import DEFAULT_GAME, decode, encode
from catalog import Catalog
from edits import _child, _get, _nodes, apply, effective_rect
from scene import Scene, center, rotated_bounds, union

GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME))


class ArrangementTests(unittest.TestCase):
    def setUp(self):
        definitions = ET.fromstring("""
            <Items>
              <Structure identifier="wall"/>
              <Item identifier="button"/>
              <Item identifier="fixed" canflipx="false"/>
              <Item identifier="door"><Door/></Item>
              <Item identifier="wire"><Wire/></Item>
            </Items>
        """)
        entries = {e.get("identifier"): e for e in definitions}
        self.catalog = SimpleNamespace(
            definitions=entries,
            key=lambda kind, key: key,
            prefabs={k: dict(scale=1, width=20, height=20, resizeX=True, resizeY=True) for k in entries},
        )

    def group(self, rows):
        return ET.fromstring(f'<Submarine type="Player">{rows}</Submarine>')

    def run_ops(self, root, *ops):
        result = apply(root, self.catalog, list(ops))
        saved = decode(encode(root))
        return result, {int(e.get("ID")): e for e in saved}

    def test_rotated_bounds_and_reference_order(self):
        root = self.group("""
            <Structure ID="1" identifier="wall" rect="0,140,24,60" Rotation="90" />
            <Structure ID="2" identifier="wall" rect="100,300,20,10" />
            <Structure ID="3" identifier="wall" rect="200,90,96,24" Rotation="31" />
        """)
        first = ET.tostring(root[0])
        result, group = self.run_ops(
            root,
            dict(op="arrange", ids=[1, 2, 3], mode="left", reference="first"),
            dict(op="arrange", ids=[3, 2, 1], mode="bottom", reference="last"),
        )
        self.assertEqual(ET.tostring(root[0]), first)
        self.assertNotIn(1, result["changed"])
        self.assertEqual(effective_rect(group[2], self.catalog), [-18, 108, 20, 10])
        for e in group.values():
            r = rotated_bounds(effective_rect(e, self.catalog), float(e.get("Rotation", 0)))
            self.assertAlmostEqual(r[0], -18, delta=0.5)
            self.assertAlmostEqual(r[1] - r[3], 98, delta=0.5)

    def test_gaps_and_centers_on_both_axes(self):
        items = """
            <Structure ID="1" identifier="wall" rect="0,100,20,20" />
            <Structure ID="2" identifier="wall" rect="90,50,60,40" />
            <Structure ID="3" identifier="wall" rect="300,-200,100,80"/>
        """
        for mode, basis, position in (
            ("distributeX", "gaps", [130, 50]),
            ("distributeX", "centers", [150, 50]),
            ("distributeY", "gaps", [90, -40]),
            ("distributeY", "centers", [90, -55]),
        ):
            with self.subTest(mode=mode, basis=basis):
                source = self.group(items)
                result, group = self.run_ops(
                    source, dict(op="arrange", ids=[3, 1, 2], mode=mode, basis=basis)
                )
                self.assertEqual(result["changed"], [2])
                self.assertEqual(effective_rect(group[2], self.catalog)[:2], position)
        source = self.group(items)
        _, group = self.run_ops(
            source, dict(op="arrange", ids=[3, 1, 2], mode="distributeY", basis="gaps", spacing=16)
        )
        self.assertEqual([effective_rect(e, self.catalog)[1] for e in group.values()], [100, 64, 8])

    def test_center_as_a_group_and_follow_door_gap_once(self):
        root = self.group("""
            <Hull ID="1" rect="0,300,600,300"/>
            <Item ID="2" identifier="door" rect="100,220,20,160" linked="3"><Door/></Item>
            <Gap ID="3" rect="94,220,32,160" horizontal="true"/>
            <Item ID="4" identifier="button" rect="160,160,20,20"/>
        """)
        result, group = self.run_ops(root, dict(op="arrange", mode="center", reference="room", ids=[3, 4, 2]))
        rects = {n: effective_rect(e, self.catalog) for n, e in group.items()}
        self.assertEqual(center(union([rects[2], rects[4]])), center(rects[1]))
        self.assertEqual(center(rects[2]), center(rects[3]))
        self.assertEqual(rects[4][0] - rects[2][0], 60)
        self.assertEqual(rects[4][1] - rects[2][1], -60)
        self.assertEqual(result["changed"], [2, 3, 4])

    def test_mirror_preserves_fixed_orientation_and_remaps_waypoints(self):
        root = self.group("""
            <Item ID="1" identifier="fixed" rect="-12,48,32,24" Rotation="37"/>
            <Item ID="2" identifier="door" rect="100,220,20,160" linked="3"><Door/></Item>
            <Gap ID="3" rect="94,220,32,160" horizontal="true"/>
            <WayPoint ID="4" x="102" y="148" spawn="Path" gap="3" linkedto0="5"/>
            <WayPoint ID="5" x="212" y="148" spawn="Path" linkedto0="4"/>
        """)
        original = [ET.tostring(e) for e in root]
        result, group = self.run_ops(root, dict(op="mirror", axis="x", position=24.5, ids=[1, 3, 4, 5]))
        data = result["arrangements"][0]
        mapping = data["copies"]
        self.assertEqual(data["fixedOrientation"], [mapping[1]])
        self.assertEqual([ET.tostring(root[i]) for i in range(len(original))], original)
        self.assertEqual(group[mapping[1]].get("rect"), "29,48,32,24")
        self.assertEqual(group[mapping[1]].get("Rotation"), "37")
        self.assertEqual(group[mapping[2]].get("linked"), str(mapping[3]))
        self.assertEqual(group[mapping[4]].get("gap"), str(mapping[3]))
        self.assertEqual(group[mapping[4]].get("linkedto0"), str(mapping[5]))
        self.assertEqual(group[mapping[5]].get("linkedto0"), str(mapping[4]))
        self.assertEqual(group[mapping[4]].get("x"), "-69")

    def test_batch_route_and_set_preserve_endpoint_order(self):
        root = self.group("""
            <Item ID="1" identifier="wire" rect="0,0,16,16"><Wire nodes="30;60;100;35;200;-10"/></Item>
            <Item ID="2" identifier="wire" rect="0,0,16,16"><Wire nodes="300;10;12;20"/></Item>
            <Item ID="3" identifier="button" rect="0,10,20,20"/>
        """)
        result, group = self.run_ops(
            root,
            dict(
                op="route",
                ids=[1, 2],
                via={"x": 80},
                attrs={"HiddenInGame": True},
                wireAttrs={"Width": 0.45, "UseSpriteDepth": True},
            ),
            dict(op="set", ids=[2, 1, 2], attrs={"Layer": "信号"}),
        )
        self.assertEqual(result["changed"], [1, 2])
        self.assertEqual(_nodes(group[1].find("Wire")), [[30, 60], [80, 60], [80, -10], [200, -10]])
        self.assertEqual(_nodes(group[2].find("Wire")), [[300, 10], [80, 10], [80, 20], [12, 20]])
        for n in (1, 2):
            self.assertEqual(_get(group[n], "layer"), "信号")
            self.assertEqual(_get(group[n], "HiddenInGame"), "true")
            self.assertEqual(_get(_child(group[n], "wire"), "width"), "0.45")
            self.assertEqual(_get(_child(group[n], "wire"), "UseSpriteDepth"), "true")
        self.assertFalse(_get(group[3], "layer"))

    def test_wire_attributes_use_numeric_width_and_boolean_switches(self):
        wire = '<Item ID="1" identifier="wire" rect="0,0,16,16"><Wire nodes="10;5;30;50"/></Item>'
        for width in (0.01, 10):
            attrs = {"Width": width, "UseSpriteDepth": True, "NoAutoLock": "False"}
            _, group = self.run_ops(self.group(wire), dict(op="route", id=1, wireAttrs=attrs))
            component = group[1].find("Wire")
            self.assertEqual(float(component.get("Width")), width)
            self.assertEqual(component.get("UseSpriteDepth"), "true")
            self.assertEqual(component.get("NoAutoLock"), "false")
            self.assertEqual(component.get("nodes"), "10;5;30;50")
        for values in (
            {"Width": -1},
            {"width": 0.009},
            {"Width": 10.01},
            {"Width": "bad"},
            {"UseSpriteDepth": "yes"},
            {"NoAutoLock": "invalid"},
            {"Locked": "invalid"},
        ):
            with self.subTest(attributes=values):
                with self.assertRaises(ValueError):
                    self.run_ops(self.group(wire), dict(op="route", ids=[1], wireAttrs=values))
                with self.assertRaises(ValueError):
                    self.run_ops(self.group(wire), dict(op="set", ids=[1], component="Wire", attrs=values))

    @unittest.skipUnless((GAME / "Content/Submarines/Dugong.sub").is_file(), "未找到本机游戏")
    def test_duplicated_circuit_inventory_wires_gaps_and_turret_arcs(self):
        catalog = Catalog(GAME, regular_paths=[])
        source = (GAME / "Content/Submarines/Dugong.sub").read_bytes()
        for axis in ("x", "y"):
            with self.subTest(axis=axis):
                root = decode(source)
                old = Scene(root, catalog, embedded=False)
                initial = ET.tostring(root)
                amount = len(root)
                result = apply(
                    root, catalog, [dict(op="mirror", ids=[375, 203, 329, 27, 4, 6], axis=axis, position=144)]
                )
                copied = result["arrangements"][0]
                ids = copied["copies"]
                self.assertIn(591, ids)
                self.assertIn(30, ids)
                self.assertFalse(set(copied["externalWires"]) & ids.keys())
                self.assertFalse(result["changed"] or result["deleted"])
                saved = Scene(decode(encode(root)), catalog, embedded=False)
                self.assertEqual(saved.get(ids[375])["contents"], [ids[n] for n in old.get(375)["contents"]])
                self.assertEqual(saved.get(ids[27])["gapId"], ids[30])
                self.assertEqual({t["id"] for t in saved.get(ids[591])["endpoints"]}, {ids[203], ids[329]})
                self.assertEqual(
                    saved.get(ids[591])["nodes"],
                    [[288 - x, y] if axis == "x" else [x, 288 - y] for x, y in old.get(591)["nodes"]],
                )
                for n in (4, 6):
                    before, after = old.get(n)["turret"], saved.get(ids[n])["turret"]
                    lo, hi = before["limits"]
                    a, b = after["limits"]
                    self.assertAlmostEqual(hi - lo, b - a)
                    self.assertAlmostEqual(
                        (a + hi - (180 if axis == "x" else 0)) / 360,
                        round((a + hi - (180 if axis == "x" else 0)) / 360),
                    )
                    self.assertEqual(before["scale"], after["scale"])
                root[:] = root[:amount]
                self.assertEqual(ET.tostring(root), initial)

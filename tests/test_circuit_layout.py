import unittest
from copy import deepcopy
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import edits
from blueprint import DEFAULT_GAME, decode, encode
from catalog import Catalog
from circuit_layout import trace_signal
from scene import Scene, center, overlap


def circuit(items, links, rooms=()):
    root = ET.Element("Submarine", name="电路", type="Player")
    for i, rect in enumerate(rooms, 5000):
        ET.SubElement(root, "Hull", ID=str(i), rect=rect)
    devices = {}
    for n, (kind, x, y, inputs, outputs, *settings) in items.items():
        item = ET.SubElement(
            root, "Item", ID=str(n), identifier=kind.lower(), name=kind, rect=f"{x},{y},16,16"
        )
        ET.SubElement(item, kind, settings[0] if settings else {})
        panel = ET.SubElement(item, "ConnectionPanel")
        for tag, ports in (("input", inputs), ("output", outputs)):
            for name in ports.split():
                devices[n, name] = ET.SubElement(panel, tag, name=name)
    for n, (start, end, *points) in links.items():
        wire = ET.SubElement(root, "Item", ID=str(n), identifier="bluewire", rect="0,0,1,1")
        nodes = []
        for i, key in enumerate((start, end)):
            if key:
                ET.SubElement(devices[key], "link", w=str(n), i=str(i))
                x, y = items[key[0]][1:3]
                nodes.append([x + 8, y - 8])
        ET.SubElement(wire, "Wire", nodes=";".join(str(v) for p in (points or nodes) for v in p))
    catalog = SimpleNamespace(prefabs={}, definitions={}, texts={}, key=lambda kind, key: key)
    return Scene(root, catalog, embedded=False)


def arrange(scene, ids, **kwargs):
    root = deepcopy(scene.root)
    report = edits.apply(root, scene.catalog, [dict(op="arrange_circuit", ids=ids, **kwargs)])
    return Scene(decode(encode(root)), scene.catalog, embedded=False), report["circuitLayouts"][0]


class CircuitTests(unittest.TestCase):
    def test_preserves_manual_wiring_settings_and_fixed_equipment(self):
        scene = circuit(
            {
                1: ("MotionSensor", 0, 0, "", "state_out"),
                2: ("NotComponent", 280, 50, "signal_in", "signal_out", {"Output": "12"}),
                3: ("DelayComponent", 64, 50, "signal_in", "signal_out", {"Delay": "2.75"}),
                4: ("Pump", 400, 0, "set_active power_in", ""),
                5: ("Reactor", 500, 0, "", "power_out"),
            },
            {
                10: ((1, "state_out"), (2, "signal_in"), [8, -8], [24, 110], [288, 42]),
                11: ((3, "signal_in"), (2, "signal_out"), [72, 42], [300, 320], [288, 42]),
                12: ((3, "signal_out"), (4, "set_active")),
                13: ((4, "power_in"), (5, "power_out")),
            },
        )
        ids = [4, 3, 2, 1]
        result, report = arrange(scene, ids)
        self.assertEqual(report["columns"], [[2], [3]])
        self.assertEqual(report["fixed"], [1, 4])
        self.assertEqual(report["wires"], [11])
        self.assertEqual(result.endpoints, scene.endpoints)
        for n in (1, 4, 5, 13):
            self.assertEqual(ET.tostring(result.elements[n]), ET.tostring(scene.elements[n]))
        for n in (2, 3):
            self.assertEqual(result.get(n)["pins"], scene.get(n)["pins"])
            self.assertEqual(ET.tostring(result.elements[n][0]), ET.tostring(scene.elements[n][0]))
        self.assertLess(result.get(2)["rect"][0], result.get(3)["rect"][0])
        self.assertEqual(result.get(2)["rect"][1], result.get(3)["rect"][1])
        self.assertEqual(result.get(10)["nodes"][:2], scene.get(10)["nodes"][:2])
        self.assertEqual(result.get(10)["nodes"][-1], center(result.get(2)["rect"]))
        self.assertEqual(result.get(11)["nodes"][0], center(result.get(3)["rect"]))
        self.assertEqual(result.get(11)["nodes"][-1], center(result.get(2)["rect"]))
        manual, _ = arrange(scene, ids, route=False)
        self.assertEqual(manual.get(11)["nodes"][1], [300, 320])
        again, repeated = arrange(result, ids)
        self.assertEqual(again.entities, result.entities)
        self.assertFalse(repeated["moved"] or repeated["wires"])
        trace = trace_signal(result, [4])
        self.assertEqual(trace["kind"], "mixed")
        self.assertEqual(trace["sources"], [1, 5])
        self.assertEqual({e["wire"] for e in trace["edges"] if not e["power"]}, {10, 11, 12})
        self.assertEqual(trace_signal(result, [4], pin="set_active")["sources"], [1])
        self.assertEqual(trace_signal(result, [13])["sources"], [5])

    def test_avoids_unselected_component_and_routes_around_it(self):
        scene = circuit(
            {
                1: ("NotComponent", 100, 0, "signal_in", "signal_out"),
                2: ("NotComponent", 0, 0, "signal_in", "signal_out"),
                3: ("MemoryComponent", 50, 0, "signal_in", "signal_out"),
            },
            {11: ((1, "signal_out"), (2, "signal_in"))},
        )
        result, _ = arrange(scene, [1, 2], columnGap=84)
        self.assertEqual(result.get(3)["rect"], scene.get(3)["rect"])
        self.assertFalse(any(overlap(result.get(n)["rect"], result.get(3)["rect"]) for n in [1, 2]))
        nodes = result.get(11)["nodes"]
        self.assertGreater(len(nodes), 2)
        for (x, y), (a, b) in zip(nodes, nodes[1:]):
            self.assertTrue(x == a or y == b)
            self.assertFalse(min(x, a) < 66 and max(x, a) > 50 and min(y, b) < 0 and max(y, b) > -16)

    def test_rooms_and_space_constraints(self):
        scene = circuit(
            {
                1: ("NotComponent", 140, 60, "signal_in", "signal_out"),
                2: ("NotComponent", 20, 60, "signal_in", "signal_out"),
                3: ("NotComponent", 234, 68, "signal_in", "signal_out"),
                4: ("NotComponent", 205, 68, "signal_in", "signal_out"),
                5: ("DelayComponent", 580, 300, "signal_in", "signal_out"),
            },
            {
                11: ((1, "signal_out"), (2, "signal_in")),
                12: ((3, "signal_out"), (4, "signal_in")),
                13: ((2, "signal_out"), (3, "signal_in"), [28, 52], [135, 34], [242, 60]),
            },
            ["0,100,180,100", "200,100,60,100"],
        )
        result, report = arrange(scene, [1, 2, 3, 4, 5])
        self.assertTrue(report["warnings"])
        self.assertEqual(report["ids"], [1, 2])
        self.assertEqual(report["fixed"], [3, 4, 5])
        self.assertEqual(result.get(13)["nodes"][1:], scene.get(13)["nodes"][1:])
        for n in (1, 2, 3, 4):
            self.assertEqual(result.get(n)["room"], scene.get(n)["room"])
        for n in (3, 4, 5, 12):
            self.assertEqual(result.get(n), scene.get(n))

    def test_relay_channels_and_bus_terminals(self):
        scene = circuit(
            {
                1: ("MotionSensor", 0, 0, "", "out"),
                2: ("WaterDetector", 0, 80, "", "out"),
                3: (
                    "RelayComponent",
                    120,
                    0,
                    "signal_in1 signal_in2 set_state power_in",
                    "signal_out1 signal_out2 state_out power_out",
                    {"IsOn": "False"},
                ),
                4: ("PowerTransfer", 200, 0, "", "power signal_0 signal_1"),
                5: ("Pump", 290, 0, "set_active power_in", ""),
                6: ("Controller", 0, 150, "", "out"),
                7: ("Reactor", 0, 200, "", "power_out"),
                8: ("PowerTransfer", 240, 0, "", "power signal_0 signal_1"),
            },
            {
                11: ((1, "out"), (3, "signal_in1")),
                12: ((2, "out"), (3, "signal_in2")),
                13: ((3, "signal_out1"), (4, "signal_0")),
                14: ((3, "signal_out2"), (4, "signal_1")),
                15: ((4, "signal_0"), (8, "signal_0")),
                16: ((8, "signal_0"), (5, "set_active")),
                17: ((6, "out"), (3, "set_state")),
                18: ((7, "power_out"), (3, "power_in")),
                19: ((3, "power_out"), (5, "power_in")),
            },
        )
        report = trace_signal(scene, [5], pin="set_active")
        self.assertEqual(report["sources"], [1, 6])
        self.assertFalse(report["cycles"])
        self.assertEqual({e["wire"] for e in report["edges"]}, {11, 13, 15, 16, 17})
        self.assertEqual([e["wire"] for e in report["edges"] if e.get("control")], [17])
        line = trace_signal(scene, [15])
        self.assertEqual([e["wire"] for e in line["edges"]].count(15), 1)
        self.assertFalse(line["cycles"])
        self.assertEqual(trace_signal(scene, [3], pin="signal_out2")["sources"], [2, 6])
        self.assertEqual(trace_signal(scene, [3], pin="state_out")["sources"], [6])
        power = trace_signal(scene, [5], pin="power_in")
        self.assertEqual(power["sources"], [7])
        self.assertEqual({e["wire"] for e in power["edges"]}, {18, 19})
        relay = next(e["relay"] for e in power["edges"] if e.get("relay"))
        self.assertEqual(relay, dict(id=3, isOn=False))

    def test_feedback_is_finite_and_keeps_wires(self):
        scene = circuit(
            {
                1: ("NotComponent", 200, 0, "signal_in", "signal_out"),
                2: ("DelayComponent", 100, 0, "signal_in", "signal_out"),
                3: ("AndComponent", 100, 0, "signal_in1 signal_in2", "signal_out"),
                4: ("MotionSensor", 0, 0, "", "state_out"),
            },
            {
                10: ((1, "signal_out"), (2, "signal_in")),
                11: ((2, "signal_out"), (3, "signal_in1")),
                12: ((3, "signal_out"), (1, "signal_in")),
                13: ((4, "state_out"), (3, "signal_in2")),
            },
        )
        report = trace_signal(scene, [1])
        self.assertEqual(report["cycles"], [[1, 2, 3]])
        self.assertEqual(report["sources"], [4])
        self.assertEqual(len(report["edges"]), 4)
        result, layout = arrange(scene, [3, 2, 1, 4])
        self.assertEqual(layout["cycles"], [[1, 2, 3]])
        self.assertEqual(scene.endpoints, result.endpoints)
        for i in [1, 2, 3]:
            self.assertFalse(
                any(overlap(result.get(i)["rect"], result.get(n)["rect"]) for n in [1, 2, 3, 4] if i != n)
            )

    def test_unknown_components_and_radio_are_candidates(self):
        scene = circuit(
            {
                1: ("CustomLogic", 0, 0, "message", "result"),
                2: ("WaterDetector", 0, 40, "", "wet"),
                3: ("WifiComponent", 100, 0, "signal_in", "signal_out", {"Channel": "4", "Range": "300"}),
                4: ("WifiComponent", 200, 0, "signal_in", "signal_out", {"Channel": "4"}),
                5: ("Pump", 300, 0, "set_active", ""),
                6: ("WifiComponent", 140, 0, "signal_in", "signal_out", {"Channel": "7"}),
            },
            {
                10: ((2, "wet"), (1, "message")),
                11: ((1, "result"), (3, "signal_in")),
                12: ((4, "signal_out"), (5, "set_active")),
                13: ((2, "wet"), (6, "signal_in")),
            },
        )
        report = trace_signal(scene, [5])
        self.assertEqual(report["sources"], [])
        self.assertEqual(report["candidates"], [2])
        self.assertTrue(report["warnings"])
        self.assertNotIn(6, [r["id"] for r in report["nodes"]])
        self.assertTrue(any(edge.get("wireless") and edge.get("candidate") for edge in report["edges"]))
        self.assertEqual(trace_signal(scene, [1], pin="result")["candidates"], [2])

    def test_multiplexer_selection_and_controlled_sources(self):
        items = {
            1: ("MotionSensor", 0, 0, "", "out"),
            2: ("WaterDetector", 0, 60, "", "out"),
            3: (
                "MultiplexerComponent",
                80,
                0,
                "signal_in0 signal_in1 set_input",
                "signal_out selected_input_out",
                {"SelectedConnection": "1"},
            ),
            4: ("MemoryComponent", 0, 120, "", "out"),
            5: (
                "DemultiplexerComponent",
                180,
                0,
                "signal_in",
                "signal_out0 signal_out1",
                {"SelectedConnection": "1"},
            ),
        }
        wires = {
            10: ((1, "out"), (3, "signal_in0")),
            11: ((2, "out"), (3, "signal_in1")),
            12: ((3, "signal_out"), (5, "signal_in")),
        }
        fixed = circuit(items, wires)
        self.assertEqual(trace_signal(fixed, [5], pin="signal_out1")["sources"], [2])
        self.assertFalse(trace_signal(fixed, [5], pin="signal_out0")["edges"])
        wired = circuit(items, wires | {13: ((4, "out"), (3, "set_input"))})
        report = trace_signal(wired, [3], pin="signal_out")
        self.assertEqual(report["candidates"], [1, 2])
        self.assertEqual(report["sources"], [4])
        self.assertEqual(trace_signal(wired, [3], pin="selected_input_out")["sources"], [4])

    def test_relay_channels_do_not_form_a_spurious_cycle(self):
        scene = circuit(
            {
                1: ("MotionSensor", 0, 0, "", "out"),
                2: ("RelayComponent", 80, 0, "signal_in1 signal_in2", "signal_out1 signal_out2"),
                3: ("NotComponent", 160, 0, "signal_in", "signal_out"),
                4: ("Pump", 240, 0, "set_active", ""),
            },
            {
                10: ((1, "out"), (2, "signal_in1")),
                11: ((2, "signal_out1"), (3, "signal_in")),
                12: ((3, "signal_out"), (2, "signal_in2")),
                13: ((2, "signal_out2"), (4, "set_active")),
            },
        )
        report = trace_signal(scene, [4])
        self.assertEqual(report["sources"], [1])
        self.assertEqual([e["wire"] for e in report["edges"]], [13, 12, 11, 10])
        self.assertFalse(report["cycles"])
        result, layout = arrange(scene, [2, 3])
        self.assertFalse(layout["cycles"])
        self.assertEqual(result.endpoints, scene.endpoints)
        self.assertEqual(trace_signal(result, [4])["edges"], report["edges"])
        self.assertEqual(ET.tostring(result.elements[2][0]), ET.tostring(scene.elements[2][0]))

    def test_single_power_wire_does_not_follow_sibling_feeds(self):
        scene = circuit(
            {
                1: ("Reactor", 0, 0, "", "power_out"),
                2: ("PowerContainer", 0, 60, "power_in", "power_out"),
                3: ("OxygenGenerator", 160, 0, "power_in", ""),
            },
            {
                10: ((3, "power_in"), (1, "power_out")),
                11: ((2, "power_out"), (3, "power_in")),
            },
        )
        self.assertEqual(trace_signal(scene, [3])["sources"], [1, 2])
        self.assertEqual(trace_signal(scene, [10])["sources"], [1])
        self.assertEqual(trace_signal(scene, [11])["sources"], [2])

    def test_validation(self):
        scene = circuit({1: ("NotComponent", 0, 0, "signal_in", "signal_out")}, {})
        for opts in (dict(columnGap=-1), dict(rowGap=1025), dict(route=1)):
            with self.assertRaises(ValueError):
                arrange(scene, [1], **opts)
        with self.assertRaises(ValueError):
            trace_signal(scene, [1], pin="missing")


@unittest.skipUnless((DEFAULT_GAME / "Content/Submarines/Dugong.sub").is_file(), "需要本机游戏")
class VanillaCircuitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(DEFAULT_GAME, regular_paths=[])

    def boat(self, name):
        return Scene(
            decode((DEFAULT_GAME / "Content/Submarines" / (name + ".sub")).read_bytes()),
            self.catalog,
            embedded=False,
        )

    def test_oxygen_generator_feed_and_turret_batteries(self):
        scene = self.boat("Dugong")
        for ids, pin in [([203], None), ([203], "power_in"), ([591], None)]:
            report = trace_signal(scene, ids, pin=pin)
            self.assertEqual(set(report["sources"]), {267, 373, 374})
            path = next(route for route in report["powerRoutes"] if route["source"]["id"] == 267)
            self.assertEqual(path["devices"], [267, 240, 252, 321, 329, 203])
            self.assertEqual(path["wires"], [557, 558, 568, 570, 591])
            self.assertTrue(all(e["candidate"] and e["power"] for e in report["edges"]))
            self.assertTrue(any(e.get("bidirectional") for e in report["edges"]))
        turret = trace_signal(scene, [6], pin="power_in")
        self.assertEqual(turret["sources"], [152, 153])
        self.assertTrue(all(len(path["wires"]) == 1 for path in turret["powerRoutes"]))
        self.assertEqual(trace_signal(scene, [32])["sources"], [28])

    def test_circuit_box_and_distributor(self):
        box = self.boat("Azimuth")
        report = trace_signal(box, [707], pin="silent_running_state_out")
        self.assertEqual(report["sources"], [446])
        self.assertEqual({e["wire"] for e in report["edges"]}, {None, 635, 850, 851})
        self.assertTrue(
            all(n["rect"] == box.get(707)["rect"] for n in report["nodes"] if n.get("box") == 707)
        )
        self.assertTrue(all(e["box"] == 707 for e in report["edges"] if e["wire"] is None))
        scene = self.boat("Herja")
        report = trace_signal(scene, [62], pin="power_in")
        source = next(p for p in report["powerRoutes"] if p["source"]["id"] == 193)
        self.assertEqual(source["distributors"][0]["pin"], "power_out_2")
        branch = next(e["distributor"] for e in report["edges"] if "distributor" in e)
        self.assertEqual((branch["pin"], branch["ratio"]), ("power_out_2", 100))

    def test_real_three_branch_layout_preserves_pins(self):
        scene = self.boat("Typhon2")
        ids = [914, 915, 1357, 1358, 1360, 1363, 1364, 1366, 1367, 1368]
        after, report = arrange(scene, ids)
        self.assertFalse(report["warnings"])
        self.assertEqual(len(report["wires"]), 11)
        self.assertEqual(after.endpoints, scene.endpoints)
        for n in ids:
            self.assertEqual(after.get(n)["room"], 472)
        self.assertEqual(set(report["ids"]), set(ids))
        old, new = trace_signal(scene, [1364]), trace_signal(after, [1364])
        self.assertEqual(old["edges"], new["edges"])
        self.assertEqual(old["sources"], new["sources"])
        _, again = arrange(after, ids)
        self.assertFalse(again["moved"] or again["wires"])

import unittest
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from blueprint_checks import check
from scene import Scene


def blueprint(body):
    catalog = SimpleNamespace(key=lambda kind, key: key, prefabs={}, definitions={}, texts={})
    return Scene(ET.fromstring(f'<Submarine type="Player" name="检查">{body}</Submarine>'), catalog)


class BlueprintChecks(unittest.TestCase):
    def test_gap_direction_without_horizontal_matches_game_loading(self):
        rooms = '<Hull ID="1" rect="0,200,200,200"/><Hull ID="2" rect="200,200,200,200"/>'
        old = blueprint(rooms + '<Gap ID="3" x="192" y="151" width="16" height="100"/>')
        self.assertEqual(old.get(3)["sides"], [1, 2])
        self.assertEqual(old.passages[1], [{"gap": 3, "room": 2}])
        self.assertFalse(any(i["code"] == "gap-in-hull" for i in old.issues))
        explicit = blueprint(rooms + '<Gap ID="3" rect="192,151,16,100" horizontal="false"/>')
        self.assertEqual(explicit.get(3)["sides"], [1, 1])

    def test_missing_compartment_groups_pumps_and_excludes_open_sea(self):
        part = dict(scale=1, resizeX=True, resizeY=True)
        catalog = SimpleNamespace(
            key=lambda kind, key: key,
            prefabs={"wall": dict(part, hasBody=True), "pump": dict(part, name="水泵")},
            definitions={"wall": ET.Element("Structure"), "pump": ET.fromstring("<Item><Pump/></Item>")},
            texts={},
        )
        shell = """
            <Hull ID="1" rect="0,160,384,160"/>
            <Gap ID="2" horizontal="false" rect="16,16,352,32"/>
            <Gap ID="3" horizontal="true" rect="368,120,32,80"/>
            <Structure ID="4" identifier="wall" rect="-8,0,16,208"/>
            <Structure ID="5" identifier="wall" rect="376,0,16,208"/>
            <Structure ID="6" identifier="wall" rect="0,-192,384,16"/>
            <Item ID="7" identifier="pump" rect="64,-120,48,32"><Pump/></Item>
            <Item ID="8" identifier="pump" rect="244,-120,48,32"><Pump/></Item>
            <WayPoint ID="9" x="432" y="64" spawn="Path"/>
        """

        def missing(extra=""):
            root = ET.fromstring(f'<Submarine type="Player">{shell}{extra}</Submarine>')
            return [i for i in Scene(root, catalog).issues if i["code"] == "missing-hull"]

        room = '<Hull ID="10" rect="0,0,384,200"/>'
        self.assertEqual(missing(room), [])
        (issue,) = missing()
        self.assertEqual(issue["ids"], [2, 7, 8])
        x, y, w, h = issue["rect"]
        self.assertTrue(x < 88 < 268 < x + w and y - h < -136 < y)
        self.assertLessEqual(y, 0)
        self.assertNotIn(3, issue["ids"])
        self.assertEqual(
            missing('<Hull ID="10" rect="0,0,192,200"/><Hull ID="11" rect="192,0,192,200"/>'), []
        )

    def test_path_outside_hull_does_not_identify_an_open_space_as_a_room(self):
        body = (
            '<Hull ID="1" rect="0,96,192,96"/>'
            '<Gap ID="2" rect="16,8,160,16" horizontal="false"/>'
            '<WayPoint ID="3" x="60" y="-75" spawn="Path"/>'
        )
        self.assertFalse(any(i["code"] == "missing-hull" for i in blueprint(body).issues))

    def test_gap_and_paths(self):
        s = blueprint(
            '<Hull ID="1" rect="0,200,200,200"/>'
            '<Gap ID="2" horizontal="true" rect="75,150,30,100"/>'
            '<Gap ID="3" horizontal="true" rect="195,150,10,100"/>'
            '<Gap ID="4" horizontal="true" rect="300,150,30,100"/>'
            '<WayPoint ID="5" x="10" y="10" gap="1" linkedto0="2"/>'
        )
        rows = check(s)
        self.assertEqual(
            {(i["system"], i["code"]) for i in rows},
            {
                ("hull", "gap-in-hull"),
                ("hull", "gap-outside"),
                ("paths", "path-link"),
                ("paths", "gap-missing"),
                ("paths", "path-isolated"),
            },
        )
        self.assertFalse(any(3 in i["ids"] for i in rows))

    def test_relay_bridges_only_input_to_output(self):
        for pin, expected in [
            ("power_out", set()),
            ("power_in", {"wire-direction", "power-disconnected"}),
            ("signal_out", {"wire-type", "power-disconnected"}),
        ]:
            source = "input" if pin == "power_in" else "output"
            s = blueprint(f'''
            <Item ID="1" rect="0,0,10,10"><Reactor/><ConnectionPanel>
              <{source} name="{pin}"><link w="10" i="0"/></{source}></ConnectionPanel></Item>
            <Item ID="2" rect="32,0,10,10"><RelayComponent IsOn="false"/><ConnectionPanel>
              <input name="power_in"><link w="10" i="1"/></input>
              <output name="power_out"><link w="11" i="0"/></output></ConnectionPanel></Item>
            <Item ID="3" rect="64,0,10,10"><Pump PowerConsumption="100"/><ConnectionPanel>
              <input name="power_in"><link w="11" i="1"/></input></ConnectionPanel></Item>
            <Item ID="10" rect="0,0,0,0"><Wire nodes="0;0;32;0"/></Item>
            <Item ID="11" rect="0,0,0,0"><Wire nodes="32;0;64;0"/></Item>''')
            self.assertEqual({i["code"] for i in check(s)}, expected)

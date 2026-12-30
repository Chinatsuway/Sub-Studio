import unittest
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from scene import Scene


def wp(n, x, y, links=(), **attrs):
    data = dict(ID=str(n), x=str(x - 8), y=str(y + 8), **attrs)
    for index, peer in enumerate(links):
        data[f"linkedto{index}"] = str(peer)
    return ET.tostring(ET.Element("WayPoint", data), encoding="unicode")


def scene(body, **prefabs):
    base = {"scale": 1, "resizeX": False, "resizeY": False}
    catalog = SimpleNamespace(
        prefabs={k: {**base, **p} for k, p in prefabs.items()},
        definitions={k: ET.Element("Structure") for k in prefabs},
        texts={},
        key=lambda kind, ident: ident,
    )
    return Scene(ET.fromstring(f'<Submarine name="试验艇" type="Player">{body}</Submarine>'), catalog)


class NavigationChecks(unittest.TestCase):
    room = '<Hull ID="1" rect="0,250,500,250"/>'

    def paths(self, body, **prefabs):
        s = scene(self.room + body, **prefabs)
        return [(i["code"], i["ids"]) for i in s.issues if i.get("system") == "paths"]

    def test_ladder_and_invalid_references(self):
        nodes = wp(10, 50, 30, [11], ladders="20") + wp(11, 50, 170)
        ladder = '<Item ID="20" identifier="ladder" rect="25,210,50,210"><Ladder/></Item>'
        self.assertEqual(self.paths(nodes + ladder), [])
        for attr in (
            "IsDisabled",
            "HiddenInGame",
            "NonInteractable",
            "NonPlayerTeamInteractable",
            "OrderedToBeIgnored",
        ):
            with self.subTest(attr=attr):
                disabled = ladder.replace('ID="20"', f'ID="20" {attr}="true"')
                self.assertEqual(self.paths(nodes + disabled), [("ladder-missing", [10, 20])])
        self.assertEqual(self.paths(nodes), [("ladder-missing", [10])])

    def test_disabled_and_missing_targets_do_not_duplicate_link_warnings(self):
        path = wp(10, 40, 30, [11, 12, 13]) + wp(11, 200, 30) + wp(12, 80, 30, IsDisabled="true")
        self.assertEqual(self.paths(path), [])
        self.assertEqual(self.paths(wp(10, 40, 30, [10])), [("path-link", [10]), ("path-isolated", [10])])

    def test_wall_rotation_platform_and_stairs(self):
        nodes = wp(10, 40, 75, [12]) + wp(12, 230, 75)
        shell = '<Structure ID="60" rect="20,85,200,20" identifier="wall" Rotation="90"/>'
        solid = {"hasBody": True}
        self.assertEqual(self.paths(nodes + shell, wall=solid), [("path-wall", [10, 12, 60])])
        self.assertEqual(self.paths(nodes + shell, wall=dict(solid, platform=True)), [])
        self.assertEqual(self.paths(nodes + shell, wall=dict(solid, stairDirection="right")), [])
        self.assertEqual(
            self.paths(nodes + shell.replace('ID="60"', 'ID="60" DisableCollision="true"'), wall=solid), []
        )

    def test_islands_highlight_available_nearest_endpoints(self):
        nodes = (
            wp(10, 40, 40, [11]) + wp(11, 180, 40) + wp(12, 410, 40, [13]) + wp(13, 220, 40) + wp(14, 470, 40)
        )
        self.assertEqual(self.paths(nodes), [("path-isolated", [14]), ("path-island", [13, 11])])
        gap = '<Gap ID="20" rect="190,120,20,120" horizontal="true"/>'
        door = '<Item ID="21" rect="190,120,20,120"><Door/></Item>'
        for opening in (gap, door, gap + door.replace('ID="21"', 'ID="21" linked="20"')):
            with self.subTest(opening=opening):
                self.assertEqual(
                    self.paths(nodes + opening), [("path-isolated", [14]), ("path-island", [12, 10])]
                )
        self.assertEqual(
            self.paths(nodes.replace('ID="13"', 'ID="13" gap="20"') + gap),
            [("path-isolated", [14]), ("path-island", [12, 10])],
        )

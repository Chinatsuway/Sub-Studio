import unittest
from itertools import pairwise
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from auto_waypoints import generate_waypoints
from blueprint import DEFAULT_GAME, decode, encode
from catalog import Catalog
from edits import _Batch
from scene import Scene, center, contains


def blueprint(body, kind="Player"):
    base = {"scale": 1, "resizeX": False, "resizeY": False, "hasBody": True}
    prefabs = {
        "wall": base,
        "platform": dict(base, platform=True),
        "stairs": dict(base, stairDirection="right"),
    }
    catalog = SimpleNamespace(
        prefabs=prefabs,
        definitions={key: ET.Element("Structure") for key in prefabs},
        texts={},
        key=lambda kind, identifier: identifier,
    )
    root = ET.fromstring(f'<Submarine name="测试" type="{kind}">{body}</Submarine>')
    return Scene(root, catalog)


def generate(scene, **options):
    batch = _Batch(scene.root, scene.catalog)
    report = generate_waypoints(batch, scene, **options)
    saved = Scene(decode(encode(batch.root)), scene.catalog, embedded=False)
    return saved, batch, report


def paths(scene):
    return {
        n: e
        for n, e in scene.entities.items()
        if e["kind"] == "WayPoint" and not e["disabled"] and e["attrs"].get("spawn", "Path") == "Path"
    }


class WaypointGenerationTests(unittest.TestCase):
    def assert_connected(self, scene):
        nodes = paths(scene)
        self.assertGreater(len(nodes), 1)
        self.assertEqual([i for i in scene.issues if i.get("system") == "paths"], [])
        for n, point in nodes.items():
            self.assertTrue(point["links"])
            self.assertNotIn(n, point["links"])
            for target in point["links"]:
                self.assertIn(n, nodes[target]["links"])

    def test_gap_and_open_door_must_be_used(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,300,240"/>
          <Hull ID="2" rect="300,240,300,240"/>
          <Gap ID="3" rect="284,208,32,208" horizontal="true"/>
          <Item ID="4" rect="284,208,32,208" linked="3"><Door IsOpen="true"/></Item>
          <WayPoint ID="5" x="142" y="118" spawn="Human" job="captain"/>
        """)
        result, _, report = generate(scene)
        self.assert_connected(result)
        nodes = paths(result)
        (portal,) = [n for n, e in nodes.items() if e["attrs"].get("gap") == "3"]
        self.assertEqual(center(nodes[portal]["rect"]), [300, 110])
        self.assertEqual({nodes[n]["room"] for n in nodes[portal]["links"]}, {1, 2})
        self.assertEqual(report["links"], len(nodes) - 1)
        self.assertFalse(result.entities[5]["links"])
        for n, e in nodes.items():
            if n != portal:
                self.assertTrue(all(i == portal or nodes[i]["room"] == e["room"] for i in e["links"]))
        _, repeat, _ = generate(result)
        self.assertFalse(repeat.created or repeat.changed or repeat.deleted)
        del result.elements[portal].attrib["gap"]
        repaired, repair, _ = generate(Scene(result.root, result.catalog))
        self.assertFalse(repair.created or repair.deleted)
        self.assertEqual(repair.changed, {portal})
        self.assertEqual(repaired.elements[portal].get("gap"), "3")

    def test_ladder_hatch_and_intermediate_platform(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,720,480,240"/>
          <Hull ID="2" rect="0,480,480,480"/>
          <Structure ID="3" identifier="wall" rect="0,0,480,24"/>
          <Structure ID="4" identifier="platform" rect="0,240,480,16"/>
          <Structure ID="5" identifier="platform" rect="0,480,480,16"/>
          <Gap ID="6" rect="176,496,128,32" horizontal="false"/>
          <Item ID="7" rect="176,496,128,32" linked="6"><Door horizontal="true"/></Item>
          <Item ID="8" rect="232,600,16,600"><Ladder/></Item>
          <Item ID="9" rect="392,600,16,600" NonInteractable="true"><Ladder/></Item>
        """)
        result, _, _ = generate(scene)
        self.assert_connected(result)
        nodes = paths(result)
        (hatch,) = [e for e in nodes.values() if e["attrs"].get("gap") == "6"]
        self.assertEqual(hatch["attrs"]["ladders"], "8")
        self.assertEqual(center(hatch["rect"]), [240, 480])
        levels = []
        for e in nodes.values():
            x, y = center(e["rect"])
            if ladder := e["attrs"].get("ladders"):
                self.assertEqual(ladder, "8")
                self.assertEqual(x, 240)
                levels.append(y)
                exits = [center(nodes[i]["rect"]) for i in e["links"] if "ladders" not in nodes[i]["attrs"]]
                self.assertEqual(len(exits), 2 if y in (110, 350, 590) else 0)
                self.assertTrue(all(py == y for _, py in exits))
            else:
                self.assertIn(y, (110, 350, 590))
        self.assertTrue({110, 350, 590}.issubset(levels))
        levels.sort()
        self.assertLessEqual(max(b - a for a, b in pairwise(levels)), 75)

    def test_walk_between_ladder_and_door(self):
        for sill in (0, 16):
            with self.subTest(sill=sill):
                scene = blueprint(f"""
                  <Hull ID="1" rect="0,240,480,240"/>
                  <Hull ID="2" rect="480,240,260,240"/>
                  <Gap ID="3" rect="464,{208 + sill},32,208" horizontal="true"/>
                  <Item ID="4" rect="464,{208 + sill},32,208" linked="3"><Door/></Item>
                  <Item ID="5" rect="391,240,16,240"><Ladder/></Item>
                """)
                result, _, _ = generate(scene)
                self.assert_connected(result)
                nodes = paths(result)
                (door,) = [e for e in nodes.values() if e["attrs"].get("gap") == "3"]
                (landing,) = [e for e in nodes.values() if center(e["rect"]) == [399, 110]]
                self.assertEqual(landing["attrs"]["ladders"], "5")
                self.assertEqual(len(door["links"]), 2)
                for anchor in (landing, door):
                    (step,) = [nodes[i] for i in anchor["links"] if 399 < center(nodes[i]["rect"])[0] < 480]
                    self.assertEqual(center(step["rect"])[1], center(anchor["rect"])[1])
                    self.assertNotIn("ladders", step["attrs"])
                    self.assertNotIn("gap", step["attrs"])
                _, repeat, _ = generate(result)
                self.assertFalse(repeat.created or repeat.changed or repeat.deleted)

    def test_walk_uses_the_deck_at_a_door_when_hulls_extend_into_the_floor(self):
        for sill in (0, 36):
            with self.subTest(sill=sill):
                scene = blueprint(f"""
                  <Hull ID="1" rect="0,240,480,272"/>
                  <Hull ID="2" rect="480,240,260,256"/>
                  <Gap ID="3" rect="464,{192 + sill},32,192" horizontal="true"/>
                  <Item ID="4" rect="464,{192 + sill},32,192" linked="3"><Door/></Item>
                  <Structure ID="5" identifier="wall" rect="0,0,740,40"/>
                """)
                result, _, _ = generate(scene)
                self.assert_connected(result)
                self.assertEqual({center(e["rect"])[1] for e in paths(result).values()}, {110 + sill})

    def test_rotated_wall_blocks_both_directions(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,600,240"/>
          <Structure ID="2" identifier="wall" rect="180,132,240,24" Rotation="90"/>
        """)
        result, _, _ = generate(scene)
        nodes = paths(result)
        self.assertGreaterEqual(len(nodes), 4)
        for point in nodes.values():
            x = center(point["rect"])[0]
            self.assertGreater(abs(x - 300), 12)
            self.assertTrue(all((center(nodes[n]["rect"])[0] - 300) * (x - 300) > 0 for n in point["links"]))
        self.assertEqual([i["code"] for i in result.issues if i.get("system") == "paths"], ["path-island"])

    def test_short_ramp_keeps_the_intermediate_level_before_a_door(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,352,320,352"/>
          <Hull ID="2" rect="320,352,48,304"/>
          <Hull ID="3" rect="368,352,320,256"/>
          <Gap ID="4" rect="304,304,32,256" horizontal="true"/>
          <Gap ID="5" rect="359,304,34,208" horizontal="true"/>
          <Item ID="6" rect="364,304,24,208" linked="5"><Door/></Item>
        """)
        result, _, _ = generate(scene)
        self.assert_connected(result)
        nodes = paths(result)
        self.assertIn(158, [center(e["rect"])[1] for e in nodes.values()])
        for node in nodes.values():
            y = center(node["rect"])[1]
            for other in node["links"]:
                rise = abs(center(nodes[other]["rect"])[1] - y)
                self.assertLessEqual(rise, 0 if node["attrs"].get("gap") == "5" else 60)

    def test_two_ladders_share_one_hatch(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,480,480,240"/>
          <Hull ID="2" rect="0,240,480,240"/>
          <Gap ID="3" rect="176,256,128,32" horizontal="false"/>
          <Item ID="4" rect="176,256,128,32" linked="3"><Door horizontal="true"/></Item>
          <Item ID="5" rect="232,480,16,240"><Ladder/></Item>
          <Item ID="6" rect="232,240,16,240"><Ladder/></Item>
        """)
        result, _, _ = generate(scene)
        self.assert_connected(result)
        nodes = paths(result)
        (hatch,) = [e for e in nodes.values() if e["attrs"].get("gap") == "3"]
        self.assertEqual({nodes[n]["attrs"]["ladders"] for n in hatch["links"]}, {"5", "6"})

    def test_ladder_and_gap_can_share_a_point_on_each_floor(self):
        for w, h in ((300, 240), (120, 125)):
            with self.subTest(width=w):
                existing = '<WayPoint ID="5" x="112" y="118"/>' if w == 120 else ""
                scene = blueprint(f"""
                  <Hull ID="1" rect="0,{h},{w},{h}"/>
                  <Hull ID="2" rect="{w},{h},{w},{h}"/>
                  <Item ID="3" rect="{w - 10},{h},20,{h}"><Ladder/></Item>
                  <Gap ID="4" rect="{w - 16},{h},32,{h}" horizontal="true"/>
                  {existing}
                """)
                result, _, _ = generate(scene)
                self.assert_connected(result)
                nodes = paths(result)
                self.assertEqual(len(nodes), len({tuple(center(e["rect"])) for e in nodes.values()}))
                (portal,) = [e for e in nodes.values() if e["attrs"].get("gap") == "4"]
                self.assertEqual(portal["attrs"]["ladders"], "3")
                _, repeat, _ = generate(result)
                self.assertFalse(repeat.created or repeat.changed or repeat.deleted)

    def test_stairs_cross_decks_and_follow_horizontal_flip(self):
        for flip in ("true", "false"):
            scene = blueprint(f"""
              <Hull ID="1" rect="0,480,640,240"/>
              <Hull ID="2" rect="0,240,640,240"/>
              <Gap ID="3" rect="160,256,320,32" horizontal="false"/>
              <Structure ID="4" identifier="stairs" rect="192,320,256,320" flippedx="{flip}"/>
            """)
            result, _, _ = generate(scene)
            self.assert_connected(result)
            nodes = paths(result)
            (mid,) = [e for e in nodes.values() if center(e["rect"]) == [320, 226]]
            (x1, y1), (x2, y2) = sorted(center(nodes[n]["rect"]) for n in mid["links"])
            self.assertTrue(x1 < 320 < x2)
            self.assertEqual(y1 > y2, flip == "true")

    def test_corridor_does_not_branch_into_middle_of_short_stairs(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,320,480,200"/>
          <Hull ID="2" rect="0,120,480,120"/>
          <Structure ID="3" identifier="stairs" rect="156,190,128,190"/>
        """)
        result, _, _ = generate(scene)
        self.assert_connected(result)
        nodes = paths(result)
        (mid,) = [e for e in nodes.values() if center(e["rect"]) == [220, 161]]
        self.assertEqual(sorted(center(nodes[n]["rect"]) for n in mid["links"]), [[161, 100], [279, 222]])

    def test_regional_rebuild_preserves_manual_nodes_and_boundary_links(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,1000,240"/>
          <WayPoint ID="2" x="42" y="118" spawn="Path" linkedto0="3"/>
          <WayPoint ID="3" x="142" y="118" spawn="Path" linkedto0="2" linkedto1="4"/>
          <WayPoint ID="4" x="242" y="118" spawn="Path" linkedto0="3"/>
          <WayPoint ID="5" x="442" y="118" spawn="Path" tags="quest"/>
          <WayPoint ID="6" x="542" y="118" spawn="ExitPoint" exitpointsize="20,20"/>
          <WayPoint ID="7" x="642" y="118" spawn="Path" IsDisabled="true"/>
          <WayPoint ID="8" x="742" y="118" spawn="Enemy"/>
          <WayPoint ID="9" x="842" y="118" spawn="Human, Cargo"/>
          <WayPoint ID="10" x="942" y="118" spawn="Path"/>
        """)
        rect = [100, 200, 800, 180]
        result, batch, _ = generate(scene, rect=rect, rebuild=True)
        self.assertEqual(batch.deleted, {4})
        self.assertGreater(len(batch.created), 0)
        self.assertTrue(all(contains(rect, center(result.entities[i]["rect"])) for i in batch.created))
        for n in (2, 3, 5, 6, 7, 8, 9, 10):
            self.assertIn(n, result.entities)
        self.assertEqual(result.entities[2]["links"], [3])
        self.assertIn(2, result.entities[3]["links"])
        self.assertEqual(result.entities[5]["attrs"]["tags"], "quest")
        self.assertTrue(result.entities[10]["links"])
        self.assert_connected(result)

    def test_no_hulls_preserves_existing_points(self):
        scene = blueprint('<WayPoint ID="2" x="0" y="0" spawn="Path"/>')
        _, batch, report = generate(scene, rebuild=True)
        self.assertFalse(batch.created or batch.changed or batch.deleted)
        self.assertTrue(report["warnings"])

    def test_rebuild_keeps_paths_in_rooms_without_a_replacement(self):
        for rect in (None, [0, 550, 400, 480]):
            with self.subTest(rect=rect):
                scene = blueprint("""
                  <Hull ID="1" rect="0,240,500,240"/>
                  <Hull ID="2" rect="0,640,500,240"/>
                  <Structure ID="3" identifier="wall" rect="0,0,500,16"/>
                  <WayPoint ID="4" x="42" y="518" linkedto0="5"/>
                  <WayPoint ID="5" x="142" y="518" linkedto0="4"/>
                """)
                result, batch, report = generate(scene, rect=rect, rebuild=True)
                self.assertGreater(len(batch.created), 1)
                self.assertEqual(batch.deleted, set())
                self.assertEqual(result.entities[4]["links"], [5])
                self.assertEqual(result.entities[5]["links"], [4])
                self.assertTrue(report["warnings"])

    def test_narrow_region_does_not_bridge_distant_nodes(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,3000,240"/>
          <WayPoint ID="2" x="92" y="118"/>
          <WayPoint ID="3" x="2892" y="118"/>
        """)
        _, batch, _ = generate(scene, rect=[1490, 130, 20, 40])
        self.assertFalse(batch.created or batch.changed or batch.deleted)

    def test_interior_replacement_does_not_remove_an_exterior_route(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,500,240"/>
          <WayPoint ID="2" x="42" y="510" linkedto0="3"/>
          <WayPoint ID="3" x="142" y="510" linkedto0="2"/>
          <WayPoint ID="4" x="42" y="-210" tags="quest"/>
          <WayPoint ID="5" x="142" y="-210" tags="quest"/>
          <WayPoint ID="6" x="242" y="-210" tags="quest"/>
          <WayPoint ID="7" x="342" y="-210" tags="quest"/>
        """)
        result, batch, report = generate(scene, exterior=True, rebuild=True)
        self.assertGreater(len(batch.created), 1)
        self.assertFalse(batch.deleted)
        self.assertEqual(result.entities[2]["links"], [3])
        self.assertEqual(result.entities[3]["links"], [2])
        self.assertTrue(report["warnings"])

    def test_repair_a_missing_node_without_changing_the_rest_of_the_route(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,500,240"/>
          <WayPoint ID="2" x="42" y="118" linkedto0="3"/>
          <WayPoint ID="3" x="142" y="118" linkedto0="2"/>
          <WayPoint ID="4" x="342" y="118" linkedto0="5"/>
          <WayPoint ID="5" x="442" y="118" linkedto0="4"/>
        """)
        result, batch, report = generate(scene)
        self.assert_connected(result)
        (added,) = batch.created
        self.assertEqual(center(result.entities[added]["rect"]), [250, 110])
        self.assertEqual(set(result.entities[added]["links"]), {3, 4})
        self.assertEqual(report["links"], 2)
        self.assertEqual(batch.changed - {added}, {3, 4})

    def test_tall_opening_links_both_decks(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,480,480,480"/>
          <Hull ID="2" rect="480,480,480,480"/>
          <Structure ID="3" identifier="platform" rect="0,240,960,16"/>
          <Structure ID="4" identifier="wall" rect="0,0,960,24"/>
          <Gap ID="5" rect="464,480,32,480" horizontal="true"/>
          <Item ID="6" rect="232,380,16,380"><Ladder/></Item>
        """)
        result, _, _ = generate(scene)
        self.assert_connected(result)
        portals = [e for e in paths(result).values() if e["attrs"].get("gap") == "5"]
        self.assertEqual({center(e["rect"])[1] for e in portals}, {110, 350})

    def test_unsupported_hull_and_small_vent_are_not_walkable(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,500,240"/>
          <Hull ID="2" rect="0,640,500,240"/>
          <Structure ID="3" identifier="wall" rect="0,0,500,16"/>
          <Gap ID="4" rect="-16,128,32,32" horizontal="true"/>
        """)
        result, _, _ = generate(scene)
        self.assert_connected(result)
        self.assertTrue(all(e.get("room") == 1 and "gap" not in e["attrs"] for e in paths(result).values()))

    def test_ruin_uses_a_swimming_grid(self):
        result, _, _ = generate(blueprint('<Hull ID="1" rect="0,500,600,500"/>', "Ruin"))
        self.assert_connected(result)
        self.assertGreaterEqual(len({center(e["rect"])[1] for e in paths(result).values()}), 3)

    def test_ruin_grid_reuses_a_nearby_ladder_on_the_first_pass(self):
        scene = blueprint(
            """
          <Hull ID="1" rect="0,150,350,150"/>
          <Item ID="3" rect="140,240,20,240"><Ladder/></Item>
        """,
            "Ruin",
        )
        result, _, _ = generate(scene, spacing=60)
        self.assert_connected(result)
        self.assertTrue(any(e["attrs"].get("ladders") == "3" for e in paths(result).values()))
        _, repeat, _ = generate(result, spacing=60)
        self.assertFalse(repeat.created or repeat.changed or repeat.deleted)

    def test_recessed_airlock_needs_a_turn_before_the_outer_route(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,480,240"/>
          <Gap ID="2" rect="-16,224,32,208" horizontal="true"/>
          <Item ID="3" rect="-16,224,32,208" linked="2"><Door/></Item>
          <Structure ID="4" identifier="wall" rect="-120,256,600,16"/>
          <Structure ID="5" identifier="wall" rect="-120,0,600,16"/>
          <Structure ID="6" identifier="wall" rect="-304,720,16,1200"/>
        """)
        result, _, report = generate(scene, exterior=True)
        self.assert_connected(result)
        self.assertEqual(report["warnings"], [])
        self.assertTrue(
            any(
                -288 < x < -120 and 0 < y < 240
                for x, y in (center(e["rect"]) for e in paths(result).values())
            )
        )

    def test_exterior_ring_joins_the_airlock(self):
        scene = blueprint("""
          <Hull ID="1" rect="0,240,480,240"/>
          <Gap ID="2" rect="-16,208,32,208" horizontal="true"/>
          <Item ID="3" rect="-16,208,32,208" linked="2"><Door/></Item>
        """)
        inside, _, _ = generate(scene)
        self.assertFalse(any("room" not in e for e in paths(inside).values()))
        result, _, _ = generate(inside, exterior=True)
        self.assert_connected(result)
        exterior = [e for e in paths(result).values() if "room" not in e]
        self.assertGreater(len(exterior), 4)
        self.assertTrue(all(len(e["links"]) >= 2 for e in exterior))
        _, repeated, _ = generate(result, exterior=True)
        self.assertFalse(repeated.created or repeated.changed or repeated.deleted)

    @unittest.skipUnless((DEFAULT_GAME / "Content/Submarines/Dugong.sub").is_file(), "未找到本机游戏")
    def test_vanilla_network_and_rebuild(self):
        catalog = Catalog(DEFAULT_GAME, regular_paths=[])
        for name in ("Dugong", "Camel", "Winterhalter"):
            with self.subTest(ship=name):
                root = decode((DEFAULT_GAME / "Content/Submarines" / f"{name}.sub").read_bytes())
                original = Scene(root, catalog, embedded=False)
                _, unchanged, _ = generate(original)
                self.assertFalse(unchanged.created or unchanged.changed or unchanged.deleted)
                if name == "Dugong":
                    rect = [-760, 296, 1024, 720]
                    regional, changed, _ = generate(original, rect=rect, spacing=120, rebuild=True)
                    self.assertTrue(changed.deleted)
                    self.assertTrue(
                        all(contains(rect, center(regional.entities[n]["rect"])) for n in changed.created)
                    )
                    self.assert_connected(regional)
                root[:] = [e for e in root if e.tag != "WayPoint" or e.get("spawn", "Path") != "Path"]
                result, _, _ = generate(Scene(root, catalog, embedded=False), exterior=True)
                self.assert_connected(result)
                self.assertTrue(any("ladders" in e["attrs"] for e in paths(result).values()))
                self.assertTrue(any("gap" in e["attrs"] for e in paths(result).values()))
                if name == "Dugong":
                    gun = min(
                        (e for e in result.entities.values() if e["identifier"] == "coilgun"),
                        key=lambda e: e["turret"]["pivot"][1],
                    )
                    x, y = gun["turret"]["pivot"]
                    barrel = catalog.prefabs[gun["key"]]["turret"]["barrel"]
                    radius = max(barrel["src"][2:]) * gun["turret"]["scale"]
                    outside = [center(e["rect"]) for e in paths(result).values() if "room" not in e]
                    self.assertTrue(any(abs(px - x) < 100 and py < y - radius for px, py in outside))
                    bow = next(e["rect"] for e in result.entities.values() if e["identifier"] == "exta_front")
                    self.assertTrue(all(not contains(bow, point) for point in outside))
                    self.assertGreater(max(px for px, _ in outside), bow[0] + bow[2])
                _, repeated, _ = generate(result, exterior=True)
                self.assertFalse(repeated.created or repeated.changed or repeated.deleted)

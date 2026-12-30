import unittest
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from blueprint import DEFAULT_GAME, decode, encode
from catalog import Catalog
from edits import apply
from scene import Scene, center, contains, overlap


def layout(body=""):
    wall = dict(scale=1, resizeX=True, resizeY=True, hasBody=True)
    prefabs = dict(wall=wall, platform=dict(wall, platform=True), trim=dict(wall, hasBody=False))
    catalog = SimpleNamespace(
        prefabs=prefabs,
        definitions={key: ET.Element("Structure") for key in prefabs},
        key=lambda kind, identifier: identifier,
        texts={},
    )
    return Scene(ET.fromstring(f'<Submarine name="布局" type="Player">{body}</Submarine>'), catalog)


def box(extra=""):
    return layout(f"""
        <Structure ID="1" identifier="wall" rect="-8,328,656,16"/>
        <Structure ID="2" identifier="wall" rect="-8,8,656,16"/>
        <Structure ID="3" identifier="wall" rect="-8,328,16,336"/>
        <Structure ID="4" identifier="wall" rect="632,328,16,336"/>
        {extra}
    """)


def generate(scene, target="hulls", **options):
    result = apply(scene.root, scene.catalog, [dict(op="generate", target=target, **options)])
    saved = Scene(decode(encode(scene.root)), scene.catalog, embedded=False)
    return saved, result


def regions(scene):
    return sorted(room["rect"] for room in scene.rooms)


class HullGenerationTests(unittest.TestCase):
    def test_shell_needs_a_closed_collision_boundary(self):
        scene, result = generate(box('<Structure ID="5" identifier="trim" rect="312,320,16,320"/>'))
        self.assertEqual(regions(scene), [[0, 320, 640, 320]])
        self.assertEqual(scene.rooms[0]["attrs"]["Oxygen"], str(640 * 320))
        self.assertEqual(result["generation"]["hulls"], 1)
        for attribute in ("DisableCollision", "IsDisabled"):
            source = box()
            source.root[0].set(attribute, "true")
            scene, result = generate(source)
            self.assertEqual(scene.rooms, [])
            self.assertTrue(result["generation"]["warnings"])

    def test_missing_hull_respects_the_existing_boundary(self):
        manual = '<Hull ID="6" rect="0,320,312,320" RoomName="机房" water="870" Layer="甲板"/>'
        source = box('<Structure ID="5" identifier="wall" rect="312,320,16,320"/>' + manual)
        result, report = generate(source)
        self.assertEqual(regions(result), [[0, 320, 312, 320], [312, 320, 328, 320]])
        self.assertEqual(result.entities[6]["attrs"], ET.fromstring(manual).attrib)
        self.assertEqual(report["changed"], [])
        _, repeat = generate(result)
        self.assertFalse(repeat["created"] or repeat["changed"] or repeat["deleted"])

    def test_equipment_near_a_boundary_cannot_extend_into_a_manual_room(self):
        device = """
            <Item ID="7" rect="128,330,16,16" name="传感器">
              <ConnectionPanel><output name="signal_out"><link w="9" i="0" /></output></ConnectionPanel>
            </Item>
        """
        filled, _ = generate(box(device))
        self.assertTrue(filled.get(7).get("room"))
        manual = '<Hull ID="6" rect="440,474,180,158" RoomName="上层"/>'
        kept, report = generate(box(manual + device))
        self.assertFalse(overlap(*regions(kept)))
        self.assertIn("#7", report["generation"]["warnings"][0])
        self.assertEqual(kept.get(6)["rect"], [440, 474, 180, 158])

    def test_partial_and_excluded_rooms_are_repeatable(self):
        partition = '<Structure ID="5" identifier="wall" rect="312,320,16,320"/>'
        left, right = [0, 320, 320, 320], [320, 320, 320, 320]
        scene, _ = generate(box(partition), rect=[96, 220, 96, 96])
        self.assertEqual(regions(scene), [left])
        scene, report = generate(box(partition), excludeHulls=[left])
        self.assertEqual(regions(scene), [right])
        self.assertEqual(report["generation"]["excludedHulls"], [left])
        scene, report = generate(scene)
        self.assertEqual(regions(scene), [left, right])
        self.assertEqual(report["generation"]["hulls"], 1)

    def test_platform_is_an_internal_opening(self):
        source = box('<Structure ID="5" identifier="platform" rect="0,176,640,24"/>')
        scene, report = generate(source)
        self.assertEqual(regions(scene), [[0, 160, 640, 160], [0, 320, 640, 160]])
        self.assertEqual(report["generation"]["gaps"], 1)
        (gap,) = [e for e in scene.entities.values() if e["kind"] == "Gap"]
        self.assertEqual(gap["rect"], [8, 168, 624, 16])
        self.assertFalse(gap["horizontal"])
        self.assertEqual(set(gap["sides"]), {room["id"] for room in scene.rooms})
        _, repeat = generate(scene)
        self.assertEqual(repeat["created"], [])
        source = box('<Structure ID="5" identifier="platform" rect="0,176,640,24"/>')
        source.root.remove(source.root[1])
        open_sea, _ = generate(source)
        self.assertEqual(open_sea.rooms, [])

    def test_shared_door_and_gap(self):
        door = """
            <Structure ID="5" identifier="wall" rect="312,320,16,112"/>
            <Item ID="6" rect="304,208,32,208" Layer="出入口"><Door/></Item>
        """
        result, report = generate(box(door), target="both")
        self.assertEqual(regions(result), [[0, 320, 320, 320], [320, 320, 320, 320]])
        gap_id = result.entities[6]["gapId"]
        gap = result.entities[gap_id]
        self.assertEqual(report["generation"]["doorLinks"], [[6, gap_id]])
        self.assertEqual(gap["layer"], "出入口")
        self.assertEqual({r["id"] for r in result.rooms}, set(gap["sides"]))
        self.assertEqual(sum(e["attrs"].get("gap") == str(gap_id) for e in result.entities.values()), 1)
        self.assertFalse([i for i in result.issues if i.get("system") in ("hull", "paths")])
        plain, report = generate(box(door), gaps=False)
        self.assertEqual(report["generation"]["gaps"], 0)
        self.assertNotIn("gapId", plain.entities[6])
        source = box(door + '<Gap ID="7" rect="304,208,32,208" horizontal="true"/>')
        linked, report = generate(source)
        self.assertEqual(report["generation"]["gaps"], 0)
        self.assertEqual(linked.entities[6]["gapId"], 7)
        self.assertEqual(report["changed"], [6])

    def test_an_unclaimed_gap_can_only_belong_to_one_door(self):
        source = box("""
            <Structure ID="5" identifier="wall" rect="312,320,16,112"/>
            <Item ID="6" rect="304,208,32,208"><Door/></Item>
            <Item ID="7" rect="304,208,32,208"><Door/></Item>
            <Gap ID="8" rect="304,208,32,208" horizontal="true"/>
        """)
        result, report = generate(source)
        self.assertEqual(result.get(8)["doorIds"], [6])
        self.assertEqual(report["generation"]["doorLinks"], [[6, 8]])
        self.assertNotIn("gapId", result.get(7))

    def test_batch_counts_only_the_final_network(self):
        scene = box('<Hull ID="5" rect="0,320,640,320"/>')
        result = apply(
            scene.root,
            scene.catalog,
            [
                dict(op="generate", target="waypoints", rect=[0, 320, 300, 320]),
                dict(op="generate", target="waypoints", rebuildPaths=True),
            ],
        )
        report = result["generation"]
        self.assertNotIn("rect", report)
        self.assertEqual(report["removedPaths"], 0)
        self.assertEqual(report["waypoints"], len(result["created"]))
        self.assertTrue(all(n in result["created"] for edge in report["addedLinks"] for n in edge))

    def test_l_shaped_compartment(self):
        source = layout("""
            <Structure ID="1" identifier="wall" rect="-8,648,336,16"/>
            <Structure ID="2" identifier="wall" rect="312,648,16,336"/>
            <Structure ID="3" identifier="wall" rect="312,328,336,16"/>
            <Structure ID="4" identifier="wall" rect="632,328,16,336"/>
            <Structure ID="5" identifier="wall" rect="-8,8,656,16"/>
            <Structure ID="6" identifier="wall" rect="-8,648,16,656"/>
        """)
        result, report = generate(source)
        a, b = result.rooms
        self.assertFalse(overlap(a["rect"], b["rect"]))
        self.assertFalse(any(contains(r["rect"], [520, 520]) for r in result.rooms))
        for pos in ([160, 520], [520, 160], [160, 160]):
            self.assertTrue(any(contains(r["rect"], pos) for r in result.rooms))
        self.assertEqual(report["generation"]["gaps"], 1)
        self.assertEqual(a["links"], [b["id"]])
        self.assertEqual(b["links"], [a["id"]])

    def test_half_wall_keeps_the_opening_out_of_the_solid_section(self):
        source = box('<Structure ID="5" identifier="wall" rect="312,320,16,192"/>')
        result, report = generate(source)
        self.assertEqual(report["generation"]["hulls"], 2)
        (gap,) = [e for e in result.entities.values() if e["kind"] == "Gap"]
        self.assertTrue(gap["horizontal"])
        self.assertEqual(gap["rect"], [312, 128, 16, 120])
        self.assertEqual(set(gap["sides"]), {room["id"] for room in result.rooms})
        self.assertFalse(
            any(overlap(gap["rect"], e["rect"]) for e in result.entities.values() if e["kind"] == "Structure")
        )

    def test_wide_u_shaped_room_keeps_seawater_outside(self):
        source = layout("""
            <Structure ID="1" identifier="wall" rect="-8,8,816,16"/>
            <Structure ID="2" identifier="wall" rect="792,608,16,616"/>
            <Structure ID="3" identifier="wall" rect="472,608,336,16"/>
            <Structure ID="4" identifier="wall" rect="472,608,16,296"/>
            <Structure ID="5" identifier="wall" rect="312,328,176,16"/>
            <Structure ID="6" identifier="wall" rect="312,608,16,296"/>
            <Structure ID="7" identifier="wall" rect="-8,608,336,16"/>
            <Structure ID="8" identifier="wall" rect="-8,608,16,616"/>
        """)
        result, report = generate(source)
        self.assertEqual(len(result.rooms), 3)
        self.assertEqual(report["generation"]["gaps"], 2)
        self.assertFalse(any(contains(room, [400, 480]) for room in regions(result)))
        self.assertEqual(sum(r[2] * r[3] for r in regions(result)), 800 * 600 - 160 * 280)

    def test_invalid_options_do_not_mutate(self):
        for opts in (
            {"spacing": 59},
            {"spacing": 201},
            {"target": "unknown"},
            {"gaps": 1},
            {"excludeHulls": "all"},
            {"exterior": True, "rect": [0, 10, 10, 10]},
        ):
            scene = box()
            with self.subTest(options=opts), self.assertRaises(ValueError):
                generate(scene, **{"target": "both", **opts})
            self.assertEqual(len(scene.root), 4)

    @unittest.skipUnless((DEFAULT_GAME / "Content/Submarines/Dugong.sub").is_file(), "未找到本机游戏")
    def test_restore_compartments_and_passages(self):
        catalog = Catalog(DEFAULT_GAME, regular_paths=[])
        for name in ("Dugong", "Orca2", "Remora", "Winterhalter"):
            with self.subTest(ship=name):
                root = decode((DEFAULT_GAME / "Content/Submarines" / f"{name}.sub").read_bytes())
                old = Scene(root, catalog, embedded=False)
                room = max(old.rooms, key=lambda e: e["rect"][2] * e["rect"][3])
                root.remove(old.elements[room["id"]])
                single, report = generate(Scene(root, catalog, embedded=False))
                self.assertEqual(report["generation"]["hulls"], 1)
                self.assertTrue(contains(report["generation"]["rooms"][0]["rect"], center(room["rect"])))
                self.assertFalse(report["changed"] or report["deleted"])
                root[:] = [
                    e
                    for e in root
                    if e.tag != "Hull" and not (e.tag == "WayPoint" and e.get("spawn", "Path") == "Path")
                ]
                result, report = generate(Scene(root, catalog, embedded=False), target="both")
                self.assertGreater(report["generation"]["waypoints"], 0)
                if name == "Dugong":
                    self.assertEqual(len(result.rooms), len(old.rooms))
                    self.assertIn("room", result.get(158))
                    self.assertFalse(report["generation"]["warnings"])
                self.assertFalse(
                    [
                        i
                        for i in result.issues
                        if i.get("system") in ("hull", "paths") or i["code"] == "overlap"
                    ]
                )
                for r in old.rooms:
                    self.assertTrue(any(contains(box, center(r["rect"])) for box in regions(result)))
                for n, e in old.entities.items():
                    if e["kind"] == "Gap":
                        self.assertEqual(e["sides"].count(None), result.get(n)["sides"].count(None))
                _, again = generate(result, target="both")
                self.assertFalse(again["created"] or again["changed"] or again["deleted"])

from collections import defaultdict
from math import floor

import edits
from catalog import _yes
from scene import center, contains, rotated_bounds, union


def _bounds(batch, n):
    e = batch.entities[n]
    rect = edits.effective_rect(e, batch.catalog)
    if e.tag in ("Item", "Structure"):
        angle = edits._number(edits._get(e, "rotation", 0), "Rotation")
        if angle % 180:
            return [round(v, 8) for v in rotated_bounds(rect, angle)]
    return rect


def _targets(batch, op):
    parents = batch._parents()
    doors = {}
    for n, e in batch.entities.items():
        if (gap := edits.linked_gap(e, batch.catalog, batch.entities)) is not None:
            doors[gap] = n
    targets = {}
    for n in batch._selection(op):
        n = doors.get(n, n)
        e = batch.entities[n]
        if n in parents or edits._get(edits._child(e, "wire"), "nodes"):
            continue
        if e.tag not in {"Item", "Structure", "WayPoint", "Hull", "Gap"}:
            raise ValueError(f"无法排列 {e.tag} #{n}")
        targets[n] = _bounds(batch, n)
    if not targets:
        raise ValueError("请选择画布上的部件、舱室或路径点")
    return targets


def _reference(batch, ref, boxes):
    if ref == "selection":
        return union(boxes.values()), None
    if ref in ("first", "last"):
        key = next(iter(boxes)) if ref == "first" else next(reversed(boxes))
    elif ref == "room":
        centers = [center(r) for r in boxes.values()]
        rooms = [
            (n, _bounds(batch, n))
            for n, e in batch.entities.items()
            if e.tag == "Hull" and not _yes(edits._get(e, "IsDisabled"))
        ]
        matches = [n for n, r in rooms if all(contains(r, p) for p in centers)]
        if len(matches) != 1:
            raise ValueError("请选择同一舱室内的部件，或指定参照对象")
        key = matches[0]
    else:
        key = batch._resolve(ref)
    return _bounds(batch, key), key


def _round(value):
    return floor(value + 0.5)


def _distribute(boxes, axis, op):
    basis = op.get("basis", "gaps")
    if basis not in ("gaps", "centers"):
        raise ValueError("basis 应为 gaps 或 centers")
    distance = op.get("spacing")
    if distance is not None:
        distance = edits._integer(distance, "间距")
        if distance < 0:
            raise ValueError("间距不能为负数")
    elif len(boxes) < 3:
        raise ValueError("等距分布需选择至少三个对象，或指定间距")
    sign = 1 if axis == 0 else -1
    rows = sorted(boxes.items(), key=lambda pair: sign * center(pair[1])[axis])
    starts = [sign * r[axis] for _, r in rows]
    sizes = [r[axis + 2] for _, r in rows]
    if basis == "centers":
        starts = [x + w / 2 for x, w in zip(starts, sizes)]
        sizes = [0] * len(rows)
    if distance is None:
        free = starts[-1] - starts[0] - sum(sizes[:-1])
        if free < -1e-6:
            raise ValueError("空间不足以等距排列，请指定间距或拉开两端")
        distance = free / (len(rows) - 1)
    cursor = starts[0]
    for (n, _), start, width in zip(rows, starts, sizes):
        delta = _round((cursor - start) * sign)
        yield n, (0, delta) if axis else (delta, 0)
        cursor += width + distance


def arrange(batch, op):
    mode = op.get("mode")
    boxes = _targets(batch, op)
    if mode in ("distributeX", "distributeY"):
        if len(boxes) < 2:
            raise ValueError("请选择至少两个对象")
        shifts = dict(_distribute(boxes, int(mode == "distributeY"), op))
        key = None
    else:
        ref = op.get("reference", "room" if mode == "center" else "selection")
        target, key = _reference(batch, ref, boxes)
        if mode == "center":
            axis = op.get("axis", "both")
            if axis not in ("x", "y", "both"):
                raise ValueError("axis 应为 x、y 或 both")
            movers = [r for n, r in boxes.items() if n != key]
            if not movers or key is None:
                raise ValueError("居中需要一个选区以外的参照物或舱室")
            x, y = center(union(movers))
            tx, ty = center(target)
            delta = (_round(tx - x) if axis != "y" else 0, _round(ty - y) if axis != "x" else 0)
            shifts = {n: delta for n in boxes if n != key}
        else:
            specs = {
                "left": (0, 0),
                "right": (0, 1),
                "centerX": (0, 0.5),
                "top": (1, 0),
                "bottom": (1, -1),
                "centerY": (1, -0.5),
            }
            if mode not in specs:
                raise ValueError("请选择左、右、顶部、底部、居中或等距排列")
            axis, factor = specs[mode]

            def edge(rect):
                return rect[axis] + factor * rect[axis + 2]

            shifts = {}
            for n, r in boxes.items():
                delta = _round(edge(target) - edge(r))
                shifts[n] = (0, delta) if axis else (delta, 0)
    moves = defaultdict(list)
    for n, delta in shifts.items():
        if any(delta):
            moves[delta].append(n)
    for (dx, dy), ids in moves.items():
        batch.move(dict(ids=ids, dx=dx, dy=dy))
    return dict(mode=mode, reference=key, moved=[n for n, d in shifts.items() if any(d)])


def mirror(batch, op):
    axis = op.get("axis")
    if axis not in ("x", "y"):
        raise ValueError("镜像轴应为 x（竖线）或 y（横线）")
    pos = edits._number(op["position"], "镜像轴坐标")
    if pos * 2 != int(pos * 2):
        raise ValueError("镜像轴坐标应为 0.5 像素的整数倍")
    line = int(pos * 2)
    selected = batch._selection(op)
    parents = batch._parents()
    targets = [n for n in selected if n not in parents]
    if not targets:
        raise ValueError("请选择画布上的对象进行镜像复制")
    objects, roots, external = batch._copy_group(targets, clipboard=True)
    offset = len(batch.created)
    result = batch._clone_group(objects, roots, 0, 0)
    copies = dict(zip(objects, batch.created[offset:]))
    fixed = []
    for original, n in copies.items():
        e = batch.entities[n]
        if e.tag not in ("Item", "Structure", "Hull", "Gap", "WayPoint"):
            raise ValueError(f"无法镜像 {e.tag} #{original}")
        x, y, w, h = edits.effective_rect(e, batch.catalog)
        wire = edits._child(e, "wire")
        nodes = edits._nodes(wire)
        if axis == "x":
            edits._translate(e, line - 2 * x - w, 0)
        else:
            edits._translate(e, 0, line - 2 * y + h)
        if nodes:
            edits._write_nodes(wire, [[line - u, v] if axis == "x" else [u, line - v] for u, v in nodes])
        if e.tag not in ("Item", "Structure") or original in parents or nodes:
            continue
        definition = edits._definition(e, batch.catalog)
        if e.tag == "Item" and not _yes(edits._get(definition, "canflip" + axis, "true")):
            fixed.append(n)
            continue
        attr = "Flipped" + axis.upper()
        attrs = {attr: not _yes(edits._get(e, attr))}
        if (
            e.tag == "Item"
            and edits._child(definition, "turret") is None
            and _yes(edits._get(definition, "allowrotatingineditor", "true"))
        ):
            rotation = edits._number(edits._get(e, "rotation", 0), "Rotation")
            if rotation:
                attrs["Rotation"] = -rotation
        batch.set(dict(id=n, attrs=attrs), move_dependents=False)
    return result, dict(
        mode="mirror", axis=axis, position=pos, copies=copies, externalWires=external, fixedOrientation=fixed
    )

import { doorOpening, flag, scaleOf, storedRect, turretPose } from './art.js'
import { componentAttrs } from './game-ui.js'
import { addBox, wallSegments } from './light-shadows.js'
import { clamp, rotate } from './math.js'

const rad = Math.PI / 180
const clearance = 320
const precision = 0.25
const round = (n) => (Math.abs(n) < 0.005 ? 0 : +n.toFixed(2))
const wrap = (n) => ((n % 360) + 360) % 360
const list = (value = '') =>
  value
    .toLowerCase()
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
const subType = (view) => {
  const kind = (view.scene.meta?.type || view.scene.kind || 'Player').toLowerCase()
  return kind === 'shuttle' ? 'player' : kind
}

function hardpoint(p) {
  if (!p?.turret) return false
  const swap = p.turret.swap
  return (
    list(p.tags).includes('hardpoint') ||
    (swap && !swap.canBuy && !swap.uninstall && !p.turret.barrel && !p.turret.spinning?.length && !p.turret.charge?.length)
  )
}

export function isWeaponTurret(e, p) {
  if (!e || e.disabled || e.parent || e.wire || e.kind !== 'Item' || !p?.turret) return false
  const tags = list(p.tags)
  if (hardpoint(p) || tags.includes('searchlight') || tags.includes('depthchargelauncher')) return false
  return (
    tags.includes('turret') ||
    p.turret.swap?.trigger ||
    e.pins?.some((pin) => pin.name === 'trigger_in') ||
    p.turret.launchWithoutProjectile ||
    !tags.length
  )
}

function entitiesFor(view) {
  const base = view.transformed?.entities ?? view.scene.entities
  return view.preview ? base.map((e) => (e.id === view.preview.id ? view.preview : e)) : base
}

export function mountChoices(view) {
  const type = subType(view)
  const mounts = entitiesFor(view).filter(
    (e) => e.kind === 'Item' && !e.parent && !e.disabled && !e.hidden && hardpoint(view.prefabs[e.key])
  )
  if (!mounts.length) return []
  const candidates = Object.entries(view.prefabs).filter(([, p]) => p.turret?.swap && isWeaponTurret(p, p))
  const result = []
  for (const e of mounts) {
    const p = view.prefabs[e.key]
    const group = p.turret.swap?.group
    const attrs = Object.fromEntries(Object.entries(e.attrs).map(([k, v]) => [k.toLowerCase(), v]))
    const allowed =
      attrs.allowswapping ??
      (type !== 'player' || list(p.tags).includes('turret') || list(attrs.tags).includes('turret'))
    if (!group || !flag(allowed) || flag(attrs.noninteractable) || flag(attrs.nonplayerteaminteractable))
      continue
    const owned = new Set(list(attrs.availableswaps))
    const choices = []
    for (const [key, weapon] of candidates) {
      const swap = weapon.turret.swap
      const available = owned.has(weapon.identifier)
      if (swap.group !== group || swap.blockedTypes.includes(type) || (!available && !swap.canBuy)) continue
      choices.push({
        key,
        name: weapon.name,
        package: weapon.package,
        requiredFactions: available ? [] : [...swap.requiredFactions],
        factionNames: available ? [] : [...swap.factionNames],
      })
    }
    if (choices.length) {
      const size = group === 'basicturret' ? 'small' : group === 'largeturret' ? 'large' : 'custom'
      result.push({ id: e.id, key: e.key, name: e.name, rect: e.rect.slice(), size, group, choices })
    }
  }
  return result
}

function fittedGun(view, e, key) {
  const p = view.prefabs[e.key],
    replacement = view.prefabs[key],
    t = replacement.turret
  const original = p.turret.swap,
    swap = t.swap
  const base = swap.allowRotation ? (e.turret?.baseRotation ?? p.turret.baseRotation) : 0
  const oldScale = Number(e.attrs.Scale ?? e.attrs.scale ?? scaleOf(e, p))
  const scale = clamp(
    (replacement.scale * oldScale) / p.scale,
    replacement.minScale ?? 0.01,
    replacement.maxScale ?? 10
  )
  const relative = scale / replacement.scale
  const [x, y, w, h] = storedRect(e)
  const width = replacement.width,
    height = replacement.height
  const offset = (spec, scale) =>
    rotate((spec.origin[0] - spec.size[0] / 2) * scale, (spec.origin[1] - spec.size[1] / 2) * scale, base * rad)
  const [oldX, oldY] = offset(original, oldScale)
  const [newX, newY] = offset(swap, scale)
  const rect = [
    x - Math.trunc(Math.fround(x + Math.trunc(width / 2) + newX) - Math.fround(x + Math.trunc(w / 2) + oldX)),
    y - Math.trunc(Math.fround(y - Math.trunc(height / 2) - newY) - Math.fround(y - Math.trunc(h / 2) - oldY)),
    replacement.resizeX ? width : Math.max(1, Math.trunc(width * relative)),
    replacement.resizeY ? height : Math.max(1, Math.trunc(height * relative)),
  ]
  const limits = e.turret?.limits ?? p.turret.rotationLimits
  const attrs = swap.overrides[subType(view)] ?? {}
  const barrelPos = attrs.barrelpos ? attrs.barrelpos.split(',').map(Number) : t.barrelPos.slice()
  if (flag(e.attrs.flippedx ?? e.attrs.FlippedX) && !(limits[0] === 0 && limits[1] === 360)) {
    barrelPos[0] = width / replacement.scale - barrelPos[0]
  }
  const replacementEntity = {
    ...e,
    key,
    identifier: replacement.identifier,
    name: replacement.name,
    rect,
    attrs: { ...e.attrs, Scale: scale, Rotation: base, rect: rect.join(',') },
    components: [{ name: 'Turret', attrs }],
    turret: { scale, limits, barrelPos, baseRotation: base },
  }
  const result = gun(replacementEntity, replacement)
  result.preview = replacementEntity
  return result
}

function gun(e, p) {
  const t = p.turret
  const pose = turretPose(e, p)
  const scale = scaleOf(e, p)
  const attrs = e.components ? componentAttrs(e, 'turret') : {}
  let [start, end] = pose.limits
  if (end < start) end += Math.ceil((start - end) / 360) * 360
  end = Math.min(end, start + 360)
  const range = Math.max(0, t.aiRange ?? 3500)
  const pivot = [pose.x, pose.y]
  let origin = pivot
  let forward = 0,
    sides = [0]
  if (t.fixedFiringPos) {
    const [x, y, w, h] = e.rect
    const a = Math.trunc(w / 2),
      b = Math.trunc(h / 2)
    const base = e.turret?.baseRotation ?? t.baseRotation ?? 0
    const fx = flag(e.attrs.flippedx ?? e.attrs.FlippedX)
    const px = fx ? w / scale - (e.turret?.barrelPos || t.barrelPos)[0] : t.fixedFiringPos[0]
    const [u, v] = rotate(px * scale - a, t.fixedFiringPos[1] * scale - b, base * rad)
    origin = [x + a + u, -y + b + v]
    start = end = base - 90
  } else {
    const [x, y] = attrs.firingoffset?.split(',').map(Number) ?? t.firingOffset ?? [0, 0]
    forward = -y * scale
    sides = [x * scale]
    if (x && flag(attrs.alternatingfiringoffset ?? t.alternatingFiringOffset)) sides.push(-x * scale)
  }
  return { id: e.id, name: e.name, pivot, origin, start, end, range, forward, sides }
}

function collider(box, scope, dx, dy) {
  const points = box.corners.map((pt) => [pt.x + dx, -pt.y - dy])
  const [[x, y], [u, v], [a, b]] = points
  const width = Math.hypot(u - x, v - y)
  const height = Math.hypot(a - u, b - v)
  return {
    id: scope < 0 ? box.id : `${scope}:${box.id}`,
    x: (x + a) / 2,
    y: (y + b) / 2,
    w: width / 2,
    h: height / 2,
    c: (u - x) / width,
    s: (v - y) / width,
    radius: Math.hypot(width, height) / 2,
    points,
  }
}

function obstacles(view, entities) {
  const solids = [],
    shell = []
  function collect(entities, scope = -1, dx = 0, dy = 0) {
    for (const e of entities) {
      if (e.disabled || e.parent) continue
      const p = view.prefabs[e.key]
      const [x, y, w, h] = e.rect
      const boxes = []
      if (e.kind === 'Hull') {
        addBox(boxes, e.id, x + w / 2, y - h / 2, w, h)
      } else if (
        e.kind === 'Structure' &&
        p?.hasBody &&
        !p.platform &&
        (p.stairDirection ?? 'none') === 'none'
      ) {
        boxes.push(...wallSegments(e, p))
      } else if (e.kind === 'Item' && p?.door && !doorOpening(e, p.door)) {
        const a = e.attrs
        if (Number(a.conditionpercentage ?? a.ConditionPercentage ?? a.condition ?? a.Condition ?? 100) <= 0)
          continue
        const src = p.door.sprite?.src
        const scale = scaleOf(e, p)
        addBox(
          boxes,
          e.id,
          x + Math.trunc(w / 2),
          y - Math.trunc(h / 2),
          src ? Math.trunc(src[2] * scale) : w,
          src ? Math.trunc(src[3] * scale) : h
        )
      } else continue
      for (const box of boxes) {
        const body = collider(box, scope, dx, dy)
        if (e.kind !== 'Hull') solids.push(body)
        shell.push(body.points)
      }
    }
  }
  collect(entities)
  for (const ship of view.children ?? []) collect(ship.entities, ship.scope, ...ship.pos)
  return { solids, shell }
}

function hitDistance(b, x, y, c, s) {
  const dx = b.x - x,
    dy = b.y - y
  if (Math.abs(dx * s - dy * c) > b.radius + 1e-7) return Infinity
  const u = dx * b.c + dy * b.s,
    v = dy * b.c - dx * b.s
  const a = c * b.c + s * b.s,
    d = s * b.c - c * b.s
  let enter = 0,
    exit = Infinity
  if (Math.abs(a) < 1e-9) {
    if (Math.abs(u) > b.w) return Infinity
  } else {
    const mid = u / a,
      extent = b.w / Math.abs(a)
    enter = Math.max(enter, mid - extent)
    exit = mid + extent
  }
  if (Math.abs(d) < 1e-9) {
    if (Math.abs(v) > b.h) return Infinity
  } else {
    const mid = v / d,
      extent = b.h / Math.abs(d)
    enter = Math.max(enter, mid - extent)
    exit = Math.min(exit, mid + extent)
  }
  return enter <= exit + 1e-7 ? enter : Infinity
}

function ray(weapon, side, angle, wall) {
  const c = Math.cos(angle * rad),
    s = Math.sin(angle * rad)
  const x = weapon.origin[0] + weapon.forward * c - side * s
  const y = weapon.origin[1] + weapon.forward * s + side * c
  let distance = weapon.range
  if (wall === undefined) {
    wall = null
    for (const box of weapon.boxes) {
      const d = hitDistance(box, x, y, c, s)
      if (d < distance) {
        distance = d
        wall = box
      }
    }
  } else if (wall) {
    distance = Math.min(distance, hitDistance(wall, x, y, c, s))
  }
  return { x, y, c, s, distance, wall }
}

function splitAngles(weapon) {
  const {
    start,
    end,
    origin: [x, y],
    sides,
    forward,
    range,
  } = weapon
  if (start === end) return [start, end]
  const steps = Math.ceil((end - start) / 0.75)
  const cuts = Array.from({ length: steps + 1 }, (_, i) => start + ((end - start) * i) / steps)
  function add(a) {
    const angle = wrap(a / rad - start) + start
    if (angle > start && angle < end) cuts.push(angle)
  }
  for (const side of sides) {
    for (const box of weapon.boxes) {
      const centerDistance = Math.hypot(box.x - x, box.y - y)
      const points = box.points
      for (let i = 0; i < 4; i++) {
        const [ax, ay] = points[i],
          [bx, by] = points[(i + 1) % 4]
        const u = ax - x,
          v = ay - y
        const len = Math.hypot(u, v)
        if (len > Math.abs(side)) {
          const angle = Math.atan2(v, u),
            delta = Math.asin(side / len)
          add(angle - delta)
          if (forward < 0) add(angle + delta + Math.PI)
        }
        for (const depth of [forward, forward + range]) {
          const radius = Math.hypot(depth, side)
          if (!radius || Math.abs(centerDistance - radius) > box.radius) continue
          const dx = bx - ax,
            dy = by - ay
          const sq = dx * dx + dy * dy
          const peak = -(u * dx + v * dy) / sq
          const delta = peak * peak + (radius * radius - u * u - v * v) / sq
          if (delta < 0) continue
          const extent = Math.sqrt(delta)
          for (const t of [peak - extent, peak + extent]) {
            if (t > 0 && t < 1) add(Math.atan2(v + t * dy, u + t * dx) - Math.atan2(side, depth))
          }
        }
      }
    }
  }
  cuts.sort((a, b) => a - b)
  return cuts.filter((a, i) => !i || a - cuts[i - 1] > 1e-7)
}

function markHit(list, from, to, shot) {
  const by = shot.wall.id
  const last = list.at(-1)
  if (last && last.to === from && last.by === by) {
    last.to = to
    last.distance = Math.min(last.distance, shot.distance)
  } else list.push({ from, to, by, distance: shot.distance })
}

function sweep(weapon, solids) {
  const { id, name, start, end, range, pivot, origin, sides, forward } = weapon
  weapon.boxes = solids.filter(
    (box) =>
      Math.hypot(box.x - origin[0], box.y - origin[1]) <= range + box.radius + Math.hypot(forward, sides[0])
  )
  const clear = [],
    blocked = [],
    partial = []
  const traces = sides.map(() => [])
  let clearDegrees = 0
  const cuts = splitAngles(weapon)
  for (let i = 1; i < cuts.length; i++) {
    const a = cuts[i - 1],
      b = cuts[i],
      middle = (a + b) / 2
    let nearest,
      allBlocked = true
    sides.forEach((side, index) => {
      const shot = ray(weapon, side, middle)
      const line = traces[index]
      if (shot.wall) {
        if (!nearest || shot.distance < nearest.distance) nearest = shot
      } else allBlocked = false
      const last = line.at(-1)
      if (!last || shot.wall !== last.wall) line.push(ray(weapon, side, a, shot.wall))
      line.push(ray(weapon, side, b, shot.wall))
    })
    if (allBlocked) {
      markHit(blocked, a, b, nearest)
    } else {
      if (nearest) markHit(partial, a, b, nearest)
      clearDegrees += b - a
      const last = clear.at(-1)
      if (last && last[1] === a) last[1] = b
      else clear.push([a, b])
    }
  }
  weapon.traces = traces
  const muzzles = sides.map((side) => {
    const shot = ray(weapon, side, (start + end) / 2, null)
    return [round(shot.x), round(-shot.y)]
  })
  const hits = (list) =>
    list.map(({ from, to, by, distance }) => ({
      from: round(from),
      to: round(to),
      by,
      distance: round(distance),
    }))
  return {
    id,
    name,
    ...(weapon.preview
      ? {
          hypothetical: true,
          mountId: id,
          key: weapon.preview.key,
          rect: weapon.preview.rect,
          scale: weapon.preview.turret.scale,
          baseRotation: weapon.preview.turret.baseRotation,
        }
      : {}),
    pivot: [round(pivot[0]), round(-pivot[1])],
    limits: [start, end],
    muzzles,
    range,
    ...(start === end ? { fixed: true } : {}),
    clear: clear.map((pair) => pair.map(round)),
    clearDegrees: round(clearDegrees),
    blocked: hits(blocked),
    ...(partial.length ? { partial: hits(partial) } : {}),
  }
}

function reaches(weapon, x, y, detail) {
  const { id, origin, start, end, range, forward, sides, boxes } = weapon
  const dx = x - origin[0],
    dy = y - origin[1]
  const depthSquared = dx * dx + dy * dy - sides[0] * sides[0]
  const depth = Math.sqrt(Math.max(0, depthSquared)),
    distance = depth - forward
  if (depthSquared < 0 || distance < 0 || distance > range) {
    detail?.outOfRange.push(id)
    return false
  }
  const bearing = Math.atan2(dy, dx)
  let blocked
  for (const side of sides) {
    const angle = bearing - Math.atan2(side, depth)
    if (wrap(angle / rad - start) > end - start) continue
    const c = Math.cos(angle),
      s = Math.sin(angle)
    const u = x - distance * c,
      v = y - distance * s
    if (!boxes.some((b) => hitDistance(b, u, v, c, s) < distance)) return true
    if (detail) blocked = ray(weapon, side, angle / rad).wall
  }
  if (blocked) detail.blocked.push({ id, by: blocked.id })
  else detail?.outsideArc.push(id)
  return false
}

function perimeter(shell, weapons, anchors) {
  const vertices = shell.length ? shell.flat() : anchors
  let left = Infinity,
    right = -Infinity,
    top = Infinity,
    bottom = -Infinity
  for (const [x, y] of vertices) {
    left = Math.min(left, x)
    right = Math.max(right, x)
    top = Math.min(top, y)
    bottom = Math.max(bottom, y)
  }
  const x = (left + right) / 2,
    y = (top + bottom) / 2
  const planes = []
  for (let i = 0; i < 144; i++) {
    const c = Math.cos(i * 2.5 * rad),
      s = Math.sin(i * 2.5 * rad)
    let d = 0
    for (const p of vertices) d = Math.max(d, (p[0] - x) * c + (p[1] - y) * s)
    planes.push([c, s, d + clearance])
  }
  function sample(angle) {
    const c = Math.cos(angle * rad),
      s = Math.sin(angle * rad)
    let d = Infinity
    for (const [u, v, limit] of planes) {
      const dot = u * c + v * s
      if (dot > 0) d = Math.min(d, limit / dot)
    }
    return [x + d * c, y + d * s]
  }
  const ring = [],
    totals = [0, 0, 0]
  let previous = sample(0)
  for (let i = 1; i <= 360 / precision; i++) {
    const next = sample(i * precision)
    const px = (previous[0] + next[0]) / 2,
      py = (previous[1] + next[1]) / 2
    let count = 0
    for (const weapon of weapons) {
      if (weapon.start === weapon.end || !reaches(weapon, px, py)) continue
      count++
      if (count === 2) break
    }
    totals[count] += Math.hypot(next[0] - previous[0], next[1] - previous[1])
    const last = ring.at(-1)
    if (last?.count === count) {
      last.to = i * precision
      last.points.push(next)
    } else ring.push({ from: (i - 1) * precision, to: i * precision, count, points: [previous, next] })
    previous = next
  }
  if (ring.length > 1 && ring[0].count === ring.at(-1).count) {
    const first = ring.shift(),
      last = ring.at(-1)
    last.to = first.to + 360
    last.points.push(...first.points.slice(1))
  }
  const angles = (n) => ring.filter((a) => a.count === n).map((a) => [a.from, a.to])
  const length = totals[0] + totals[1] + totals[2]
  const blindPercent = round((totals[0] * 100) / length)
  const blindSpots = ring
    .filter((a) => !a.count)
    .map(({ points }) => {
      const i = Math.floor(points.length / 2)
      const px = (points[i - 1][0] + points[i][0]) / 2,
        py = (points[i - 1][1] + points[i][1]) / 2
      const detail = { point: [round(px), round(-py)], blocked: [], outsideArc: [], outOfRange: [] }
      for (const weapon of weapons) reaches(weapon, px, py, detail)
      return detail
    })
  const report = {
    origin: [round(x), round(-y)],
    clearance,
    sampleDegrees: precision,
    blind: angles(0),
    blindSpots,
    overlap: angles(2),
    blindPercent,
    overlapPercent: round((totals[2] * 100) / length),
    coveredPercent: round(100 - blindPercent),
  }
  const pad = clearance + 80
  const bounds = [left - pad, -top + pad, right - left + pad * 2, bottom - top + pad * 2]
  return { ring, report, bounds }
}

export function firingGeometry(view, ids, hypothetical = {}) {
  if (!hypothetical || typeof hypothetical !== 'object' || Array.isArray(hypothetical))
    throw Error('试装需要指定炮座编号和武器标识符')
  const entities = entitiesFor(view)
  const selected = ids == null ? null : new Set(ids)
  const mounts = mountChoices(view)
  const guns = entities.filter((e) => isWeaponTurret(e, view.prefabs[e.key]))
  const onlyMounts = selected?.size && [...selected].every((id) => mounts.some((m) => m.id === id))
  const weapons = guns
    .filter((e) => !selected?.size || onlyMounts || selected.has(e.id))
    .map((e) => gun(e, view.prefabs[e.key]))
  for (const [id, key] of Object.entries(hypothetical)) {
    const mount = mounts.find((m) => String(m.id) === id)
    if (!mount) throw Error('未找到可用的炮座 #' + id)
    if (!mount.choices.some((c) => c.key === key)) throw Error('炮座 #' + id + ' 无法安装 ' + key)
    weapons.push(
      fittedGun(
        view,
        entities.find((e) => e.id === mount.id),
        key
      )
    )
  }
  if (!weapons.length && (!mounts.length || (selected?.size && !onlyMounts))) return null
  const { solids, shell } = obstacles(view, entities)
  const turrets = weapons.map((w) => sweep(w, solids))
  const anchors = [...guns, ...mounts].map(({ rect: [x, y, w, h] }) => [x + w / 2, -y + h / 2])
  const { ring, report, bounds } = perimeter(shell, weapons, anchors)
  report.turrets = turrets
  if (Object.keys(hypothetical).length) report.hypothetical = { ...hypothetical }
  return { weapons, shell, ring, report, bounds, mounts }
}

import { doorOpening, flag, scaleOf } from './art.js'
import { wallBox } from './structure-geometry.js'

const SECTION_SIZE = 96

export function addBox(boxes, id, x, y, w, h, angle = 0) {
  if (w <= 0 || h <= 0) return
  const cos = Math.cos(angle)
  const sin = Math.sin(angle)
  const dx = (Math.abs(cos) * w + Math.abs(sin) * h) / 2
  const dy = (Math.abs(sin) * w + Math.abs(cos) * h) / 2
  const corner = (u, v) => ({ x: x + u * cos - v * sin, y: y + u * sin + v * cos })
  boxes.push({
    id,
    left: x - dx,
    right: x + dx,
    bottom: y - dy,
    top: y + dy,
    corners: [corner(-w / 2, h / 2), corner(w / 2, h / 2), corner(w / 2, -h / 2), corner(-w / 2, -h / 2)],
  })
}

export function wallSegments(e, p) {
  const a = e.attrs
  const maxHealth = Number(a.MaxHealth ?? a.maxhealth ?? p.maxHealth)
  if (e.disabled || !p.hasBody || flag(a.DisableCollision ?? a.disablecollision) || maxHealth <= 0) return []
  const boxes = []
  const { x: cx, y: cy, w: bw, h: bh, angle, fx, fy } = wallBox(e, p)
  const horizontal = p.isHorizontal ?? (p.resizeX !== p.resizeY ? p.resizeX : bw > bh)
  const length = e.rect[horizontal ? 2 : 3]
  const count = Math.ceil(length / SECTION_SIZE)
  const offset = (horizontal ? fx : fy) ? count * SECTION_SIZE - length : 0
  const holes = []
  for (const { name, attrs } of e.components || []) {
    if (name.toLowerCase() !== 'section') continue
    const i = Number(attrs.i ?? attrs.I)
    if (i >= 0 && i < count && Number(attrs.damage ?? attrs.Damage) >= maxHealth) holes.push(i)
  }
  function span(start, end) {
    if (start >= end) return
    const fraction = (end - start) / length
    const delta = ((start + end) / length - 1) / 2
    const u = horizontal ? delta * bw : 0
    const v = horizontal ? 0 : -delta * bh
    addBox(
      boxes,
      e.id,
      cx + u * Math.cos(angle) - v * Math.sin(angle),
      cy + u * Math.sin(angle) + v * Math.cos(angle),
      horizontal ? bw * fraction : bw,
      horizontal ? bh : bh * fraction,
      angle
    )
  }
  let start = 0
  for (const i of holes.sort((a, b) => a - b)) {
    span(start, i * SECTION_SIZE - offset)
    start = (i + 1) * SECTION_SIZE - offset
  }
  span(start, length)
  return boxes
}

function door(boxes, e, p, scale, fx, fy, byId) {
  const d = p.door
  const a = e.attrs
  const open = doorOpening(e, d)
  if (!d.sprite || open >= 1) return
  if (Number(a.conditionpercentage ?? a.ConditionPercentage ?? a.condition ?? a.Condition ?? 100) <= 0) return

  const [x, y, w, h] = e.rect
  const width = Math.trunc(d.sprite.src[2] * scale)
  const height = Math.trunc(d.sprite.src[3] * scale)
  const gap = d.autoOrientGap && e.links.map((id) => byId[id]).find((other) => other?.kind === 'Gap')
  const horizontal = gap ? !flag(gap.attrs.horizontal) : d.horizontal
  const length = horizontal ? width : height
  const offset = Math.trunc(length * open)
  const visible = Math.trunc(length * (1 - open))
  const [sx, sy] = d.shadowScale
  const [wx, wy, ww, wh] = d.window
  function span(start, end) {
    start = Math.max(0, start - offset)
    end = Math.min(visible, end - offset)
    if (end <= start) return
    const mid = start + Math.trunc((end - start) / 2) - Math.trunc(length / 2)
    const cx = x + Math.trunc(w / 2) + (horizontal ? mid * (fx ? -1 : 1) : 0)
    const cy = y - Math.trunc(h / 2) + (horizontal ? 0 : mid * (fy ? 1 : -1))
    addBox(
      boxes,
      e.id,
      cx,
      cy,
      Math.trunc(sx * (horizontal ? end - start : width)),
      Math.trunc(sy * (horizontal ? height : end - start))
    )
  }
  if (ww > 0 && wh > 0) {
    span(0, Math.trunc((horizontal ? wx : -wy) * scale))
    span(Math.trunc((horizontal ? wx + ww : wh - wy) * scale), length)
  } else span(0, length)
}

export function shadowGeometry(entities, prefabs, byId) {
  const boxes = []
  for (const e of entities) {
    if (e.disabled || e.parent || (e.kind !== 'Structure' && e.kind !== 'Item')) continue
    const p = prefabs[e.key]
    if (!p || (e.kind === 'Item' && !p.door)) continue
    if (e.kind === 'Structure') {
      if (flag(e.attrs.CastShadow ?? e.attrs.castshadow ?? p.castShadow)) boxes.push(...wallSegments(e, p))
    } else {
      const fx = p.canFlipX !== false && flag(e.attrs.flippedx ?? e.attrs.FlippedX)
      const fy = p.canFlipY !== false && flag(e.attrs.flippedy ?? e.attrs.FlippedY)
      door(boxes, e, p, scaleOf(e, p), fx, fy, byId)
    }
  }
  return { boxes, paths: new Map() }
}

function depth(line, ray) {
  return line.tangent ? Infinity : line.x * ray.x + line.y * ray.y
}

function visibility(boxes, x, y, r, ownerId) {
  const events = []
  const active = new Set()

  function edge(ax, ay, bx, by) {
    const dx = bx - ax,
      dy = by - ay
    const det = ax * by - ay * bx
    const tolerance = 1e-6 * (Math.abs(dx) + Math.abs(dy))
    const tangent = Math.abs(det) < tolerance && ax * bx + ay * by <= tolerance
    if (tangent) {
      const atStart = Math.hypot(ax, ay) < 1e-6
      const atEnd = Math.hypot(bx, by) < 1e-6
      ax = atStart ? dy : -dx
      ay = atStart ? -dx : -dy
      bx = atEnd ? dy : dx
      by = atEnd ? -dx : dy
    } else if (det <= 0) return
    const line = tangent ? { tangent } : { x: dy / det, y: -dx / det }
    const start = Math.atan2(ay, ax)
    const end = Math.atan2(by, bx)
    events.push(
      { angle: start, x: ax, y: ay, line, start: true },
      { angle: end, x: bx, y: by, line, start: false }
    )
    if (start > end) active.add(line)
  }

  for (const box of boxes) {
    if (box.id === ownerId || x + r < box.left || x - r > box.right || y + r < box.bottom || y - r > box.top)
      continue
    const corners = box.corners
    for (let i = 0; i < 4; i++) {
      const a = corners[i],
        b = corners[(i + 1) % 4]
      edge(a.x - x, a.y - y, b.x - x, b.y - y)
    }
  }
  if (!events.length) return null
  edge(-r, -r, r, -r)
  edge(r, -r, r, r)
  edge(r, r, -r, r)
  edge(-r, r, -r, -r)
  events.sort((a, b) => a.angle - b.angle)

  const path = new Path2D()
  function nearest(ray) {
    let best,
      score = 0
    for (const line of active) {
      const d = depth(line, ray)
      if (d > score) {
        best = line
        score = d
      }
    }
    return best
  }
  function append(ray, line) {
    const d = depth(line, ray)
    path.lineTo(x + ray.x / d, y + ray.y / d)
  }
  let lastRay, lastLine
  function vertex(ray, line) {
    if (line !== lastLine) {
      if (lastLine) append(lastRay, lastLine)
      append(ray, line)
      lastLine = line
    }
    lastRay = ray
  }
  function crossings(a, b, left, right) {
    if (left === right) return
    const da = depth(left, a) - depth(right, a)
    const db = depth(right, b) - depth(left, b)
    if (da <= 0 || db <= 0) return
    const t = da / (da + db)
    const mid = { x: a.x + t * (b.x - a.x), y: a.y + t * (b.y - a.y) }
    const front = nearest(mid)
    if (front !== left && front !== right && depth(front, mid) > depth(left, mid) * (1 + 1e-9)) {
      crossings(a, mid, left, front)
      crossings(mid, b, front, right)
    } else vertex(mid, left)
  }

  for (let i = 0; i < events.length; i++) {
    const a = events[i],
      b = events[(i + 1) % events.length]
    if (a.start) active.add(a.line)
    else active.delete(a.line)
    if (a.angle === b.angle) continue
    const left = nearest(a),
      right = nearest(b)
    vertex(a, left)
    crossings(a, b, left, right)
    vertex(b, right)
  }
  append(lastRay, lastLine)
  path.closePath()
  return path
}

export function lightPath(geometry, x, y, range, ownerId) {
  if (!geometry.boxes.length || range <= 0) return null
  const key = [ownerId, x, y, range].join('/')
  const paths = geometry.paths
  if (!paths.has(key)) paths.set(key, visibility(geometry.boxes, x, y, range, ownerId))
  return paths.get(key)
}

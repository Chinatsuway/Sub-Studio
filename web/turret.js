import { turretPose } from './art.js'
import { clamp } from './math.js'

const rad = Math.PI / 180
const ink = '#07191b'
const mint = '#71edbd'
const yellow = '#ffcc00'
const round = (n) => +n.toFixed(6)
const label = (n) => +n.toFixed(1) + '°'
const polar = ([x, y], angle, r) => [x + Math.cos(angle * rad) * r, y + Math.sin(angle * rad) * r]
export const angleAt = ([x, y], [px, py]) => Math.atan2(py - y, px - x) / rad
export const angleDelta = (from, to) => ((((to - from + 540) % 360) + 360) % 360) - 180

export function arcFor(view, e) {
  const pose = turretPose(e, view.prefabs[e.key])
  if (!pose) return null
  const [min, max] = pose.limits
  const center = (min + max) / 2
  const span = clamp(max - min, 0, 360)
  const pivot = [pose.x, -pose.y]
  const origin = view.screen(...pivot)
  const [x, y] = origin
  const { w, h } = view
  if (x < 0 || y < 0 || x > w || y > h) return null
  const bottom = view.guide ? 70 : 16
  const space = Math.min(x - 25, y - 27, w - x - 8, h - y - bottom)
  const radius = Math.max(68, Math.min(300, Math.min(w, h) * 0.37, Math.max(105, space - 32)))
  const fixed = span < 1e-5
  const full = span >= 360 - 1e-5
  const start = min,
    end = max
  const edge = (a) => {
    const [dx, dy] = polar([0, 0], a, 1)
    const side = dx > 0 ? w - x - 15 : x - 33
    const top = dy > 0 ? h - y - bottom : y - 34
    return Math.max(24, Math.min(radius, side / Math.abs(dx || 1e-8), top / Math.abs(dy || 1e-8)))
  }
  const limitPoint = (p) => [clamp(p[0], 33, w - 14), clamp(p[1], 34, h - bottom)]
  const handles = {
    min: limitPoint(polar(origin, start, edge(start))),
    max: limitPoint(polar(origin, end, edge(end))),
    center: limitPoint(polar(origin, center, edge(center))),
  }
  const near = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) < 27
  if (near(handles.min, handles.max)) {
    const sign = span > 180 ? 1 : -1
    handles.min = limitPoint(polar(handles.min, start + 90, sign * 15))
    handles.max = limitPoint(polar(handles.max, end + 90, -sign * 15))
  }
  if (near(handles.min, handles.center) || near(handles.max, handles.center))
    handles.center = limitPoint(polar(origin, center, Math.max(18, edge(center) - 35)))
  const occupied = [origin, ...view.handles(e).map((h) => h.pt)]
  for (const part of ['min', 'max', 'center']) {
    const pt = handles[part]
    const clear = (p) => occupied.every((other) => !near(other, p))
    if (!clear(pt)) {
      const slots = [30, 46, 66, 90].flatMap((r) =>
        Array.from({ length: 16 }, (_, i) => limitPoint(polar(pt, i * 22.5, r)))
      )
      handles[part] = slots.find(clear) ?? pt
    }
    occupied.push(handles[part])
  }
  return {
    id: e.id,
    limits: [min, max],
    center,
    span,
    pivot,
    handles,
    origin,
    radius,
    start,
    end,
    fixed,
    full,
  }
}

export function arcHandles(arc) {
  if (!arc) return []
  return Object.entries(arc.handles).map(([part, pt]) => ({
    key: 'arc-' + part,
    part,
    pt,
    cursor: 'grab',
    arc,
    title: { min: '调整射界起角', max: '调整射界止角', center: '整体转动射界' }[part],
  }))
}

export function arcInfo(arc, dx = 0, dy = 0) {
  if (!arc) return null
  const { id, limits, center, span, pivot, handles } = arc
  return {
    id,
    limits,
    center,
    span,
    pivot,
    handles: Object.fromEntries(Object.entries(handles).map(([k, [x, y]]) => [k, [x + dx, y + dy]])),
  }
}

function line(g, a, b, color, width = 1.25) {
  g.beginPath()
  g.moveTo(...a)
  g.lineTo(...b)
  g.strokeStyle = color
  g.lineWidth = width
  g.stroke()
}

function tag(g, text, pos, side, view, highlight) {
  g.font = 'bold 12px "Cascadia Mono",Consolas,"Microsoft YaHei UI",monospace'
  const w = Math.ceil(g.measureText(text).width) + 14
  const x = Math.round(clamp(pos[0] + side * (w / 2 + 13), w / 2 + 24, view.w - w / 2 - 4))
  const y = Math.round(clamp(pos[1], 33, view.h - 13))
  g.fillStyle = highlight ? yellow : '#061a20f2'
  g.fillRect(x - w / 2, y - 10, w, 20)
  g.fillStyle = highlight ? ink : mint
  g.textAlign = 'center'
  g.textBaseline = 'middle'
  g.fillText(text, x, y + 0.5)
}

export function drawArc(g, view, arc) {
  const { origin, radius: r, start, end, center, span, handles, fixed, full } = arc
  const [x, y] = origin
  const hot = view.activeHandle
  g.save()
  g.lineJoin = 'round'
  if (!fixed) {
    g.beginPath()
    if (!full) g.moveTo(x, y)
    g.arc(x, y, r, start * rad, end * rad)
    g.closePath()
    const fill = g.createRadialGradient(x, y, 0, x, y, r)
    fill.addColorStop(0, '#39d6aa04')
    fill.addColorStop(0.9, '#39d6aa14')
    fill.addColorStop(1, '#39d6aa30')
    g.fillStyle = fill
    g.fill()
    g.strokeStyle = '#041818ba'
    g.lineWidth = 3.5
    g.stroke()
    g.strokeStyle = mint
    g.lineWidth = 1.5
    g.stroke()
    for (let i = 0; i <= 24; i++) {
      const d = (Math.ceil(start / 15) + i) * 15
      if (d > end) break
      const long = d % 45 === 0
      line(g, polar(origin, d, r - (long ? 10 : 5)), polar(origin, d, r), long ? mint : '#74dabeaf', 1)
    }
  }
  g.setLineDash([6, 5])
  line(g, origin, handles.center, '#99f8d2b5')
  g.setLineDash([])
  if (fixed || full) line(g, origin, polar(origin, start, r), mint)
  for (const [k, ang] of [
    ['min', start],
    ['max', end],
  ]) {
    const pt = handles[k]
    const at = polar(origin, ang, r)
    if (Math.hypot(pt[0] - at[0], pt[1] - at[1]) > 2) line(g, pt, at, mint)
  }
  for (const [k, pt] of Object.entries(handles)) {
    const active = hot === 'arc-' + k
    const middle = k === 'center'
    g.save()
    g.translate(...pt)
    if (middle) g.rotate(Math.PI / 4)
    g.beginPath()
    if (middle) g.rect(-6, -6, 12, 12)
    else g.arc(0, 0, active ? 9 : 7.5, 0, 2 * Math.PI)
    g.fillStyle = active ? yellow : middle ? mint : ink
    g.fill()
    g.strokeStyle = active || middle ? ink : mint
    g.lineWidth = 2
    g.stroke()
    g.fillStyle = active || middle ? ink : yellow
    g.fillRect(-2, -2, 4, 4)
    g.restore()
  }
  const close = span < 38 || span > 322
  const horizontal = Math.abs(Math.cos(start * rad)) > 0.72
  for (const k of ['min', 'max']) {
    const [px, py] = handles[k]
    let side = px < x ? -1 : 1
    let ty = py
    if (close) {
      if (horizontal) ty += (py <= handles[k === 'min' ? 'max' : 'min'][1] ? -1 : 1) * 12
      else side = px < handles[k === 'min' ? 'max' : 'min'][0] ? -1 : 1
    }
    if (!close && (px < 109 || px > view.w - 85)) ty += py < y ? -22 : 22
    tag(
      g,
      (k === 'min' ? '起 ' : '止 ') + label(arc.limits[k === 'min' ? 0 : 1]),
      [px, ty],
      side,
      view,
      hot === 'arc-' + k
    )
  }
  if (span > 46 || hot === 'arc-center') {
    const pt = handles.center
    const side = Math.abs(Math.sin(center * rad)) < 0.5 ? (pt[0] > x ? 1 : -1) : 0
    const at = side ? pt : [pt[0], pt[1] + (pt[1] < y ? -23 : 23)]
    tag(
      g,
      hot === 'arc-center' ? '朝向 ' + label(center) : full ? '全周 360°' : '射界 ' + label(span),
      at,
      side,
      view,
      hot === 'arc-center'
    )
  }
  g.beginPath()
  g.arc(x, y, 3.5, 0, 2 * Math.PI)
  g.fillStyle = mint
  g.fill()
  g.strokeStyle = ink
  g.lineWidth = 1.5
  g.stroke()
  g.restore()
}

export function limitsAt(center, span) {
  return [round(center - span / 2), round(center + span / 2)]
}

export function arcOperation(id, limits) {
  return { op: 'set', id, component: 'Turret', attrs: { RotationLimits: limits } }
}

export function adjustArc(view, e, handle, screen, ev) {
  const { part, arc } = handle
  const [px, py] = view.screen(...arc.pivot)
  if (Math.hypot(screen[0] - px, screen[1] - py) < 8) return
  const next = angleAt([px, py], screen)
  handle.angle += angleDelta(handle.last, next)
  handle.last = next
  const step = ev.altKey ? 0.1 : ev.shiftKey ? 15 : 1
  const a = round(Math.round(handle.angle / step) * step)
  let min = arc.start,
    max = arc.end
  let limits
  if (part === 'center') limits = limitsAt(a, arc.span)
  else {
    handle.angle = part === 'min' ? clamp(handle.angle, max - 360, max) : clamp(handle.angle, min, min + 360)
    limits = part === 'min' ? [clamp(a, round(max - 360), max), max] : [min, clamp(a, min, round(min + 360))]
  }
  return {
    preview: { ...e, turret: { ...e.turret, limits } },
    operations: [arcOperation(e.id, limits)],
    label: '调整炮塔射界',
  }
}

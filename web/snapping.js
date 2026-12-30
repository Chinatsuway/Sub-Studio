import { clamp } from './math.js'
import { $, icon } from './ui.js'
import { helpFor } from './property-hints.js'
import { propertyName } from './zh.js'
import { addBox, wallSegments } from './light-shadows.js'
import { wallBox } from './structure-geometry.js'

function setting(key) {
  const title = propertyName(key, 'Snapping')
  const tip = helpFor(key, 'Snapping')
  if (key === 'tolerance')
    return `<label class="snap-tolerance" ${tip}><span>${title}</span>
      <input type="range" name="${key}" min="2" max="14" aria-label="${title}"><output></output></label>`
  return `<label class="property" ${tip}><span>${title}</span><input type="checkbox" name="${key}"></label>`
}

export function installSnapping(app) {
  const button = $('#snap-settings')
  const panel = document.createElement('div')
  panel.id = 'snap-options'
  panel.popover = 'auto'
  panel.setAttribute('role', 'group')
  panel.setAttribute('aria-label', '吸附设置')
  panel.innerHTML = `<div class="snap-heading"><strong>吸附设置</strong>
      <button type="button" title="恢复默认设置" aria-label="恢复默认设置">${icon('rotate-ccw', 16)}</button></div>
    <div class="snap-controls">${Object.keys(app.preferences.snapping).map(setting).join('')}</div>`
  document.body.append(panel)
  button.popoverTargetElement = panel
  function sync(settings) {
    app.snapSettings = settings
    for (const input of panel.querySelectorAll('input')) {
      if (input.type === 'range') {
        input.value = settings.tolerance
        panel.querySelector('output').textContent = settings.tolerance + ' px'
      } else input.checked = settings[input.name]
    }
  }
  sync(app.preferences.snapping)
  app.onPreferencesChanged(({ snapping }) => {
    if (app.snapSettings !== snapping) sync(snapping)
  })
  app.updateSnapSettings = (snapping) => app.updatePreferences({ snapping })
  panel.addEventListener('input', ({ target }) => {
    const value = target.type === 'range' ? target.valueAsNumber : target.checked
    app.run(() => app.updateSnapSettings({ [target.name]: value }))
  })
  panel.querySelector('button').onclick = () =>
    app.run(() => app.updateSnapSettings(app.preferenceDefaults.snapping))
  panel.addEventListener('beforetoggle', ({ newState }) => {
    const open = newState === 'open'
    button.setAttribute('aria-expanded', String(open))
    if (!open) return
    const r = button.getBoundingClientRect()
    panel.style.right = Math.max(8, Math.round(innerWidth - r.right)) + 'px'
    panel.style.top = Math.round(r.bottom + 8) + 'px'
  })
  panel.addEventListener('keydown', (ev) => ev.stopPropagation())
  window.addEventListener('resize', () => panel.hidePopover())
  return panel
}

const boxOf = (r) => [r.left, r.bottom, r.right, r.top]
const mid = (r, i) => (r[i] + r[i + 2]) / 2
const overlap = (a, b, i) => Math.min(a[i + 2], b[i + 2]) - Math.max(a[i], b[i])
const moved = ([l, b, r, t], dx, dy) => [l + dx, b + dy, r + dx, t + dy]

function body(view, e) {
  const p = view.prefabs[e.key]
  const boxes = []
  if (e.kind === 'Structure' && p?.hasBody) {
    const { x, y, w, h, angle } = wallBox(e, p)
    addBox(boxes, e.id, x, y, w, h, angle)
  } else {
    const [x, y, w, h] = e.rect
    const angle = Number(e.turret?.baseRotation ?? e.attrs?.Rotation ?? e.attrs?.rotation ?? 0)
    addBox(boxes, e.id, x + w / 2, y - h / 2, w, h, (-angle * Math.PI) / 180)
  }
  return boxes[0]
}

function sides(corners, platform) {
  const faces = []
  for (const [i, a] of corners.entries()) {
    const b = corners[(i + 1) % 4]
    const dx = b.x - a.x,
      dy = b.y - a.y
    const length = Math.hypot(dx, dy)
    const tangent = [dx / length, dy / length]
    const normal = [-tangent[1], tangent[0]]
    if (platform && normal[1] <= 0) continue
    faces.push({ a, b, tangent, normal, length })
  }
  return faces
}

function contact(face, corners, delta, tolerance) {
  const { a, normal: n, tangent: t, length } = face
  let gap = Infinity,
    lo,
    hi
  for (const corner of corners) {
    const x = corner.x - a.x + delta[0],
      y = corner.y - a.y + delta[1]
    const d = x * n[0] + y * n[1]
    if (d < -tolerance) return
    const p = x * t[0] + y * t[1]
    if (d < gap - 0.00001) {
      gap = d
      lo = hi = p
    } else if (d <= gap + 0.00001) {
      lo = Math.min(lo, p)
      hi = Math.max(hi, p)
    }
  }
  if (gap > tolerance || hi < 0 || lo > length) return
  return gap
}

function neighbors(box, others, axis) {
  const lanes = [[], []]
  for (const e of others) {
    if (overlap(box, e, 1 - axis) <= 0) continue
    if (e[axis + 2] <= box[axis]) lanes[0].push(e)
    else if (e[axis] >= box[axis + 2]) lanes[1].push(e)
  }
  lanes[0].sort((a, b) => b[axis + 2] - a[axis + 2])
  lanes[1].sort((a, b) => a[axis] - b[axis])
  return lanes
}

function distances(box, others, axis, range) {
  const measures = []
  const [lo, hi] = neighbors(box, others, axis)
  if (lo.length && box[axis] - lo[0][axis + 2] <= range) measures.push([lo[0], box])
  if (hi.length && hi[0][axis] - box[axis + 2] <= range) measures.push([box, hi[0]])
  return measures
}

function equalGaps(box, others, axis, range, offer) {
  const [lo, hi] = neighbors(box, others, axis)
  const a = lo[0],
    b = hi[0]
  if (a && b && overlap(a, b, 1 - axis) > 0) {
    const gap = (b[axis] - a[axis + 2] - (box[axis + 2] - box[axis])) / 2
    if (gap > 0 && gap <= range)
      offer(a[axis + 2] + gap - box[axis], [
        [a, null],
        [null, b],
      ])
  }
  if (a && box[axis] - a[axis + 2] <= range) {
    const prev = lo.find((e) => e[axis + 2] < a[axis] && overlap(e, a, 1 - axis) > 0)
    if (prev)
      offer(a[axis + 2] + a[axis] - prev[axis + 2] - box[axis], [
        [prev, a],
        [a, null],
      ])
  }
  if (b && b[axis] - box[axis + 2] <= range) {
    const next = hi.find((e) => e[axis] > b[axis + 2] && overlap(e, b, 1 - axis) > 0)
    if (next)
      offer(b[axis] - (next[axis] - b[axis + 2]) - box[axis + 2], [
        [null, b],
        [b, next],
      ])
  }
}

function axisSnap(box, others, i, opts, tolerance, range) {
  let best
  function offer(shift, guide, priority = 0) {
    if (Math.abs(shift) > tolerance) return
    const score = Math.abs(shift) + priority * tolerance
    if (!best || score < best.score) best = { shift, score, ...guide }
  }
  if (opts.equal) equalGaps(box, others, i, range, (d, gaps) => offer(d, { gaps }, -0.12))
  if (opts.centers || opts.edges) {
    for (const target of others) {
      const space = Math.max(0, -overlap(box, target, 1 - i))
      if (space > range) continue
      const priority = (0.12 * space) / range
      if (opts.centers) offer(mid(target, i) - mid(box, i), { target, at: mid(target, i) }, priority)
      if (opts.edges)
        for (const a of [i, i + 2])
          for (const b of [i, i + 2]) offer(target[b] - box[a], { target, at: target[b] }, priority)
    }
  }
  return best
}

function snapToSurface(box, walls, corners, delta, best, tolerance) {
  for (const wall of walls) {
    if (overlap(box, wall.bounds, 0) < -tolerance || overlap(box, wall.bounds, 1) < -tolerance) continue
    for (const face of wall.faces) {
      const gap = contact(face, corners, delta, tolerance)
      if (gap === undefined) continue
      const n = face.normal
      const axis = Math.abs(n[0]) > Math.abs(n[1]) ? 0 : 1
      const score = Math.abs(gap) - 0.18 * tolerance
      if (!best[axis] || score < best[axis].score) best[axis] = { face, score, shift: -gap / n[axis] }
    }
  }
}

function finalOffset(raw, grid, hits, tolerance) {
  const delta = grid.map((d, i) => (hits[i] ? Math.round(raw[i] + hits[i].shift) : d))
  const normals = hits.map((hit) => hit?.face?.normal)
  if (normals[0] && normals[1]) {
    const a = normals[0][1] / normals[0][0]
    const b = normals[1][0] / normals[1][1]
    const determinant = 1 - a * b
    if (Math.abs(determinant) > 0.00001) {
      const x = (hits[0].shift - a * hits[1].shift) / determinant
      const y = hits[1].shift - b * x
      if (Math.max(Math.abs(x), Math.abs(y)) <= tolerance * 1.5)
        return [Math.round(raw[0] + x), Math.round(raw[1] + y)]
    }
    const i = hits[0].score > hits[1].score ? 0 : 1
    hits[i] = null
    delta[i] = Math.round(raw[i])
  }
  for (const [i, match] of hits.entries()) {
    if (!match?.face) continue
    const n = match.face.normal
    const other = 1 - i
    if (Math.abs(n[other]) < 0.00001) continue
    if (!hits[other]) {
      const normalShift = match.shift * n[i]
      delta[i] = Math.round(raw[i] + normalShift * n[i])
      delta[other] = Math.round(raw[other] + normalShift * n[other])
    } else {
      delta[i] = Math.round(raw[i] + match.shift - ((delta[other] - raw[other]) * n[other]) / n[i])
    }
  }
  return delta
}

export function createSnapper(view, targets) {
  const ids = new Set(targets.map((e) => e.id))
  const parts = targets.map((e) => body(view, e)).filter(Boolean)
  const corners = parts.flatMap((b) => b.corners)
  const start = [
    Math.min(...parts.map((e) => e.left)),
    Math.min(...parts.map((e) => e.bottom)),
    Math.max(...parts.map((e) => e.right)),
    Math.max(...parts.map((e) => e.top)),
  ]
  const walls = [],
    items = []
  const keys = new Set(targets.map((e) => e.key))
  for (const e of view.order) {
    if (ids.has(e.id) || e.disabled || e.hidden || e.wire || e.parent || !view.selectable(e)) continue
    const p = view.prefabs[e.key]
    if (e.kind === 'Structure' && p?.hasBody) {
      if (p.stairDirection && p.stairDirection !== 'none') continue
      for (const r of wallSegments(e, p)) walls.push({ bounds: boxOf(r), faces: sides(r.corners, p.platform) })
    } else if (e.kind === 'Item' || (e.kind === 'Structure' && keys.has(e.key))) {
      const r = body(view, e)
      if (r) items.push(boxOf(r))
    }
  }
  return (raw, grid, options, magnetic = true) => {
    const box = moved(start, ...raw)
    const tolerance = options.tolerance / view.zoom
    const range = 240 / view.zoom
    const reach = magnetic && options.equal ? 2 * range : range
    const others = items.filter((e) => overlap(box, e, 0) >= -reach && overlap(box, e, 1) >= -reach)
    const best = magnetic ? [0, 1].map((i) => axisSnap(box, others, i, options, tolerance, range)) : []
    if (magnetic && options.surfaces) snapToSurface(box, walls, corners, raw, best, tolerance)
    const delta = finalOffset(raw, grid, best, tolerance)
    const rect = moved(start, ...delta)
    const guides = []
    const measurements = []
    for (const i of [0, 1]) {
      const hit = best[i]
      if (hit?.face && contact(hit.face, corners, delta, Math.SQRT1_2) !== undefined)
        guides.push({ face: hit.face })
      else if (hit?.target) {
        const low = Math.min(rect[1 - i], hit.target[1 - i])
        const high = Math.max(rect[3 - i], hit.target[3 - i])
        guides.push({ axis: i, at: hit.at, low, high })
      }
      if (options.distances) {
        const pairs = hit?.gaps || distances(rect, others, i, range)
        for (const [a, b] of pairs) {
          const first = a || rect,
            second = b || rect
          const start = first[i + 2],
            end = second[i]
          if (end - start < 0.5) continue
          const low = Math.max(first[1 - i], second[1 - i])
          const high = Math.min(first[3 - i], second[3 - i])
          if (high <= low) continue
          measurements.push({
            axis: i,
            start,
            end,
            at: (low + high) / 2,
            equal: !!hit?.gaps,
          })
        }
      }
    }
    return { delta, guides: guides.concat(measurements) }
  }
}

export function selectionGuides(view, targets) {
  if (targets.length < 2 || targets.length > 12) return []
  const boxes = targets
    .map((e) => body(view, e))
    .filter(Boolean)
    .map(boxOf)
  const guides = []
  for (const i of [0, 1]) {
    for (const a of boxes) {
      const b = neighbors(a, boxes, i)[1][0]
      if (!b || b === a) continue
      const gap = b[i] - a[i + 2]
      if (gap < 0.5) continue
      const at = (Math.max(a[1 - i], b[1 - i]) + Math.min(a[3 - i], b[3 - i])) / 2
      guides.push({ axis: i, start: a[i + 2], end: b[i], at })
    }
  }
  if (boxes.length === 2 && !guides.length) {
    const [a, b] = boxes.sort((a, b) => a[0] - b[0])
    if (a[2] < b[0] && overlap(a, b, 1) < 0) {
      const y1 = a[3] < b[1] ? a[3] : a[1]
      const y2 = a[3] < b[1] ? b[1] : b[3]
      guides.push(
        { axis: 0, start: a[2], end: b[0], at: y1 },
        { axis: 1, start: Math.min(y1, y2), end: Math.max(y1, y2), at: b[0] }
      )
    }
  }
  return guides
}

function guideLine(g, a, b, color, ticks = false) {
  const dx = a[0] === b[0] ? 4 : 0,
    dy = dx ? 0 : 4
  g.beginPath()
  g.moveTo(...a)
  g.lineTo(...b)
  if (ticks)
    for (const [x, y] of [a, b]) {
      g.moveTo(x - dx, y - dy)
      g.lineTo(x + dx, y + dy)
    }
  g.strokeStyle = '#0b1421b8'
  g.lineWidth = 3
  g.stroke()
  g.strokeStyle = color
  g.lineWidth = 1.3
  g.stroke()
}

export function drawSnapGuides(g, view, guides) {
  if (!guides.length) return
  g.save()
  g.setLineDash([])
  g.textBaseline = 'middle'
  g.textAlign = 'center'
  g.font = 'bold 12px Consolas,monospace'
  const labels = []
  for (const guide of guides) {
    const { axis, at, start, end, low, high, face } = guide
    if (face) {
      guideLine(g, view.screen(face.a.x, face.a.y), view.screen(face.b.x, face.b.y), '#78f3c3')
      continue
    }
    if (start === undefined) {
      const p = (v) => (axis ? view.screen(v, at) : view.screen(at, v))
      guideLine(g, p(low), p(high), '#ff708d', true)
      continue
    }
    const p = (v) => (axis ? view.screen(at, v) : view.screen(v, at))
    const a = p(start),
      b = p(end),
      color = guide.equal ? '#fad167' : '#82e5ff'
    guideLine(g, a, b, color, true)
    const text = +(end - start).toFixed(1) + ' px'
    const half = Math.ceil(g.measureText(text).width / 2) + 5
    const short = (end - start) * view.zoom < (axis ? 28 : 2 * half + 8)
    const x = clamp((a[0] + b[0]) / 2 + (short && axis ? half + 9 : 0), half + 24, view.w - half - 5)
    const y = clamp((a[1] + b[1]) / 2 - (short && !axis ? 16 : 0), 34, view.h - 13)
    if (labels.some((l) => Math.abs(x - l.x) < l.half + half + 3 && Math.abs(y - l.y) < 21)) continue
    labels.push({ x, y, text, half, color })
  }
  for (const { x, y, text, half, color } of labels) {
    g.fillStyle = '#07131fef'
    g.fillRect(x - half, y - 10, half * 2, 20)
    g.fillStyle = color
    g.fillText(text, x, y)
  }
  g.restore()
}

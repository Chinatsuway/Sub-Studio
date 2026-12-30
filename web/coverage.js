import { firingGeometry } from './firing-geometry.js'
import { clamp } from './math.js'

export { isWeaponTurret, mountChoices } from './firing-geometry.js'

const rad = Math.PI / 180
const ink = '#091921'
const trial = '#76dffc'
const green = '#36ee98',
  red = '#ff5463',
  yellow = '#ffcf38',
  purple = '#c99aff'
const colors = [purple, green, yellow]

function along(p, d = p.distance) {
  return [p.x + p.c * d, p.y + p.s * d]
}

function band(path, line, limit) {
  const p = line[0]
  path.moveTo(p.x, p.y)
  for (const point of line) path.lineTo(...along(point, limit))
  for (let i = line.length - 1; i >= 0; i--) path.lineTo(line[i].x, line[i].y)
  path.closePath()
}

function polygon(path, points) {
  path.moveTo(...points[0])
  for (let i = 1; i < points.length; i++) path.lineTo(...points[i])
  path.closePath()
}

function shapes({ shell, weapons }) {
  const body = new Path2D(),
    possible = new Path2D(),
    hits = new Path2D(),
    sectors = []
  for (const points of shell) polygon(body, points)
  for (const { traces, start, end, range } of weapons) {
    if (start === end) continue
    const path = new Path2D()
    for (const line of traces) {
      band(possible, line, range)
      band(path, line)
      for (let i = 1; i < line.length; i++) {
        const a = line[i - 1],
          b = line[i]
        if (!a.wall || a.wall !== b.wall) continue
        hits.moveTo(...along(a))
        hits.lineTo(...along(b))
      }
    }
    sectors.push(path)
  }
  return { body, possible, hits, sectors }
}

function paint(g, paths) {
  g.fillStyle = red
  g.fill(paths.possible)
  g.fillStyle = green
  const previous = new Path2D()
  for (const sector of paths.sectors) {
    g.fill(sector)
    g.save()
    g.clip(sector)
    g.fillStyle = yellow
    g.fill(previous)
    g.restore()
    previous.addPath(sector)
  }
  g.globalCompositeOperation = 'destination-out'
  g.fill(paths.body)
  g.globalCompositeOperation = 'source-over'
}

function screen(view, [x, y]) {
  return view.screen(x, -y)
}

function stroke(g, path, color, width) {
  g.strokeStyle = color
  g.lineWidth = width
  g.stroke(path)
}

function line(g, a, b, color, width) {
  g.beginPath()
  g.moveTo(...a)
  g.lineTo(...b)
  g.strokeStyle = color
  g.lineWidth = width
  g.stroke()
}

function tag(g, view, taken, anchor, text, color, normal, margin = 12) {
  const [x, y] = anchor
  if (x < 0 || y < 0 || x > view.w || y > view.h) return
  const w = Math.ceil(g.measureText(text).width) + 12,
    h = 20
  const [u, v] = normal
  for (const [dx, dy, distance] of [
    [u, v, margin],
    [u, v, margin + 26],
    [-v, u, margin],
    [v, -u, margin],
    [-u, -v, margin],
  ]) {
    const a = Math.round(x + dx * (w / 2 + distance) - w / 2),
      b = Math.round(y + dy * (h / 2 + distance) - h / 2)
    if (a < 24 || a + w > view.w - 5 || b < 24 || b + h > view.h - 5) continue
    if (taken.some((r) => a + w + 3 > r[0] && a < r[2] + 3 && b + h + 3 > r[1] && b < r[3] + 3)) continue
    taken.push([a, b, a + w, b + h])
    line(g, [x, y], [a + w / 2, b + h / 2], color, 1.25)
    g.fillStyle = ink
    g.fillRect(a, b, w, h)
    g.fillStyle = color
    g.fillRect(a, b, 2, h)
    g.fillText(text, a + 7, b + h / 2 + 0.5)
    break
  }
}

function blindBand(g, view, points, cx, cy) {
  const edge = points.map((p) => screen(view, p))
  let width = 0
  for (let i = 1; i < edge.length; i++) {
    const a = edge[i - 1],
      b = edge[i]
    width += Math.hypot(a[0] - b[0], a[1] - b[1])
  }
  const depth = clamp(85 * view.zoom, 6, 20)
  const inner = edge.map(([x, y]) => {
    const t = depth / Math.hypot(x - cx, y - cy)
    return [x + (cx - x) * t, y + (cy - y) * t]
  })
  const area = new Path2D()
  polygon(area, edge.concat(inner.reverse()))
  g.save()
  g.clip(area)
  g.fillStyle = '#a369ed2b'
  g.fillRect(0, 0, view.w, view.h)
  g.strokeStyle = '#d1a3ff9a'
  g.lineWidth = 1.5
  g.beginPath()
  for (let i = 0; i < view.w + view.h; i += 9) {
    g.moveTo(i, 0)
    g.lineTo(i - view.h, view.h)
  }
  g.stroke()
  g.restore()
  return width
}

function perimeter(g, view, data, taken) {
  const [cx, cy] = view.screen(...data.report.origin)
  const labels = []
  for (const { points, count } of data.ring) {
    const path = new Path2D()
    let [x, y] = screen(view, points[0])
    path.moveTo(x, y)
    for (let i = 1; i < points.length; i++) {
      const [a, b] = screen(view, points[i])
      path.lineTo(a, b)
      if (i === points.length - 1 || Math.abs(a - x) + Math.abs(b - y) >= 8) {
        taken.push([Math.min(x, a), Math.min(y, b), Math.max(x, a), Math.max(y, b)])
        x = a
        y = b
      }
    }
    if (count === 0 && blindBand(g, view, points, cx, cy) > 74)
      labels.push(points[Math.floor(points.length / 2)])
    stroke(g, path, ink, count ? 4 : 5.5)
    stroke(g, path, colors[count], count ? 1.75 : 3)
  }
  for (const point of labels) {
    const [x, y] = screen(view, point)
    const length = Math.hypot(x - cx, y - cy)
    tag(g, view, taken, [x, y], '盲区', purple, [(x - cx) / length, (y - cy) / length])
  }
}

function mountFrame(g, view, e) {
  const [x, y, w, h] = e.rect
  const [cx, cy] = view.screen(x + w / 2, y - h / 2)
  const width = Math.max(16, w * view.zoom + 8)
  const height = Math.max(14, h * view.zoom + 8)
  g.save()
  g.translate(cx, cy)
  g.rotate((e.turret?.baseRotation ?? 0) * rad)
  g.setLineDash([5, 3])
  g.lineWidth = 3.5
  g.strokeStyle = ink
  g.strokeRect(-width / 2, -height / 2, width, height)
  g.lineWidth = 1.5
  g.strokeStyle = trial
  g.strokeRect(-width / 2, -height / 2, width, height)
  g.restore()
  return [cx, cy]
}

function indicators(g, view, data, taken) {
  const [cx, cy] = view.screen(...data.report.origin)
  for (const site of data.mounts) {
    if (data.report.hypothetical?.[site.id]) continue
    const item = view.byId?.[site.id] ?? site
    const [x, y] = mountFrame(g, view, item)
    tag(g, view, taken, [x, y], '炮座 #' + site.id, trial, [0, y < cy ? -1 : 1], 24)
  }
  for (let i = 0; i < data.weapons.length; i++) {
    const { id, pivot, start, end, traces, range, preview } = data.weapons[i]
    const [x, y] = screen(view, pivot)
    const details = data.report.turrets[i]
    if (start === end) {
      for (const [ray] of traces) {
        const a = screen(view, [ray.x, ray.y]),
          b = screen(view, along(ray))
        line(g, a, b, ink, 4)
        line(g, a, b, green, 2)
        if (ray.wall) line(g, b, screen(view, along(ray, range)), red, 2)
      }
    } else {
      const arc = (a, b, color, width) => {
        g.beginPath()
        g.arc(x, y, 22, a * rad, b * rad)
        g.strokeStyle = color
        g.lineWidth = width
        g.stroke()
      }
      arc(start, end, ink, 6)
      arc(start, end, green, 2.5)
      for (const hit of details.blocked) arc(hit.from, hit.to, red, 3.5)
      g.setLineDash([2, 2])
      for (const hit of details.partial ?? []) arc(hit.from, hit.to, red, 3.5)
      g.setLineDash([])
    }
    if (preview) mountFrame(g, view, preview)
    if (!preview && view.selection?.size === 1 && view.selection.has(id)) continue
    g.beginPath()
    g.arc(x, y, 4, 0, Math.PI * 2)
    g.fillStyle = details.clear.length ? green : red
    g.fill()
    g.strokeStyle = ink
    g.lineWidth = 1.75
    g.stroke()
    const dy = Math.abs(y - cy) > Math.abs(x - cx) * 0.15 ? Math.sign(y - cy) : 0
    tag(
      g,
      view,
      taken,
      [x, y],
      preview ? '试装 #' + id + ' · ' + preview.name : '#' + id,
      preview ? trial : details.clear.length ? green : red,
      dy ? [0, dy] : [x < cx ? -1 : 1, 0],
      32
    )
  }
}

export function analyzeCoverage(view, ids, hypothetical) {
  const data = firingGeometry(view, ids, hypothetical)
  if (!data) return null
  let layer, paths, cacheKey
  function draw(g, view) {
    const { w, h, zoom } = view
    const [left, top] = view.screen(0, 0)
    const ratio = Math.min(view.ratio ?? 1, 2)
    const key = [w, h, zoom, left, top, ratio].join('/')
    if (cacheKey !== key) {
      paths ??= shapes(data)
      layer ??= document.createElement('canvas')
      const width = Math.round(w * ratio),
        height = Math.round(h * ratio)
      if (layer.width !== width || layer.height !== height) {
        layer.width = width
        layer.height = height
      }
      const ctx = layer.getContext('2d')
      ctx.resetTransform()
      ctx.clearRect(0, 0, width, height)
      ctx.setTransform(zoom * ratio, 0, 0, zoom * ratio, left * ratio, top * ratio)
      paint(ctx, paths)
      cacheKey = key
    }
    g.save()
    g.globalAlpha = 0.28
    g.drawImage(layer, 0, 0, w, h)
    g.globalAlpha = 1
    g.save()
    g.translate(left, top)
    g.scale(zoom, zoom)
    if (view.art && data.report.hypothetical) {
      g.globalAlpha = 0.8
      for (const { preview } of data.weapons) if (preview) view.art.draw(g, preview, view.prefabs[preview.key])
      g.globalAlpha = 1
    }
    stroke(g, paths.hits, ink, 4 / zoom)
    stroke(g, paths.hits, red, 2 / zoom)
    g.restore()
    g.font = 'bold 13px Consolas, "Microsoft YaHei UI", monospace'
    g.textBaseline = 'middle'
    g.textAlign = 'left'
    g.lineJoin = 'round'
    g.lineCap = 'round'
    const taken = []
    perimeter(g, view, data, taken)
    indicators(g, view, data, taken)
    g.restore()
  }
  return { report: data.report, bounds: data.bounds, draw }
}

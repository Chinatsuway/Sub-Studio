import { center, clamp } from './math.js'

const ink = '#041419',
  hull = '#65f1ff',
  gap = '#ffae63',
  route = '#bcf96a',
  removed = '#ff6567'

function edges(g, view, lines, color, width) {
  if (!lines.length) return
  g.beginPath()
  for (const [a, b] of lines) {
    g.moveTo(...view.screen(...a))
    g.lineTo(...view.screen(...b))
  }
  g.strokeStyle = color
  g.lineWidth = width
  g.stroke()
}

function nodes(g, view, points, color, radius) {
  if (!points.length) return
  g.beginPath()
  for (const p of points) {
    const [x, y] = view.screen(...p)
    g.moveTo(x + radius, y)
    g.arc(x, y, radius, 0, 2 * Math.PI)
  }
  g.fillStyle = color
  g.fill()
  g.lineWidth = 1.5
  g.strokeStyle = ink
  g.stroke()
}

function regions(g, view, rects, color, fill, width) {
  g.lineWidth = width
  g.strokeStyle = color
  g.fillStyle = fill
  for (const rect of rects) {
    const box = view.pixels(rect)
    g.fillRect(...box)
    g.strokeRect(...box)
  }
}

function pathEdges(points, lookup) {
  const lines = []
  for (const p of points) {
    for (const id of p.links) {
      const q = lookup.get(id)
      if (q && (id > p.id || !q.links.includes(p.id))) lines.push([center(p.rect), center(q.rect)])
    }
  }
  return lines
}

export function layoutContext(scene) {
  const rooms = scene.entities.filter((e) => e.kind === 'Hull').map((e) => e.rect)
  const openings = scene.entities.filter((e) => e.kind === 'Gap').map((e) => e.rect)
  const points = scene.entities.filter((e) => e.kind === 'WayPoint')
  const paths = [],
    spawns = []
  for (const e of points) {
    const spawn = e.attrs.spawn ?? 'Path'
    const list = spawn.toLowerCase() === 'path' ? paths : spawns
    list.push(center(e.rect))
  }
  const lines = pathEdges(points, new Map(points.map((p) => [p.id, p])))
  return (g, view, target) => {
    if (view.mode === 'design') {
      g.fillStyle = '#03111657'
      g.fillRect(0, 0, view.w, view.h)
    }
    regions(g, view, rooms, '#bad8e18c', '#a6d9f009', 1)
    regions(g, view, openings, '#eab6879c', '#eeb78428', 1)
    if (target !== 'hulls') {
      edges(g, view, lines, '#dfebe895', 1.3)
      nodes(g, view, paths, '#c4d4dc', 2.6)
      nodes(g, view, spawns, '#ffcf47', 4.2)
    }
  }
}

function markRooms(g, view, rooms, lines) {
  const segments = lines.map(([a, b]) => {
    const [x, y] = view.screen(...a)
    const [u, v] = view.screen(...b)
    return [Math.min(x, u) - 5, Math.min(y, v) - 5, Math.max(x, u) + 5, Math.max(y, v) + 5]
  })
  g.font = 'bold 13px Consolas, monospace'
  g.textAlign = 'left'
  g.textBaseline = 'middle'
  for (const { id, name, rect } of rooms) {
    const [left, top, width, height] = view.pixels(rect)
    const label = '#' + id
    const w = Math.ceil(g.measureText(label).width) + 8
    const h = 18
    if (width < w + 6 || height < h + 6) continue
    const xs = [left + 3, left + width - w - 3, left + (width - w) / 2]
    const ys = [top + 3, top + height - h - 3]
    const slots = ys
      .flatMap((y) => xs.map((x) => [Math.round(x), Math.round(y)]))
      .filter(([x, y]) => x >= 18 && y >= 18 && x + w <= view.w && y + h <= view.h)
    if (!slots.length) continue
    const [x, y] =
      slots.find(([x, y]) => !segments.some(([l, t, r, b]) => x + w > l && x < r && y + h > t && y < b)) ||
      slots[0]
    const world = center(rect)
    const point = view.screen(...world).map(Math.round)
    view.labels.push({ id, name, rect, world, point, x, y, w, h })
    g.fillStyle = ink
    g.fillRect(x, y, w, h)
    g.fillStyle = hull
    g.fillText(label, x + 4, y + h / 2)
  }
}

export function layoutOverlay(scene, annotate = false) {
  const { generation, created } = scene.result
  const byId = new Map(scene.entities.map((e) => [e.id, e]))
  const added = created.map((id) => byId.get(id)).filter(Boolean)
  const rooms = added.filter((e) => e.kind === 'Hull').map((e) => e.rect)
  const openings = added.filter((e) => e.kind === 'Gap').map((e) => e.rect)
  for (const [, id] of generation.doorLinks) {
    if (byId.has(id) && !created.includes(id)) openings.push(byId.get(id).rect)
  }
  const points = added.filter((e) => e.kind === 'WayPoint').map((e) => center(e.rect))
  const segments = (pairs) =>
    pairs
      .filter(([a, b]) => byId.has(a) && byId.has(b))
      .map(([a, b]) => [center(byId.get(a).rect), center(byId.get(b).rect)])
  const lines = segments(generation.addedLinks)
  const bindings = segments(generation.bindings)
  const boundRects = (index) => [
    ...new Set(generation.bindings.map((pair) => byId.get(pair[index])?.rect).filter(Boolean)),
  ]
  const bound = boundRects(0).map(center)
  const targets = boundRects(1)
  const old = generation.removedWaypoints
  const deleted = new Map(old.map((e) => [e.id, e]))
  const oldLines = pathEdges(old, deleted)
  for (const p of old)
    for (const id of p.links)
      if (!deleted.has(id) && byId.has(id)) oldLines.push([center(p.rect), center(byId.get(id).rect)])

  return (g, view) => {
    g.save()
    g.lineJoin = 'round'
    g.lineCap = 'round'
    regions(g, view, rooms, ink + 'ce', hull + '32', 4)
    regions(g, view, rooms, hull, 'transparent', 2)
    regions(g, view, openings, gap, gap + '69', 2)
    g.setLineDash([5, 4])
    regions(g, view, targets, route, route + '24', 2)
    edges(g, view, bindings, '#ffffff', 1.5)
    regions(g, view, generation.excludedHulls, '#d7e3edba', '#02090c55', 1.5)
    edges(g, view, oldLines, removed, 2.5)
    g.setLineDash([])
    const r = clamp(2.5 + view.zoom * 2.8, 3, 5)
    if (old.length) {
      g.beginPath()
      for (const p of old) {
        const [x, y] = view.screen(...center(p.rect))
        const d = r + 1
        g.moveTo(x - d, y - d)
        g.lineTo(x + d, y + d)
        g.moveTo(x + d, y - d)
        g.lineTo(x - d, y + d)
      }
      g.strokeStyle = ink
      g.lineWidth = 4.5
      g.stroke()
      g.strokeStyle = removed
      g.lineWidth = 2.25
      g.stroke()
    }
    edges(g, view, lines, ink, 4)
    edges(g, view, lines, route, 2)
    nodes(g, view, points, route, r)
    nodes(g, view, bound, route, r + 2)
    nodes(g, view, bound, '#c4d4dc', r - 1)
    if (annotate && generation.rooms.length) markRooms(g, view, generation.rooms, lines)
    g.restore()
  }
}

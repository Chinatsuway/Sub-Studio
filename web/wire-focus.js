import { color } from './art.js'
import { pinLabel, pinOf } from './wiring.js'
import { center, clamp } from './math.js'

const dark = '#031218'
const mint = '#6befce'
const amber = '#ffce57'
const cyan = '#92dfff'

function terminal(view, t) {
  const e = view.byId[t.id]
  if (!e) return null
  const p = pinOf(view, t)
  return { ...t, name: e.name, label: p ? pinLabel(p) : t.pin, direction: p?.direction, rect: e.rect }
}

function orientation(ends) {
  if (ends.length !== 2) return
  const [a, b] = ends
  if (a.direction === 'output' && b.direction === 'input') return [a.id, b.id]
  if (b.direction === 'output' && a.direction === 'input') return [b.id, a.id]
}

function cable(view, e, edge) {
  const ends = e.endpoints.map((p) => terminal(view, p)).filter(Boolean)
  const dir = edge ? (edge.bidirectional ? null : [edge.from, edge.to]) : orientation(ends)
  const rgba = color(e.attrs.SpriteColor ?? e.attrs.spritecolor, view.prefabs[e.key]?.color)
  let nodes = e.nodes || []
  if (
    ends.length === 2 &&
    (nodes.length < 2 || nodes.every(([x, y]) => x === nodes[0][0] && y === nodes[0][1]))
  ) {
    nodes = ends.map((p) => center(p.rect))
  }
  if (dir && nodes.length > 1) {
    const source = ends.find((t) => t.id === dir[0])
    if (source) {
      const [x, y] = center(source.rect)
      const distance = ([a, b]) => Math.hypot(x - a, y - b)
      if (source.end === 1 || (source.end == null && distance(nodes.at(-1)) < distance(nodes[0])))
        nodes = [...nodes].reverse()
    }
  }
  return { id: e.id, ends, nodes, dir, tint: 'rgb(' + rgba.slice(0, 3).join(',') + ')' }
}

function polyline(g, view, points) {
  if (!points?.length) return
  g.beginPath()
  g.moveTo(...view.screen(...points[0]))
  for (let i = 1; i < points.length; i++) g.lineTo(...view.screen(...points[i]))
  if (points.length === 1) {
    const [x, y] = view.screen(...points[0])
    g.lineTo(x + 0.1, y)
  }
}

function stroke(g, ink, w) {
  g.lineWidth = w
  g.strokeStyle = ink
  g.stroke()
}

function paintCable(g, view, c, active, phase) {
  if (!c.nodes.length) return
  const width = clamp(3 * view.zoom, 3, 7)
  polyline(g, view, c.nodes)
  g.setLineDash(c.virtual ? [6, 5] : [])
  stroke(g, dark, width + 3)
  stroke(g, c.tint, width)
  if (!c.virtual) {
    if (c.dir) {
      g.setLineDash([2, 39])
      g.lineDashOffset = -phase * 60
    } else {
      g.globalAlpha = 0.17 + 0.12 * Math.cos(phase * 4)
    }
    stroke(g, '#ffffee', width * 0.65)
  }
  g.globalAlpha = 1
  g.setLineDash([])
  g.lineDashOffset = 0
  if (active) {
    g.fillStyle = c.tint
    for (const pt of c.nodes) {
      const [x, y] = view.screen(...pt)
      g.fillRect(x - 2, y - 2, 4, 4)
    }
  }
}

function tag(g, view, e, label, ink, emphasized) {
  const [l, t, w, h] = view.pixels(e.rect)
  if (l > view.w || t > view.h || l + w < 0 || t + h < 0) return
  g.strokeStyle = ink
  g.lineWidth = emphasized ? 2 : 1.3
  g.strokeRect(l - 2, t - 2, w + 4, h + 4)
  if (!label) return
  const width = Math.ceil(g.measureText(label).width) + 14
  const height = 22
  const cx = l + w / 2
  for (const [px, py] of [
    [cx - width / 2, t - 29],
    [cx - width / 2, t + h + 7],
    [l + w + 8, t + h / 2 - 11],
    [l - width - 8, t + h / 2 - 11],
    [cx - width / 2, t - 55],
    [cx - width / 2, t + h + 33],
  ]) {
    const x = Math.round(clamp(px, 20, view.w - width - 5)),
      y = Math.round(py)
    if (
      y < 22 ||
      y + height > view.h - 3 ||
      view.labels.some(
        (r) => x + width + 3 > r.x && x < r.x + r.w + 3 && y + height + 3 > r.y && y < r.y + r.h + 3
      )
    )
      continue
    g.fillStyle = dark
    g.fillRect(x, y, width, height)
    g.fillStyle = ink
    g.fillRect(x, y, 3, height)
    g.fillText(label, x + 8, y + height / 2)
    view.labels.push({
      id: e.id,
      name: e.name,
      rect: e.rect,
      world: center(e.rect),
      x,
      y,
      w: width,
      h: height,
      point: [Math.round(cx), Math.round(t + h / 2)],
    })
    return
  }
}

export function wireView(view, ids, trace) {
  let lines = [],
    items = [],
    report
  const targets = new Set(ids)
  const sources = new Set(trace?.sources || [])
  if (trace) {
    report = trace
    const seen = new Set()
    for (const e of trace.edges) {
      const wire = view.byId[e.wire]
      if (wire?.wire) {
        if (!seen.has(wire.id)) lines.push(cable(view, wire, e))
        seen.add(wire.id)
      } else if (e.wireless) {
        const a = view.byId[e.from],
          b = view.byId[e.to]
        if (a && b) lines.push({ nodes: [center(a.rect), center(b.rect)], virtual: true, tint: cyan })
      }
    }
    const boxes = new Set()
    for (const row of trace.nodes) {
      const e = view.byId[row.box ?? row.id]
      if (!e || boxes.has(e.id)) continue
      boxes.add(e.id)
      items.push(e)
      if (!row.depth && !row.source) targets.add(e.id)
    }
  } else {
    const wire = view.byId[ids?.[0]]
    if (ids?.length !== 1 || !wire?.wire) throw Error('请选择一根电线')
    const c = cable(view, wire)
    lines = [c]
    items = c.ends.map((t) => view.byId[t.id])
    if (c.dir) {
      sources.add(c.dir[0])
      targets.add(c.dir[1])
    }
    report = {
      id: wire.id,
      name: wire.name,
      identifier: wire.identifier,
      layer: wire.layer,
      hidden: wire.hidden,
      nodes: wire.nodes,
      ends: c.ends,
      direction: c.dir ?? null,
    }
  }
  const wires = new Set(lines.map((l) => l.id).filter(Boolean))
  const api = {
    mode: trace ? 'trace' : 'wire',
    wires,
    report,
    items,
    rects: [
      ...items.map((e) => e.rect),
      ...lines.flatMap((c) => c.nodes.map(([x, y]) => [x - 8, y + 8, 16, 16])),
    ],
    route: null,
    focus: null,
    animated: lines.some((c) => c.nodes.length > 1 && !c.virtual),
    background(g, v) {
      g.save()
      g.lineJoin = 'round'
      g.beginPath()
      for (const e of v.order) {
        if (!e.wire || !e.nodes?.length || !v.visible(e) || wires.has(e.id)) continue
        g.moveTo(...v.screen(...e.nodes[0]))
        for (const pt of e.nodes.slice(1)) g.lineTo(...v.screen(...pt))
      }
      stroke(g, '#99a4ae50', clamp(1.7 * v.zoom, 1, 4))
      g.restore()
    },
    draw(g, v, time = 0) {
      g.save()
      g.font = 'bold 12px Consolas,"Microsoft YaHei UI",sans-serif'
      g.textBaseline = 'middle'
      g.textAlign = 'left'
      g.lineJoin = g.lineCap = 'round'
      const visible = (c) => !api.route || api.route.wires.includes(c.id)
      for (const c of lines) {
        if (!visible(c) && c.nodes.length) {
          polyline(g, v, c.nodes)
          stroke(g, '#9daaba61', 1.8)
        }
      }
      for (const c of lines) if (visible(c)) paintCable(g, v, c, !trace || api.focus === c.id, time)
      if (api.focus && wires.has(api.focus)) {
        const line = lines.find((c) => c.id === api.focus)
        if (line.nodes.length) {
          polyline(g, v, line.nodes)
          stroke(g, amber, 7)
          paintCable(g, v, line, true, time)
        }
      }
      for (const e of items) {
        if (api.route && !api.route.devices.includes(e.id)) continue
        const src = sources.has(e.id)
        const focus = api.focus === e.id
        const important = src || targets.has(e.id) || focus || !trace
        const terminal = trace ? '' : ' · ' + report.ends.find((t) => t.id === e.id).label
        const text = important || items.length <= 12 ? '#' + e.id + ' ' + e.name + terminal : ''
        tag(g, v, e, text, focus ? amber : src ? mint : targets.has(e.id) ? amber : cyan, important)
      }
      g.restore()
    },
  }
  return api
}

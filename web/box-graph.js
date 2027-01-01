import { spriteImage } from './game-ui.js'
import { clamp } from './math.js'

const font = '"Barotrauma", "Barotrauma CJK", "Microsoft YaHei UI", sans-serif'
const header = 48
const socket = 32
const gold = '#ffd27b'

function frame(g, sprite, x, y, w, h, fallback) {
  const image = spriteImage(sprite)
  if (!image?.naturalWidth) {
    g.fillStyle = fallback
    g.fillRect(x, y, w, h)
    return
  }
  const [t, r, b, l] = sprite.slice
  const sx = [0, l, sprite.width - r, sprite.width]
  const sy = [0, t, sprite.height - b, sprite.height]
  const dx = [x, x + l, x + w - r, x + w]
  const dy = [y, y + t, y + h - b, y + h]
  for (let j = 0; j < 3; j++)
    for (let i = 0; i < 3; i++) {
      const sw = sx[i + 1] - sx[i], sh = sy[j + 1] - sy[j]
      if (sw && sh)
        g.drawImage(image, sx[i], sy[j], sw, sh, dx[i], dy[j], dx[i + 1] - dx[i], dy[j + 1] - dy[j])
    }
}

function block(g, item, key, [x, y], title, bank) {
  const pins = (item.pins || [])
    .filter((p) => !bank || p.direction === key)
    .sort((a, b) => a.displayOrder - b.displayOrder)
  const node = { type: 'node', key, id: item.id, title, x, y: -y, bank, pins: [], item }
  const sides = [-1, 1].map((sign) => {
    const group = pins.filter((p) => ((p.direction === 'output') !== bank) === (sign === 1))
    let width = 0
    g.font = '19px ' + font
    group.forEach((p, i) => {
      const label = p.customLabel ? p.label : p.label.replaceAll('_', ' ')
      const size = Math.min(265, Math.ceil(g.measureText(label).width))
      width = Math.max(width, size + socket + 10)
      node.pins.push({
        type: 'pin', key: item.id + ':' + p.name, node, name: p.name, label, sign, power: p.power,
        dy: (i - (group.length - 1) / 2) * socket, wires: [], size,
      })
    })
    return { width, height: group.length * socket }
  })
  node.w = Math.max(154, sides[0].width + sides[1].width + 64)
  node.h = Math.max(sides[0].height, sides[1].height) + 64
  return node
}

function cable(a, b) {
  const path = new Path2D()
  path.moveTo(a.x, a.y)
  const offset = clamp(Math.abs(a.x - b.x) * 0.44, 50, 320)
  if (b.x > a.x + 30) path.bezierCurveTo(a.x + offset, a.y, b.x - offset, b.y, b.x, b.y)
  else {
    const y = (a.y + b.y) / 2 + (Math.abs(a.y - b.y) < 88 ? 136 : 0)
    const x = (a.x + b.x) / 2
    path.bezierCurveTo(a.x + 148, a.y, a.x + 148, y, x, y)
    path.bezierCurveTo(b.x - 148, y, b.x - 148, b.y, b.x, b.y)
  }
  return path
}

function inside(o, x, y) {
  return Math.abs(x - o.x) <= o.w / 2 && y >= o.y - o.h / 2 - header && y <= o.y + o.h / 2
}

function paintNote(g, note, selected, zoom) {
  const x = note.x - note.w / 2, y = note.y - note.h / 2
  g.save()
  g.fillStyle = note.color
  g.globalAlpha = 0.085
  g.fillRect(x, y, note.w, note.h)
  g.globalAlpha = 0.24
  g.fillRect(x, y - header, note.w, header)
  g.globalAlpha = 1
  g.strokeStyle = selected ? gold : note.color
  g.lineWidth = (selected ? 2 : 1) / zoom
  g.strokeRect(x, y - header, note.w, note.h + header)
  g.font = 'bold 23px ' + font
  g.fillText(note.title, x + 10, y - header / 2, note.w - 20)
  g.beginPath()
  g.rect(x, y, note.w, note.h)
  g.clip()
  g.font = '20px ' + font
  let row = '', top = y + 20
  for (const char of note.text + '\n') {
    if (char === '\n' || g.measureText(row + char).width > note.w - 20) {
      g.fillText(row, x + 10, top)
      top += 26
      row = ''
    }
    if (char !== '\n') row += char
  }
  g.restore()
}

export class BoxGraph {
  constructor(canvas, box, byId, catalog, art, annotate = false) {
    this.g = canvas.getContext('2d')
    this.box = box
    this.art = art
    this.annotate = annotate
    this.prefabs = catalog.prefabs
    const hud = this.prefabs[box.key]?.hud
    const sprite = (name) => hud?.['circuitbox.' + name]?.[0]
    this.parts = {
      frame: catalog.guiStyles?.circuitboxframe?.none?.[0],
      top: catalog.guiStyles?.circuitboxtop?.none?.[0],
      socket: sprite('connectionsprite'),
      screw: sprite('connectionscrewsprite'),
      plug: sprite('wireconnectorsprite'),
    }
    this.images = Object.values(this.parts).map((s) => spriteImage(s)).filter(Boolean)
    const data = box.circuit
    this.nodes = [
      block(this.g, box, 'input', data.input, '输入', true),
      block(this.g, box, 'output', data.output, '输出', true),
    ]
    for (const c of data.components) {
      const item = byId[c.id]
      if (item) this.nodes.push(block(this.g, item, c.id, c.position, c.title, false))
    }
    this.notes = data.notes.map((s) => ({
      ...s, key: 'label:' + s.id, type: 'note', x: s.position[0], y: -s.position[1], w: s.size[0], h: s.size[1],
    }))
    this.ports = new Map(this.nodes.flatMap((n) => n.pins.map((p) => [p.key, p])))
    this.wires = []
    for (const link of data.wires) {
      const a = this.ports.get(link.from?.join(':')), b = this.ports.get(link.to?.join(':'))
      if (!a || !b) continue
      const w = { type: 'wire', key: 'wire:' + link.local, local: link.local, a, b, prefab: link.prefab }
      a.wires.push(w)
      b.wires.push(w)
      this.wires.push(w)
    }
    this.update()
  }

  update() {
    for (const p of this.ports.values()) {
      p.x = p.node.x + p.sign * (p.node.w / 2 - 32)
      p.y = p.node.y + p.dy
    }
    for (const w of this.wires) w.path = cable(w.a, w.b)
  }

  fit(width, height, rect) {
    if (!rect) {
      const all = [...this.nodes, ...this.notes]
      const left = Math.min(...all.map((n) => n.x - n.w / 2))
      const right = Math.max(...all.map((n) => n.x + n.w / 2))
      const top = Math.min(...all.map((n) => n.y - n.h / 2 - header))
      const bottom = Math.max(...all.map((n) => n.y + n.h / 2))
      rect = [left - 48, 48 - top, right - left + 96, bottom - top + 96]
    }
    if (!Array.isArray(rect) || rect.length !== 4 || !rect.every(Number.isFinite) || rect[2] <= 0 || rect[3] <= 0)
      throw Error('电路图范围应为 [左,上,宽,高]')
    const [x, y, w, h] = rect
    return { x: x + w / 2, y: -y + h / 2, zoom: Math.min(width / w, height / h, 2.5) }
  }

  pick(x, y, zoom) {
    for (let i = this.nodes.length - 1; i >= 0; i--) {
      const n = this.nodes[i]
      if (!inside(n, x, y)) continue
      return n.pins.find((p) => Math.abs(x - p.x) <= 23 && Math.abs(y - p.y) <= socket / 2) || n
    }
    const g = this.g
    g.save()
    g.resetTransform()
    g.lineWidth = Math.max(16, 14 / zoom)
    const wire = this.wires.findLast((w) => g.isPointInStroke(w.path, x, y))
    g.restore()
    return wire || this.notes.findLast((note) => inside(note, x, y))
  }

  paint(view, state = {}) {
    const { g, parts, nodes, notes, wires } = this
    const { width, height, zoom, x, y, ratio = 1 } = view
    const { selected, hover, armed, cursor, wire } = state
    const left = x - width / (2 * zoom), top = y - height / (2 * zoom)
    g.setTransform(zoom * ratio, 0, 0, zoom * ratio, -left * zoom * ratio, -top * zoom * ratio)
    g.fillStyle = '#0b1316'
    g.fillRect(left, top, width / zoom, height / zoom)
    const step = zoom < 0.32 ? 128 : zoom < 0.65 ? 64 : 32
    g.lineWidth = 1 / zoom
    g.beginPath()
    for (let i = Math.ceil(left / step) * step; i < left + width / zoom; i += step) {
      g.moveTo(i, top)
      g.lineTo(i, top + height / zoom)
    }
    for (let i = Math.ceil(top / step) * step; i < top + height / zoom; i += step) {
      g.moveTo(left, i)
      g.lineTo(left + width / zoom, i)
    }
    g.strokeStyle = '#263a414d'
    g.stroke()
    g.strokeStyle = '#bb6565'
    g.strokeRect(-4096, -4096, 8192, 8192)
    g.textAlign = 'left'
    g.textBaseline = 'middle'
    for (const note of notes) paintNote(g, note, selected === note || hover === note, zoom)
    const activePin = hover?.type === 'pin' ? hover : armed
    for (const w of wires) {
      const active = selected === w || hover === w || activePin?.wires.includes(w)
      this.drawWire(w.path, w.prefab, active)
    }
    for (const n of nodes) {
      const active = n === selected || n === hover || n === hover?.node
      const l = n.x - n.w / 2, t = n.y - n.h / 2
      frame(g, parts.frame, l, t, n.w, n.h, '#15221e')
      frame(g, parts.top, l, t - header + 1, n.w, header, '#34483d')
      if (active) {
        g.strokeStyle = n === selected ? gold : '#99c7b4'
        g.lineWidth = 2 / zoom
        g.strokeRect(l, t - header, n.w, n.h + header)
      }
      if (!n.bank) this.art.icon(g, this.prefabs[n.item.key], l + 9, t - 42, 36, 36)
      g.font = 'bold ' + clamp(14 / zoom, 24, 34) + 'px ' + font
      g.fillStyle = '#ecdfb1'
      const label = this.annotate && !n.bank ? n.title + '  #' + n.id : n.title
      const inset = n.bank ? 20 : 53
      g.fillText(label, l + inset, t - 23, n.w - inset - 10)
      for (const p of n.pins) this.drawPort(p, hover === p || armed === p, zoom)
    }
    if (armed && cursor) this.drawWire(armed.sign === 1 ? cable(armed, cursor) : cable(cursor, armed), wire, true)
  }

  drawPort(p, active, zoom) {
    const { g, parts } = this
    const x = p.x, y = p.y
    const socketImage = spriteImage(parts.socket), screw = spriteImage(parts.screw)
    if (active) {
      g.fillStyle = '#ffc84988'
      g.beginPath()
      g.arc(x, y, 20, 0, Math.PI * 2)
      g.fill()
    }
    if (socketImage?.naturalWidth) g.drawImage(socketImage, x - 15, y - 15, 30, 30)
    else {
      g.strokeStyle = active ? gold : '#9fc6b4'
      g.lineWidth = 3
      g.beginPath()
      g.arc(x, y, 13, 0, Math.PI * 2)
      g.stroke()
    }
    if (p.wires.length) {
      const plug = spriteImage(parts.plug)
      if (plug?.naturalWidth) {
        g.save()
        g.translate(x, y)
        g.rotate(-p.sign * Math.PI / 2)
        g.drawImage(plug, -14, -15, 28, 54)
        g.restore()
      }
      if (screw?.naturalWidth) g.drawImage(screw, x - 12, y - 12, 24, 24)
    }
    g.font = clamp(12 / zoom, 19, 24) + 'px ' + font
    g.fillStyle = active ? gold : p.power ? '#f89b8f' : '#d7ddc6'
    g.textAlign = p.sign === 1 ? 'right' : 'left'
    g.fillText(p.label, x - p.sign * 23, y, p.size + 5)
    g.textAlign = 'left'
  }

  drawWire(path, key, active) {
    const g = this.g
    const [r, green, b] = this.prefabs[key]?.color || [206, 211, 218]
    g.strokeStyle = active ? gold : '#030709'
    g.lineWidth = active ? 16 : 12
    g.stroke(path)
    g.strokeStyle = `rgb(${r} ${green} ${b})`
    g.lineWidth = 8
    g.stroke(path)
    g.strokeStyle = '#ffffff44'
    g.lineWidth = 2
    g.stroke(path)
  }
}

export async function circuitSnapshot(scene, catalog, options, art, annotate = true) {
  const [key] = options.ids || []
  const id = scene.result?.aliases?.[key] ?? Number(key)
  const byId = Object.fromEntries(scene.entities.map((e) => [e.id, e]))
  const item = byId[id]
  if (!item?.circuit || options.ids.length !== 1) throw Error('请选择一个电路盒')
  const canvas = document.createElement('canvas')
  const width = canvas.width = clamp(+options.width || 1600, 128, 6000)
  const height = canvas.height = clamp(+options.height || 900, 128, 4000)
  const graph = new BoxGraph(canvas, item, byId, catalog, art, annotate)
  const view = { width, height, ...graph.fit(width, height, options.rect) }
  graph.paint(view)
  const failed = new Set()
  await Promise.all([art.ready(), ...graph.images.map((img) => img.decode().catch(() => failed.add(img.src)))])
  graph.paint(view)
  const { x, y, zoom } = view
  const point = (a, b) => [Math.round((a - x) * zoom + width / 2), Math.round((b - y) * zoom + height / 2)]
  const labels = graph.nodes.map((n) => ({
    id: n.id, name: n.title, point: point(n.x, n.y), position: [n.x, -n.y],
    pins: Object.fromEntries(n.pins.map((p) => [p.name, point(p.x, p.y)])),
  }))
  return {
    renderedMode: 'circuit', box: id, revision: scene.revision, labels, width, height, zoom,
    rect: [x - width / (2 * zoom), height / (2 * zoom) - y, width / zoom, height / zoom],
    failed: [...failed, ...art.failed], png: canvas.toDataURL().split(',')[1],
  }
}

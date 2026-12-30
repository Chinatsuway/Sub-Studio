import { esc } from './ui.js'
import { clamp } from './math.js'
import { color } from './art.js'
import { atPin, canMoveEnd, otherEnd, pinOf, pinStatus, pinLabel } from './wiring.js'
import { wireColor } from './routing.js'

export function panelLayout(app, device, width, previous = null) {
  const sides = ['input', 'output'].map((direction) =>
    device.pins.filter((p) => p.direction === direction).sort((a, b) => a.displayOrder - b.displayOrder)
  )
  const wires = (pins) => pins.reduce((sum, p) => sum + p.wires.length, 0)
  const height = Math.max(176, ...sides.flatMap((pins) => [pins.length * 47 + 22, wires(pins) * 30 + 20]))
  const inset = Math.min(86, Math.floor(width * 0.18))
  const sockets = [],
    cables = []
  for (const [side, pins] of sides.entries()) {
    const x = side ? width - inset : inset
    const count = wires(pins)
    let n = 0
    for (const [i, p] of pins.entries()) {
      const y = 11 + ((i + 0.5) * (height - 22)) / pins.length
      const active = atPin(app.connecting, device, p) && !app.connecting?.rewire
      const reason = pinStatus(app, device, p)
      const before = previous?.sockets.find((socket) => socket.p.name === p.name)
      const insertedAt =
        before && p.wires.some((id) => !before.p.wires.includes(id)) ? performance.now() : before?.insertedAt
      sockets.push({ x, y, side, p, reason, active, insertedAt })
      for (const id of p.wires) {
        const wire = app.view.byId[id]
        const peer = otherEnd(wire, device, p)
        const remote = app.view.byId[peer?.id]
        const remotePin = pinOf(app.view, peer)
        const name = remote ? remote.name + ' (' + (remotePin ? pinLabel(remotePin) : peer.pin) + ')' : '未连接'
        const edge = side ? width - 2 : 2
        const across = count === 1 ? y : 18 + ((height - 36) * n) / (count - 1)
        const ey = Math.round(0.92 * across + 0.08 * y)
        const angle = Math.atan2(ey - y, edge - x)
        const length = Math.hypot(ey - y, edge - x)
        cables.push({
          x,
          y,
          side,
          p,
          edge,
          ey,
          id,
          peer,
          name,
          angle,
          length,
          canMove: canMoveEnd(app.view, wire),
          held: app.connecting?.wireId === id && atPin(app.connecting.rewire, device, p),
          tint: wireColor(app, wire?.key, wire),
        })
        n++
      }
    }
  }
  return { width, height, sockets, cables, inset }
}

export function cableAt(layout, button, ev) {
  const direct = layout.cables[button.dataset.cable]
  if (button.matches('.cable-peer')) return direct
  const plug = ev.target.matches('.socket-target i')
  if (!plug && !direct) return
  const rect = layout.canvas.getBoundingClientRect()
  const x = ((ev.clientX - rect.left) * layout.width) / rect.width
  const y = ((ev.clientY - rect.top) * layout.height) / rect.height
  let best = direct,
    distance = Infinity
  for (const c of layout.cables) {
    if (c.held || (plug && c.p.name !== button.dataset.pin)) continue
    const dx = c.edge - c.x,
      dy = c.ey - c.y
    const px = x - c.x,
      py = y - c.y
    const t = clamp((px * dx + py * dy) / (c.length * c.length), 0, 1)
    const d = Math.hypot(px - t * dx, py - t * dy)
    if (d <= distance && (plug || d <= 9)) {
      best = c
      distance = d
    }
  }
  return best
}

export function patchMarkup(device, layout) {
  const { inset } = layout
  const info = '<div class="rack-legend"><output class="truncate"></output></div>'
  const sockets = layout.sockets
    .map(({ y, side, p, reason, active, insertedAt }) => {
      const title = [pinLabel(p), p.name, `${p.wires.length}/${p.maxWires}`, reason].filter(Boolean).join(' · ')
      const inserted = insertedAt !== undefined && performance.now() - insertedAt < 450
      return `<button class="socket-target ${side ? 'output' : 'input'} ${p.power ? 'power' : 'signal'} ${active ? 'armed' : ''} ${inserted ? 'inserted' : ''}"
       style="top:${y}px;${side ? 'right' : 'left'}:${inset - 21}px"
       aria-pressed="${active}" aria-label="${esc(title)}" title="${esc(title)}" data-entity="${device.id}" data-pin="${esc(p.name)}" ${reason ? 'disabled' : ''}>
       <i${layout.cables.some((c) => c.p === p && c.canMove) ? ' class="plug"' : ''}></i><span>${esc(pinLabel(p))}</span></button>`
    })
    .join('')
  const cables = layout.cables
    .map(({ x, y, side, p, ey, id, name, peer, angle, length, canMove, held }, i) => {
      if (held) return ''
      const label = `${name}${peer ? ' #' + peer.id : ''} · 电线 #${id}`
      const attrs = `data-cable="${i}" data-wire="${id}" data-source="${esc(p.name)}" aria-label="${esc(label)}" title="${esc(label)}"`
      return `<button class="cable-span" ${attrs} style="left:${x}px;top:${y}px;width:${length}px;transform:rotate(${angle}rad)" tabindex="-1" ${canMove ? '' : 'disabled'}></button>
      <button class="cable-peer ${side ? 'right' : 'left'}" ${attrs} style="top:${ey}px">
       <span class="truncate">${esc(name)}</span><code>${peer ? '#' + peer.id : '空'}</code></button>`
    })
    .join('')
  return `${info}<div class="rack-scroll"><div class="jack-board" style="height:${layout.height}px;width:${layout.width}px;--pin-inset:${inset}px">
    <canvas class="jack-art" aria-hidden="true"></canvas>${sockets}${cables}</div></div>`
}

function paintCable(g, draw, cable, lit = false) {
  const { x, y, angle, length, tint } = cable
  g.save()
  g.translate(x, y)
  g.rotate(angle - Math.PI / 2)
  g.fillStyle = lit ? '#f7c25c' : '#02030855'
  g.fillRect(-7, 11, 15, length - 11)
  g.fillStyle = lit ? '#fff0bb' : '#c6ccda82'
  g.fillRect(-6, 11, 12, length - 11)
  const wireWidth = lit ? 12 : 11
  if (!draw('wire', -wireWidth / 2, 12, wireWidth, length - 11, color(tint))) {
    g.fillStyle = tint
    g.fillRect(-wireWidth / 2, 12, wireWidth, length - 11)
  }
  draw('plug', -16, -16, 32, 60)
  g.restore()
}

export function paintPanel(app, layout, hot = null, loose = null) {
  const canvas = layout.canvas
  if (!canvas?.isConnected) return
  const { width, height, sockets, cables } = layout
  const art = app.view.art
  const ratio = Math.min(devicePixelRatio, 2)
  if (canvas.width !== Math.ceil(width * ratio) || canvas.height !== Math.ceil(height * ratio)) {
    canvas.width = Math.ceil(width * ratio)
    canvas.height = Math.ceil(height * ratio)
  }
  const g = canvas.getContext('2d')
  g.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0)
  g.clearRect(0, 0, width, height)
  g.imageSmoothingQuality = 'high'
  function draw(part, x, y, w, h, tint) {
    const s = app.catalog.connectors?.[part]
    if (!s) return false
    const image = art.image(s.texture)
    if (!image) return false
    if (tint) g.drawImage(art.tile(image, s, tint, 1).image, x, y, w, h)
    else g.drawImage(image, ...s.src, x, y, w, h)
    return true
  }
  for (const { x, y } of sockets) {
    if (!draw('socket', x - 19, y - 19, 38, 38)) {
      g.strokeStyle = '#8a9294'
      g.lineWidth = 4
      g.fillStyle = '#020506'
      g.beginPath()
      g.arc(x, y, 14, 0, Math.PI * 2)
      g.fill()
      g.stroke()
    }
  }
  const visible = cables.filter((c) => !c.held)
  for (const c of visible) {
    if (c.id === hot) continue
    g.globalAlpha = hot === null ? 1 : 0.42
    paintCable(g, draw, c)
  }
  g.globalAlpha = 1
  if (hot !== null) for (const c of visible) if (c.id === hot) paintCable(g, draw, c, true)
  for (const { x, y, p, side, active } of sockets) {
    if (active && app.connecting) {
      const dx = side ? width - x : -x,
        dy = height - y > height / 2 ? height - y - 16 : 16 - y
      paintCable(g, draw, {
        x,
        y,
        angle: Math.atan2(dy, dx),
        length: Math.hypot(dx, dy),
        tint: wireColor(app, app.connecting.wire),
      })
    }
    if (active || visible.some((c) => c.p === p)) draw('screw', x - 13, y - 13, 26, 26)
  }
  if (loose && app.connecting) {
    const x = clamp(loose[0], 10, width - 10),
      y = clamp(loose[1], 12, height - 10)
    const dx = width / 2 - x,
      dy = height + 6 - y
    paintCable(g, draw, {
      x,
      y,
      angle: Math.atan2(dy, dx),
      length: Math.max(20, Math.hypot(dx, dy)),
      tint: wireColor(app, app.connecting.wire, app.view.byId[app.connecting.wireId]),
    })
    draw('screw', x - 13, y - 13, 26, 26)
  }
}

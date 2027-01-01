import { helpFor } from './property-hints.js'
import { wireChoices } from './wire-palette.js'
import { pinStatus } from './wiring.js'
import { clamp } from './math.js'
import { cableAt, panelLayout, patchMarkup, paintPanel } from './patchboard.js'
import { $, actionBtn, esc, icon, pickOptions, popup } from './ui.js'
import { inventorySlots } from './inventory.js'
import { mountCircuit } from './circuit-editor.js'
import { instrumentKind, mountInstrument, updateInstruments } from './instruments.js'

export { instrumentKind }

export function usableInventory(e) {
  return !e?.circuit && e?.containers?.some((c) => c.capacity && c.drawInventory && c.allowDragAndDrop)
}

export function canOpenDevice(e) {
  return !!(e && !e.wire && (e.circuit || usableInventory(e) || e.pins?.length || instrumentKind(e)))
}

export function deviceTarget(app, hits) {
  const wiring = app.view.mode === 'wires' || app.toolName === 'wire'
  return (wiring && hits.find((e) => e.pins?.length)) || hits.find(canOpenDevice)
}

function preferredPane(app, e) {
  if ((app.view.mode === 'wires' || app.toolName === 'wire') && e.pins?.length) return 'pins'
  if (e.circuit) return 'circuit'
  if (instrumentKind(e)) return 'control'
  return usableInventory(e) ? 'inventory' : 'pins'
}

function availablePeer(app, item, id) {
  const other = app.view.byId[id]
  return other && other !== item && canOpenDevice(other) && app.view.selectable(other)
}

export function openDevicePair(app, a, b, pane) {
  if (!canOpenDevice(a) || !app.view.selectable(a) || !availablePeer(app, a, b?.id)) return
  app.select([a.id], {
    device: { id: a.id, pane: pane || preferredPane(app, a), peerId: b.id, peerPane: preferredPane(app, b) },
  })
  app.view.canvas.focus({ preventScroll: true })
}

export function openDevice(app, e, tab) {
  if (!canOpenDevice(e) || !app.view.selectable(e)) return
  const pane = tab || preferredPane(app, e)
  const other = e.sideBySide?.find((id) => availablePeer(app, e, id))
  if (other != null) return openDevicePair(app, e, app.view.byId[other], pane)
  app.select([e.id], { device: { id: e.id, pane } })
  app.view.canvas.focus({ preventScroll: true })
}

function partners(app, item) {
  const peers = new Map()
  function add(id, kind) {
    if (availablePeer(app, item, id) && !peers.has(id)) peers.set(id, kind)
  }
  for (const id of item.links) add(id, 'link')
  for (const pin of item.pins) {
    for (const wireId of pin.wires) {
      for (const end of app.view.byId[wireId]?.endpoints || []) add(end.id, pin.power ? 'zap' : 'cable')
    }
  }
  return peers
}

function choosePeer(app, anchor) {
  const device = app.device
  const item = app.view.byId[device.id]
  const rows = []
  for (const [id, glyph] of partners(app, item)) {
    const peer = app.view.byId[id]
    rows.push([`pair-${id}`, glyph, `${peer.name}  #${id}`, '', id === device.peerId])
  }
  const command = (key) => openDevicePair(app, item, app.view.byId[+key.slice(5)], device.pane)
  if (rows.length === 1) return command(rows[0][0])
  const b = anchor.getBoundingClientRect()
  popup(anchor, rows, { title: '并排查看', x: b.left, y: b.bottom + 4, command })
}
export function closeDevice(app) {
  app.select([], { keepTab: true })
  app.view.canvas.focus({ preventScroll: true })
}

export function terminal(view, t) {
  return `<button class="terminal" data-select="${t.id}">#${t.id} ${esc(view.byId[t.id]?.name)} · ${esc(t.pin)}</button>`
}

export function connections(app, e) {
  if (!e.pins?.length) return ''
  const view = app.view
  const start = app.connecting
  const wires = wireChoices(app.catalog)
  const picker = `<label class="property" ${helpFor('Palette', 'Wire')}><span class="key">线缆类型</span><select id="wire-type" ${start?.rewire ? 'disabled' : ''} aria-label="线缆类型"><option value="">自动配色</option>${pickOptions(
    Object.fromEntries(wires.map((p) => [p.identifier, p.name])),
    start?.rewire ? start.wire : app.wireColor
  )}</select></label>`
  const pins = e.pins
    .map((p) => {
      const active = !start?.rewire && start?.id === e.id && start.pin === p.name
      const reason = pinStatus(app, e, p)
      const title = [...new Set([p.label, p.name, reason].filter(Boolean))].join(' · ')
      const attached = p.wires
        .map(
          (n) =>
            `<div class="row wire-link"><button data-select="${n}" title="查看电线 #${n}">${icon('cable', 14)}#${n}</button>${(
              view.byId[n]?.endpoints || []
            )
              .filter((t) => t.id !== e.id || t.pin !== p.name)
              .map((t) => terminal(view, t))
              .join(
                ''
              )}<button data-entity="${e.id}" data-disconnect="${n}" title="断开并删除电线">${icon('unlink', 14)}</button></div>`
        )
        .join('')
      return `<div class="port">
      <div class="pin-row">
        <button title="${esc(title)}" class="${active ? 'active' : ''}" ${reason ? 'disabled' : ''} data-entity="${e.id}" data-pin="${esc(p.name)}">
          ${icon(p.power ? 'zap' : p.direction === 'output' ? 'arrow-right' : 'arrow-left', 15)}<span class="truncate">${esc(p.label || p.name)}</span>
          <code>${p.wires.length}/${p.maxWires}</code></button>
      </div>
      ${attached ? `<div>${attached}</div>` : ''}
    </div>`
    })
    .join('')
  return picker + pins
}

function position(app, x, y) {
  const root = $('#device')
  const w = root.offsetWidth
  const left = clamp(Math.round(x), 6, innerWidth - w - 6)
  const top = clamp(Math.round(y), 6, innerHeight - 125)
  app.devicePosition = [left, top]
  root.style.left = left + 'px'
  root.style.top = top + 'px'
  root.style.setProperty('--space', innerHeight - top - 8 + 'px')
  root.style.setProperty('--peer-left', clamp(left - 7, 0, 202) + 'px')
  root.style.setProperty('--peer-right', clamp(innerWidth - w - left - 7, 0, 202) + 'px')
  root.classList.toggle('edge-left', left < 96)
  root.classList.toggle('edge-right', innerWidth - w - left < 96)
  root.classList.toggle('tight-left', left < 52)
  root.classList.toggle('tight-right', innerWidth - w - left < 52)
}

function instrumentTab(pane, name, text, glyph) {
  return `<button data-device="${name}" aria-pressed="${pane === name}" title="${text}" aria-label="${text}">${icon(glyph, 14)}<span>${text}</span></button>`
}

function createUnit() {
  const unit = document.createElement('article')
  unit.className = 'device-unit'
  return unit
}

function renderUnit(unit, app, e, pane, peer, previous) {
  unit.dataset.deviceId = e.id
  unit.dataset.pane = pane
  const kind = instrumentKind(e)
  unit.local = previous?.local ?? {}
  const slots = usableInventory(e)
  const wired = !!e.pins?.length
  const tabs = [
    e.circuit && instrumentTab(pane, 'circuit', '电路', 'cpu'),
    kind && instrumentTab(pane, 'control', '仪表', 'sliders-horizontal'),
    wired && instrumentTab(pane, 'pins', '接线', 'cable'),
    slots && instrumentTab(pane, 'inventory', '库存', 'box'),
  ].filter(Boolean)
  const pairing = !peer && partners(app, e)
  const canPair = pairing && (pairing.size > 1 || (pairing.size && !pairing.has(app.device.peerId)))
  const title = peer ? 'device-peer-title' : 'device-title'
  unit.setAttribute('aria-labelledby', title)
  unit.innerHTML = `<div class="device-grip" title="${esc(e.name)} #${e.id}">
    <strong id="${title}" class="truncate">${esc(e.name)}</strong><code>#${e.id}</code>
    <i aria-hidden="true"></i>${tabs.length > 1 ? tabs.join('') : ''}
    ${canPair ? `<button data-device-pair title="并排查看关联设备" aria-label="并排查看关联设备">${icon('panel-right', 16)}<span>并排</span></button>` : ''}
    ${peer ? `<button data-unpair title="取消并排" aria-label="取消并排">${icon('x', 16)}</button>` : actionBtn('device-close', 'x', '', '关闭设备 (E)')}
  </div>`
  if (pane === 'circuit') mountCircuit(unit, app, e)
  else if (pane === 'control') mountInstrument(unit, app, e, previous?.instrument)
  else if (pane === 'inventory') {
    unit.insertAdjacentHTML(
      'beforeend',
      `<div class="locker-scroll scroll">${inventorySlots(e, app.view, true, unit.local.dense)}</div>`
    )
    unit.local.dense = unit.querySelector('.inventory').classList.contains('compact-slots')
  } else {
    const layout = panelLayout(app, e, unit.clientWidth, previous?.layout)
    unit.layout = layout
    unit.insertAdjacentHTML('beforeend', patchMarkup(e, layout))
    layout.canvas = unit.querySelector('canvas.jack-art')
    paintPanel(app, layout)
    if (app.view.art.pending.size) app.view.art.ready().then(() => paintPanel(app, layout))
  }
  if (previous?.pane === pane) unit.lastElementChild.scrollTop = previous.scroll
  unit.lastElementChild.onscroll = app.requestIcons
}

export function renderDevice(app) {
  const root = $('#device')
  for (const unit of root.children) unit.dispose?.()
  const state = app.device
  const e = state && app.view.byId[state.id]
  if (!e) {
    root.hidden = true
    root.replaceChildren()
    return
  }
  const peer = availablePeer(app, e, state.peerId) && app.view.byId[state.peerId]
  if (!peer) {
    delete state.peerId
    delete state.peerPane
  }
  const keep = !root.hidden && +root.dataset.entity === e.id && root.dataset.pane === state.pane
  const slider = root.querySelector('[data-adjust]:focus')
  const focusedId = slider?.closest('[data-device-id]').dataset.deviceId
  const previous = new Map(
    [...root.querySelectorAll('[data-device-id]')].map((unit) => [
      +unit.dataset.deviceId,
      {
        layout: unit.layout,
        local: unit.local,
        pane: unit.dataset.pane,
        scroll: unit.lastElementChild.scrollTop,
        instrument: unit.querySelector('.instrument'),
      },
    ])
  )
  root.dataset.entity = e.id
  root.dataset.pane = state.pane
  root.classList.toggle('device-enter', !keep)
  root.classList.toggle('paired', !!peer)
  root.classList.toggle('routing', !!app.connecting)
  root.hidden = app.view.mode === 'clean'
  if (root.hidden) return
  const dimensions = (item, pane) => {
    if (pane === 'circuit') return clamp(innerWidth * 0.78, 900, 1590)
    if (pane === 'pins') return clamp(innerWidth * 0.295, 468, 535)
    if (pane === 'inventory') return clamp(innerWidth * 0.29, 432, 576)
    const kind = instrumentKind(item)
    if (kind === 'reactor' || kind === 'reactorbase') return clamp(innerWidth * 0.53, 785, 990)
    if (kind === 'sonar' || kind === 'steering') return clamp(innerWidth * 0.46, 630, 855)
    if (kind === 'minimap') return clamp(innerWidth * 0.34, 468, 710)
    if (['deconstructor', 'fabricator'].includes(kind)) return clamp(innerWidth * 0.405, 576, 790)
    if (kind === 'powercontainer') return clamp(innerWidth * 0.24, 388, 512)
    if (kind === 'powerdistributor') return clamp(innerWidth * 0.324, 490, 648)
    return clamp(innerWidth * 0.265, 422, 555)
  }
  const a = dimensions(e, state.pane),
    b = peer ? dimensions(peer, state.peerPane) : 0
  root.style.width = (peer && innerWidth > 700 ? a + b + 8 : Math.max(a, b)) + 'px'
  root.style.maxWidth = innerWidth - 20 + 'px'
  const columns = peer ? [createUnit(), createUnit()] : [createUnit()]
  root.replaceChildren(...columns)
  if (peer && innerWidth > 700) {
    const available = root.clientWidth - 8
    const min = Math.min(327, available / 2)
    const share = clamp((available * a) / (a + b), min, available - min)
    columns[0].style.flex = '0 0 ' + Math.floor(share) + 'px'
  }
  renderUnit(columns[0], app, e, state.pane, false, previous.get(e.id))
  if (peer) renderUnit(columns[1], app, peer, state.peerPane, true, previous.get(peer.id))
  if (root.anchor) position(app, ...root.anchor)
  else {
    root.style.removeProperty('--space')
    position(app, (innerWidth - root.offsetWidth) / 2, (innerHeight - root.offsetHeight) / 2)
  }
  updateInstruments(app)
  if (slider)
    root
      .querySelector(`[data-device-id="${focusedId}"] [data-adjust="${slider.dataset.adjust}"]`)
      ?.focus({ preventScroll: true })
  app.requestIcons()
}

export function initDevice(app) {
  const root = $('#device')
  let drag,
    skipClick = false
  const board = app.view.canvas
  function endDrag() {
    if (!drag) return
    if (root.hasPointerCapture(drag.id)) root.releasePointerCapture(drag.id)
    drag = null
    app.movingDevice = false
    root.classList.remove('moving')
    root.querySelector('.socket-target.drop')?.classList.remove('drop')
  }
  function startEndpoint(d) {
    if (d.wire != null) app.liftWire(d.device, d.pin, d.wire)
    else return app.pin(d.device, d.pin)
  }
  root.addEventListener('dblclick', (ev) => {
    if (ev.target.closest('.device-grip') && !ev.target.closest('button')) {
      root.anchor = null
      renderDevice(app)
    }
  })
  root.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0 || app.busy) return
    skipClick = false
    const b = ev.target.closest('button')
    const grip = ev.target.closest('.device-grip') && !b
    if (!grip && (!b || app.connecting || (b.dataset.pin === undefined && b.dataset.cable === undefined)))
      return
    const unit = ev.target.closest('[data-device-id]')
    const cable = grip ? undefined : cableAt(unit.layout, b, ev)
    if (cable ? !cable.canMove : b?.disabled) return
    drag = {
      id: ev.pointerId,
      x: ev.clientX,
      y: ev.clientY,
      grip,
      pos: app.devicePosition,
      device: +unit.dataset.deviceId,
      pin: cable?.p.name ?? b?.dataset.pin,
      wire: cable?.id,
      revision: app.scene.revision,
    }
    if (grip) {
      ev.preventDefault()
      root.setPointerCapture(ev.pointerId)
      app.movingDevice = true
      root.classList.add('moving')
    }
  })
  window.addEventListener('pointermove', (ev) => {
    if (!drag || ev.pointerId !== drag.id) return
    const dx = ev.clientX - drag.x,
      dy = ev.clientY - drag.y
    if (drag.grip) {
      position(app, drag.pos[0] + dx, drag.pos[1] + dy)
      root.anchor = app.devicePosition
      return
    }
    if (!drag.moved) {
      if (Math.hypot(dx, dy) < 5) return
      if (drag.revision !== app.scene.revision || ![app.device?.id, app.device?.peerId].includes(drag.device))
        return endDrag()
      drag.moved = true
      skipClick = true
      root.setPointerCapture(ev.pointerId)
      app.run(() => startEndpoint(drag))
    }
    const target = document.elementFromPoint(ev.clientX, ev.clientY)
    app.routePointer(target === board ? ev : null)
    root.querySelector('.socket-target.drop')?.classList.remove('drop')
    const socket = target?.closest('.socket-target:not(:disabled)')
    if (socket) socket.classList.add('drop')
    for (const unit of root.querySelectorAll('[data-device-id]')) {
      if (!unit.layout) continue
      const r = unit.layout.canvas.getBoundingClientRect()
      const pos = [ev.clientX - r.left, ev.clientY - r.top]
      paintPanel(app, unit.layout, null, unit.contains(target) ? pos : null)
    }
  })
  window.addEventListener('pointerup', (ev) =>
    app.run(async () => {
      if (!drag || ev.pointerId !== drag.id) return
      const d = drag
      endDrag()
      if (d.grip || !d.moved || !app.connecting) return
      const under = document.elementFromPoint(ev.clientX, ev.clientY)
      const socket = under?.closest('.socket-target')
      if (socket && !socket.disabled) return app.pin(+socket.dataset.entity, socket.dataset.pin)
      if (under === board) {
        const r = board.getBoundingClientRect()
        const target = deviceTarget(app, app.view.pick(ev.clientX - r.left, ev.clientY - r.top))
        if (target?.pins?.length && target.id !== d.device) openDevice(app, target, 'pins')
        else
          for (const unit of root.querySelectorAll('[data-device-id]'))
            if (unit.layout) paintPanel(app, unit.layout)
        return
      }
      app.cancelWire()
    })
  )
  function abort() {
    if (!drag) return
    const cancel = drag.moved && app.connecting
    endDrag()
    if (cancel) app.cancelWire()
  }
  window.addEventListener('pointercancel', abort)
  window.addEventListener('blur', abort)
  window.addEventListener(
    'keydown',
    (ev) => {
      if (ev.key !== 'Escape' || !drag?.moved) return
      ev.preventDefault()
      ev.stopPropagation()
      abort()
    },
    true
  )
  root.addEventListener('click', (ev) =>
    app.run(async () => {
      if (skipClick) {
        skipClick = false
        return
      }
      const b = ev.target.closest('button')
      if (!b || b.disabled) return
      const d = b.dataset
      const unit = b.closest('[data-device-id]')
      if (d.devicePair !== undefined) return choosePeer(app, b)
      if (d.unpair !== undefined || d.device || d.signalPort) {
        const { id, pane } = app.device
        const tab = +unit.dataset.deviceId === id ? 'pane' : 'peerPane'
        const device = d.unpair !== undefined ? { id, pane } : { ...app.device, [tab]: d.device || 'pins' }
        app.select([id], { device, keepTab: true })
        const socket =
          d.signalPort &&
          root.querySelector(`[data-device-id="${unit.dataset.deviceId}"] [data-pin="${d.signalPort}"]`)
        if (socket) {
          socket.scrollIntoView({ block: 'nearest' })
          socket.classList.add('inserted')
        }
        const focus = socket && !socket.disabled ? socket : board
        focus.focus({ preventScroll: true })
        return
      }
      if (d.pin !== undefined) return app.pin(+d.entity, d.pin)
      if (d.stow) return app.stow(+d.stow, +d.index, +d.slot)
      if (d.cable !== undefined) {
        const cable = cableAt(unit.layout, b, ev)
        if (b.matches('.cable-peer') && cable.peer) {
          const target = app.view.byId[cable.peer.id]
          if (target && app.view.selectable(target)) {
            if (app.device.peerId && +unit.dataset.deviceId !== target.id) {
              const id = +unit.dataset.deviceId
              const left = app.device.id === id ? id : target.id
              const right = left === id ? target.id : id
              app.select([left], { device: { id: left, pane: 'pins', peerId: right, peerPane: 'pins' } })
            } else openDevice(app, target, 'pins')
          }
        } else if (cable.canMove && !app.connecting)
          app.liftWire(+unit.dataset.deviceId, cable.p.name, cable.id)
      }
    })
  )
  function highlight(hit, ev) {
    const unit = hit.closest('[data-device-id]')
    if (!unit?.layout || drag) return
    const cable = ev && cableAt(unit.layout, hit.closest('button'), ev)
    if (unit.highlightedCable === cable) return
    unit.highlightedCable = cable
    unit.querySelector('.rack-legend output').textContent = cable
      ? cable.name + (cable.peer ? '  #' + cable.peer.id : '')
      : ''
    for (const tag of root.querySelectorAll('.cable-peer'))
      tag.classList.toggle('lit', cable?.id === +tag.dataset.wire)
    app.view.hover = cable?.id ?? null
    for (const panel of root.querySelectorAll('[data-device-id]'))
      if (panel.layout) paintPanel(app, panel.layout, cable?.id ?? null)
    app.draw()
  }
  root.addEventListener('focusin', (ev) => {
    if (ev.target.matches('.cable-peer')) highlight(ev.target, ev)
  })
  root.addEventListener('focusout', (ev) => {
    if (ev.target.matches('.cable-peer')) highlight(ev.target)
  })
  root.addEventListener('pointerover', (ev) => {
    const pin = ev.target.closest('.socket-target:not(:disabled,.armed)')
    if (pin && app.connecting && !drag && !pin.contains(ev.relatedTarget)) {
      const { layout } = pin.closest('[data-device-id]')
      const port = layout.sockets.find((s) => s.p.name === pin.dataset.pin)
      paintPanel(app, layout, null, [port.x, port.y])
    }
  })
  root.addEventListener('pointermove', (ev) => {
    if (app.connecting || drag) return
    const hit = ev.target.closest('[data-cable], .socket-target i')
    if (hit) highlight(hit, ev)
  })
  root.addEventListener('pointerout', (ev) => {
    const pin = ev.target.closest('.socket-target')
    if (pin && app.connecting && !drag && !pin.contains(ev.relatedTarget))
      paintPanel(app, pin.closest('[data-device-id]').layout)
    const hit = ev.target.closest('[data-cable], .socket-target i')
    if (hit && !hit.contains(ev.relatedTarget)) highlight(hit)
  })
  const wireType = 'application/x-substudio-wire'
  root.addEventListener('dragover', (ev) => {
    const pin = ev.target.closest('[data-pin]')
    if (!pin || !ev.dataTransfer.types.includes(wireType)) return
    ev.preventDefault()
    ev.dataTransfer.dropEffect = pin.disabled || app.connecting?.rewire ? 'none' : 'copy'
    if (!pin.disabled) pin.classList.add('drop')
  })
  root.addEventListener('dragleave', (ev) => {
    const pin = ev.target.closest('[data-pin]')
    if (pin && !pin.contains(ev.relatedTarget)) pin.classList.remove('drop')
  })
  root.addEventListener('drop', (ev) =>
    app.run(async () => {
      const pin = ev.target.closest('[data-pin]')
      const key = ev.dataTransfer.getData(wireType)
      if (!pin || !key) return
      ev.preventDefault()
      pin.classList.remove('drop')
      if (pin.disabled || app.connecting?.rewire) return
      app.chooseWire(key)
      await app.pin(+pin.dataset.entity, pin.dataset.pin)
    })
  )
  window.addEventListener('resize', () => {
    if (app.device) renderDevice(app)
  })
}

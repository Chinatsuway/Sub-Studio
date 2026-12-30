import { turretPose } from './art.js'
import { componentAttrs, gameSprite, itemSprite } from './game-ui.js'
import { esc } from './ui.js'
import { clamp } from './math.js'

const sprite = (s, cls, style = '') =>
  s
    ? `<img class="${cls}" src="${esc(s.url)}" ${style ? `style="${style}"` : ''} alt="" draggable="false">`
    : ''
const enabled = (value) => !/^(false|0)$/i.test(value)
const selectable = (e) =>
  !e.disabled && !e.hidden && !/^(true|1)$/i.test(e.attrs.NonInteractable ?? e.attrs.noninteractable)

function hullOutline(view) {
  const points = []
  for (const e of view.order) {
    if (e.kind !== 'Structure' || !view.prefabs[e.key]?.hasBody) continue
    const [x, y, w, h] = e.rect,
      a = (Number(e.attrs.Rotation || e.attrs.rotation || 0) * Math.PI) / 180
    const c = Math.cos(a),
      s = Math.sin(a)
    for (const dx of [-w / 2, w / 2])
      for (const dy of [-h / 2, h / 2]) points.push([x + w / 2 + dx * c - dy * s, -y + h / 2 + dx * s + dy * c])
  }
  if (!points.length)
    for (const {
      rect: [x, y, w, h],
    } of view.rooms)
      points.push([x, -y], [x + w, -y], [x + w, h - y], [x, h - y])
  if (points.length < 3) return []
  points.sort((a, b) => a[0] - b[0] || a[1] - b[1])
  const boundary = (seq) => {
    const out = []
    for (const p of seq) {
      while (out.length >= 2) {
        const a = out.at(-2),
          b = out.at(-1)
        if ((b[0] - a[0]) * (p[1] - a[1]) > (b[1] - a[1]) * (p[0] - a[0])) break
        out.pop()
      }
      out.push(p)
    }
    return out.slice(0, -1)
  }
  const cx = (points[0][0] + points.at(-1)[0]) / 2
  const ys = points.map((p) => p[1]),
    cy = (Math.min(...ys) + Math.max(...ys)) / 2
  return [...boundary(points), ...boundary(points.reverse())].map(([x, y]) => [x - cx, y - cy])
}

function ownVessel(view, e) {
  const line = itemSprite(e, 'sonar.linesprite')
  const points = hullOutline(view)
  if (!line) return ''
  return points
    .map(([x, y], i) => {
      const [x2, y2] = points[(i + 1) % points.length]
      const length = Math.hypot(x2 - x, y2 - y),
        angle = Math.atan2(y2 - y, x2 - x)
      return `<img src="${esc(line.url)}" alt="" draggable="false" style="left:${x}px;top:${y}px;width:${length + 0.8}px;rotate:${angle}rad">`
    })
    .join('')
}

function sonarFace(e, helm) {
  const art = (name, cls, i = 0) => sprite(itemSprite(e, 'sonar.' + name, i), cls)
  return `<div class="sonar-display" ${helm ? 'data-steer role="application" aria-label="操舵"' : 'aria-label="声呐"'} >
    ${art('screenbackground', 'sonar-layer')}
    ${art('directionalpingbackground', 'sonar-layer sonar-direction')}
    <div class="sonar-fan sonar-direction">
      ${[0, 1, 2].map((i) => art('directionalpingbutton', 'ping-handle ph' + i, i)).join('')}
      <i></i><i></i>
    </div>
    <div class="sonar-field">
      <div class="sonar-wave">
        ${art('pingcircle', 'sonar-radial')}
        ${art('directionalpingcircle', 'sonar-direction')}
      </div>
      <div class="sonar-vessel"></div>
    </div>
    ${art('screenoverlay', 'sonar-layer sonar-bezel')}
    ${
      helm
        ? `<div class="helm-directions">${sprite(itemSprite(e, 'steering.steeringindicator'), 'helm-command')}
      ${sprite(itemSprite(e, 'steering.steeringindicator'), 'helm-request')}
      ${sprite(itemSprite(e, 'steering.maintainposoriginindicator'), 'helm-center')}
      ${sprite(itemSprite(e, 'steering.maintainposindicator'), 'helm-point')}
      <i class="helm-mark"></i></div>`
        : ''
    }
  </div>`
}

function mode(name, a, b) {
  return `<button type="button" class="nav-switch" data-nav-switch="${name}" aria-pressed="false" aria-label="${a} / ${b}">
    <i></i><span><b>${a}</b><b>${b}</b></span></button>`
}

export function helmScreen(e, helm) {
  const hasSonar = e.components.some((c) => c.name.toLowerCase() === 'sonar')
  return `<div class="navigation-hud ${helm ? 'with-helm' : 'sonar-only'}">
    ${sonarFace(e, helm)}
    <div class="nav-rack">
      ${
        hasSonar
          ? `<div class="nav-unit sonar-controls">
        ${mode('ping', '被动声呐', '主动声呐')}
        <label class="nav-zoom"><span>缩放</span><input type="range" min="1" max="4" step="0.05" value="1" data-nav-zoom aria-label="声呐缩放"></label>
        <button type="button" data-nav-switch="direction" aria-pressed="false"><i></i>定向脉冲</button>
      </div>`
          : ''
      }
      ${
        helm
          ? `<div class="nav-unit helm-controls">
        ${mode('pilot', '手动驾驶', '自动驾驶')}
        <div class="nav-pilot">
          <button type="button" data-hold><i></i>保持当前位置</button>
        </div>
      </div>
      <div class="nav-unit nav-telemetry">
        <div><span>下潜速度</span><small>千米/时</small><output>0.0</output></div>
        <div><span>速度</span><small>千米/时</small><output>0.0</output></div>
        <div><span>深度</span><small>米</small><output>0</output></div>
      </div>`
          : ''
      }
    </div>
  </div>`
}

function aim(node, x, y, manual) {
  const x2 = (x / 100) ** 2,
    y2 = (y / 100) ** 2,
    sum = x2 + y2
  const dist = 100 * Math.sqrt(Math.max(0, sum - x2 * y2)),
    angle = Math.atan2(-y, x)
  const length = Math.min(dist, node.clientWidth * 0.4)
  const arrow = node.querySelector(manual ? '.helm-request' : '.helm-command')
  if (arrow) {
    arrow.style.width = length * (manual ? 1 : 0.9) + 'px'
    arrow.style.rotate = angle + 'rad'
  }
  if (manual) {
    const mark = node.querySelector('.helm-mark')
    mark.style.left = `calc(50% + ${Math.cos(angle) * length}px)`
    mark.style.top = `calc(50% + ${Math.sin(angle) * length}px)`
  }
}

function setupHelm(root, app, e, local) {
  const display = root.querySelector('.sonar-display')
  const steer = display.hasAttribute('data-steer')
  const zoom = root.querySelector('[data-nav-zoom]')
  const sonar = componentAttrs(e, 'sonar')
  const handle = itemSprite(e, 'sonar.directionalpingbutton')
  const background = itemSprite(e, 'sonar.screenbackground')
  const ringStart = handle && background ? 0.5 - handle.width / background.width : 0.5
  const range = +sonar.range || 10000
  const state = (local.helm ??= {
    ping: false,
    direction: false,
    directionAngle: 0,
    zoom: clamp(+sonar.zoom || 1, 1, 4),
    pilot: false,
    stick: [0, 0],
    marker: [0, 0],
  })
  if (sonar.detectsubmarinewalls?.toLowerCase() !== 'true')
    display.querySelector('.sonar-vessel').innerHTML = ownVessel(app.view, e)
  function refresh() {
    root.classList.toggle('nav-transmit', state.ping)
    root.classList.toggle('nav-directional', state.direction)
    root.classList.toggle('nav-auto', state.pilot)
    root.style.setProperty('--sonar-angle', state.directionAngle + 'rad')
    root.style.setProperty('--sonar-zoom', state.zoom)
    if (zoom) zoom.value = state.zoom
    for (const el of root.querySelectorAll('[data-nav-switch]'))
      el.setAttribute('aria-pressed', String(state[el.dataset.navSwitch]))
    if (steer) {
      const hold = root.querySelector('[data-hold]')
      hold.disabled = !state.pilot
      hold.setAttribute('aria-pressed', String(state.pilot))
      aim(display, ...state.stick, true)
      aim(display, ...state.stick, false)
      const mark = root.querySelector('.helm-point')
      if (mark) {
        const [x, y] = state.marker
        const scale = Math.min(state.zoom, 0.4 / Math.hypot(x, y))
        mark.style.left = 50 + x * scale * 100 + '%'
        mark.style.top = 50 - y * scale * 100 + '%'
      }
    }
    resize()
  }
  function resize() {
    const scale = (display.clientWidth * 0.4 * state.zoom) / range
    const hull = display.querySelector('.sonar-vessel')
    hull.style.transform = `scale(${scale})`
    hull.style.setProperty('--sonar-pen', 1.5 / scale + 'px')
  }
  root.addEventListener('click', (ev) => {
    const b = ev.target.closest('button')
    if (!b) return
    const toggle = b.dataset.navSwitch
    if (toggle === 'pilot' || b.hasAttribute('data-hold')) {
      state.pilot = !state.pilot
      state.marker = [0, 0]
    } else if (toggle === 'direction') state.direction = !state.direction
    else if (toggle === 'ping') state.ping = !state.ping
    else return
    refresh()
  })
  if (zoom)
    zoom.oninput = () => {
      state.zoom = zoom.valueAsNumber
      refresh()
    }
  display.onwheel = (ev) => {
    if (!zoom) return
    ev.preventDefault()
    state.zoom = clamp(state.zoom - (ev.deltaY * 3) / 1000, 1, 4)
    refresh()
  }
  const cursor = (ev) => {
    const rect = display.getBoundingClientRect()
    return [(ev.clientX - rect.left) / rect.width - 0.5, 0.5 - (ev.clientY - rect.top) / rect.height]
  }
  function overHandle(ev) {
    if (!state.direction) return false
    const [x, y] = cursor(ev)
    const r = Math.hypot(x, y)
    return (
      r >= ringStart && r < 0.5 && Math.cos(Math.atan2(-y, x) - state.directionAngle) > Math.cos(Math.PI / 12)
    )
  }
  function point(ev) {
    const [x, y] = cursor(ev)
    if (display.classList.contains('aiming')) {
      state.directionAngle = Math.atan2(-y, x)
      root.style.setProperty('--sonar-angle', state.directionAngle + 'rad')
      return
    }
    if (Math.hypot(x, y) >= 0.5) return
    if (state.pilot) {
      state.marker = [x / state.zoom, y / state.zoom]
      refresh()
    } else {
      state.stick = [x, y].map((n) => Math.round(clamp(n * display.clientWidth, -100, 100)))
      aim(display, ...state.stick, true)
    }
  }
  display.onpointerdown = (ev) => {
    const distance = Math.hypot(...cursor(ev))
    if (ev.button !== 0) return
    const rotate = overHandle(ev)
    if (!rotate && (!steer || distance >= ringStart)) return
    ev.preventDefault()
    display.classList.toggle('aiming', rotate)
    display.classList.add('adjusting')
    display.setPointerCapture(ev.pointerId)
    point(ev)
  }
  display.onpointermove = (ev) => {
    if (display.hasPointerCapture(ev.pointerId)) point(ev)
    else display.classList.toggle('over-ring', overHandle(ev))
  }
  display.onpointerup = (ev) => {
    if (display.hasPointerCapture(ev.pointerId)) point(ev)
  }
  display.onlostpointercapture = () => {
    display.classList.remove('adjusting', 'aiming')
    if (steer) aim(display, ...state.stick, false)
  }
  display.onpointerleave = () => display.classList.remove('over-ring')
  refresh()
}

const mapModes = [
  ['HullStatus', '舱室状态', 'enablehullstatus'],
  ['ElectricalView', '电力系统', 'enableelectricalview'],
  ['ItemFinder', '查找物品', 'enableitemfinder'],
]

function deckProjector(view) {
  const [x, y, w, h] = view.scene.monitorBounds ?? view.scene.bounds
  const scale = 0.9 * Math.min(1000 / Math.max(1, w), 430 / Math.max(1, h))
  const left = 500 - (x + w / 2) * scale,
    top = 215 + (y - h / 2) * scale
  const point = ([x, y, w, h]) => [left + (x + w / 2) * scale, top - (y - h / 2) * scale]
  const size = (w, h) => `width:${(w * scale) / 10}%;height:${(h * scale) / 4.3}%;`
  function style(rect, center = false) {
    const [x, y, w, h] = rect
    const [sx, sy] = center ? point(rect) : [left + x * scale, top - y * scale]
    return `left:${sx / 10}%;top:${sy / 4.3}%;` + (center ? '' : size(w, h))
  }
  return { left, top, scale, style, size }
}

async function drawDeck(canvas, view, projection) {
  const { left, top, scale } = projection
  const g = canvas.getContext('2d', { willReadFrequently: true })
  const entities = view.order.filter((e) => {
    if (e.hidden || e.disabled || e.wire) return false
    const prefab = view.prefabs[e.key]
    return e.kind === 'Structure' ? !prefab?.platform : e.kind === 'Item' && !prefab?.pickable
  })
  const paint = () => {
    g.setTransform(1, 0, 0, 1, 0, 0)
    g.clearRect(0, 0, canvas.width, canvas.height)
    g.scale(canvas.width / 1000, canvas.height / 430)
    g.translate(left, top)
    g.scale(scale, scale)
    view.art.drawAll(g, entities, view.prefabs, view.byId)
  }
  paint()
  if (view.art.pending.size) {
    await view.art.ready()
    if (!canvas.isConnected) return
    paint()
  }
  const w = canvas.width,
    h = canvas.height
  const pixels = g.getImageData(0, 0, w, h)
  const data = pixels.data
  const mono = new Uint8Array(w * h)
  for (let i = 0; i < mono.length; i++)
    mono[i] = ((data[i * 4] + 2 * data[i * 4 + 1] + data[i * 4 + 2]) * data[i * 4 + 3]) / 1020
  for (let i = w + 1; i < mono.length - w - 1; i++) {
    const offset = i * 4
    if (!data[offset + 3]) continue
    const a = mono[i + w + 1] - mono[i - w - 1],
      b = mono[i - w + 1] - mono[i + w - 1]
    const dx = a + b + 2 * (mono[i + 1] - mono[i - 1]),
      dy = a - b + 2 * (mono[i + w] - mono[i - w])
    const intensity = Math.min(1, Math.sqrt(dx * dx + dy * dy) / 255)
    const line = intensity * 255
    data[offset] = 23 + line
    data[offset + 1] = 38 + line
    data[offset + 2] = 33 + line
  }
  g.putImageData(pixels, 0, 0)
}

function conditionColor(percent) {
  const t = Math.min(2, percent * 0.03)
  const stops = [
    [245, 105, 105],
    [243, 162, 50],
    [154, 213, 163],
  ]
  const i = Math.min(1, Math.floor(t))
  const channels = stops[i].map((a, j) => Math.round(a + (stops[i + 1][j] - a) * (t - i)))
  return `rgb(${channels.join(' ')})`
}

function electricalDevices(view, project) {
  return view.order
    .filter((d) => d.monitorCondition != null && selectable(d) && !d.wire)
    .map((item) => {
      const art = view.prefabs[item.key].monitorIcon
      const pct = Math.trunc(item.monitorCondition)
      const battery = componentAttrs(item, 'powercontainer')
      const charge =
        Number(battery.capacity) > 0
          ? `电量 ${Math.trunc((100 * (Number(battery.charge) || 0)) / Number(battery.capacity))}%`
          : ''
      const info = [`${item.name} #${item.id}`, charge, `耐久 ${pct}%`].filter(Boolean).join(' · ')
      const [, , w, h] = item.rect
      const scale = Math.min(w / art.width, h / art.height)
      const size = project.size(art.width * scale, art.height * scale)
      return `<button type="button" data-grid-device="${item.id}" aria-label="${esc(info)}" style="${project.style(item.rect, true)}${size}--condition:${conditionColor(pct)};--device-icon:url('${esc(art.url)}')"></button>`
    })
    .join('')
}

function hullIndicators(view, { style: project, size }) {
  const indicators = []
  for (const item of view.order) {
    const prefab = view.prefabs[item.key]
    if (!prefab?.showInStatusMonitor || !selectable(item)) continue
    if (prefab.door) {
      indicators.push(
        `<button type="button" data-door="${item.id}" aria-label="${esc(item.name)} #${item.id}" style="${project(item.rect, true)}${size(item.rect[2], item.rect[3])}"></button>`
      )
    } else {
      const art = itemSprite(item, 'turret.weaponindicator')
      if (!art) continue
      const { angle } = turretPose(item, prefab)
      const [ox, oy] = art.origin.map((v) => v * 100 + '%')
      indicators.push(
        sprite(
          art,
          'monitor-weapon',
          `${project(item.rect, true)}width:${(6.25 * art.width) / Math.max(art.width, art.height)}%;transform-origin:${ox} ${oy};translate:-${ox} -${oy};rotate:${angle}rad`
        )
      )
    }
  }
  return indicators.join('')
}

function roomDisplay(view, project, settings) {
  const seen = new Set()
  const groups = []
  for (const first of view.rooms) {
    if (first.hidden || seen.has(first)) continue
    const parts = new Set([first])
    let volume = 0,
      water = 0,
      oxygen = 0
    for (const part of parts) {
      seen.add(part)
      for (const id of part.links) {
        const next = view.byId[id]
        if (next?.kind === 'Hull' && !next.hidden && !seen.has(next)) parts.add(next)
      }
      const [, , w, h] = part.rect
      const value = Number(part.attrs.water ?? part.attrs.Water ?? 0)
      if (value > w) water += value
      volume += w * h
      oxygen += clamp(Number(part.attrs.Oxygen ?? part.attrs.oxygen ?? w * h) / Math.max(1, w * h), 0, 1)
    }
    const level = enabled(settings.requirewaterdetectors ?? 'false')
      ? null
      : clamp(Math.ceil((100 * water) / Math.max(1, volume)), 0, 100)
    const readings = []
    if (!enabled(settings.requireoxygendetectors))
      readings.push(`空气质量 ${Math.round((100 * oxygen) / parts.size)}%`)
    if (level != null) readings.push(`水位 ${level}%`)
    const buttons = [...parts]
      .map((room) => {
        const title = [`${room.name} #${room.id}`, ...readings].join(' · ')
        const wet = enabled(room.attrs.IsWetRoom ?? room.attrs.iswetroom ?? 'false')
        return `<button type="button" class="ship-room${wet ? ' wet' : ''}" aria-label="${esc(title)}" data-room="${room.id}" data-compartment="${first.id}" style="${project(room.rect)}--flood:${level ?? 0}%">
       <i class="room-water"></i></button>`
      })
      .join('')
    groups.push(parts.size > 1 ? `<div class="linked-rooms">${buttons}</div>` : buttons)
  }
  return groups.join('')
}

export function hullDisplay(app, e) {
  const { view } = app,
    settings = componentAttrs(e, 'minimap')
  const project = deckProjector(view)
  const buttons = mapModes
    .map(([mode, label, key]) => {
      const style = 'StatusMonitorButton.' + mode
      return `<button type="button" data-monitor="${mode}" ${enabled(settings[key]) ? '' : 'disabled'} title="${label}" aria-label="${label}">
      ${sprite(gameSprite(style), 'normal')}${sprite(gameSprite(style, 'selected'), 'selected')}${sprite(gameSprite(style, 'pressed'), 'pressed')}</button>`
    })
    .join('')
  const rooms = roomDisplay(view, project.style, settings)
  return `<div class="game-monitor">
    <div class="monitor-modes">${buttons}</div>
    <div class="monitor-view"><div class="monitor-plot">
      <canvas class="monitor-blueprint" width="1400" height="602" aria-hidden="true"></canvas>
      <div class="monitor-rooms">${rooms}${hullIndicators(view, project)}</div>
      <div class="monitor-devices"></div>
      <div class="monitor-detections"></div>
    </div><output class="monitor-info" role="tooltip" hidden></output></div>
    <div class="monitor-search">
      <input type="search" data-monitor-search placeholder="搜索物品或标识符" aria-label="查找物品" aria-autocomplete="list" autocomplete="off">
      <div class="monitor-matches" role="listbox" aria-label="艇上物品" hidden></div>
    </div>
  </div>`
}

function setupMonitor(root, app, local) {
  const view = app.view,
    get = (q) => root.querySelector(q)
  const buttons = [...root.querySelectorAll('[data-monitor]')]
  const search = get('[data-monitor-search]')
  const plot = get('.monitor-plot'),
    viewport = get('.monitor-view')
  const state = (local.monitor ??= {
    zoom: 1,
    dx: 0,
    dy: 0,
    query: '',
  })
  const projection = deckProjector(view)
  const project = projection.style
  const devices = get('.monitor-devices')
  const info = get('.monitor-info')
  app.run(() => drawDeck(get('.monitor-blueprint'), view, projection))
  function showReading(ev) {
    const marker = ev.target.closest('[data-grid-device],[data-room],[data-door]')
    info.hidden = !marker
    if (!marker) return
    const [title, ...readings] = marker.getAttribute('aria-label').split(' · ')
    info.innerHTML = `<strong>${esc(title)}</strong>${readings.map((line) => `<span>${esc(line)}</span>`).join('')}`
    info.style.color = marker.style.getPropertyValue('--condition')
    const bounds = viewport.getBoundingClientRect(),
      rect = marker.getBoundingClientRect()
    const x = rect.left + rect.width / 2 - bounds.left,
      y = rect.top + rect.height / 2 - bounds.top
    const right = bounds.width - info.offsetWidth,
      bottom = bounds.height - info.offsetHeight
    info.style.left = clamp(x + 12 > right ? x - 12 - info.offsetWidth : x + 12, 0, right) + 'px'
    info.style.top = clamp(y + 12 > bottom ? y - 12 - info.offsetHeight : y + 12, 0, bottom) + 'px'
  }
  plot.onpointerover = showReading
  plot.onpointerleave = () => {
    info.hidden = true
  }
  plot.addEventListener('focusin', showReading)
  plot.addEventListener('focusout', plot.onpointerleave)
  function selectRoom(id) {
    state.room = id
    for (const b of root.querySelectorAll('[data-room]'))
      b.classList.toggle('room-current', b.dataset.compartment === id)
  }
  if (state.room) selectRoom(state.room)
  function visibleOnFinder(item) {
    const prefab = view.prefabs[item.key]
    if (!prefab?.pickable || item.attached || !selectable(item)) return false
    if (
      (item.attrs.Tags ?? item.attrs.tags ?? prefab.tags)
        .toLowerCase()
        .split(',')
        .includes('traitormissionitem')
    )
      return false
    if (!item.parent) return true
    const parent = view.byId[item.parent]
    const store = parent.containers.find((c) => c.slots.some((s) => s.includes(item.id)))
    return selectable(parent) && store?.allowAccess && store.drawInventory && selectable(view.host(item))
  }
  const matches = get('.monitor-matches')
  matches.onscroll = app.requestIcons
  matches.onpointerdown = (ev) => ev.preventDefault()
  let activeIndex = 0
  function findItems(suggest = false) {
    state.query = search.value
    const q = state.query.trim().toLowerCase()
    const hosts = new Map()
    const found = new Map()
    if (q)
      for (const item of view.scene.entities) {
        if (item.kind !== 'Item' || item.wire) continue
        if (q !== '#' + item.id) {
          if (!item.name.toLowerCase().includes(q) && !item.identifier.toLowerCase().includes(q)) continue
          if (!visibleOnFinder(item)) continue
          found.set(item.name, item)
        }
        const host = view.host(item)
        hosts.set(host.id, host)
      }
    matches.hidden = !suggest || !found.size
    if (!matches.hidden) {
      activeIndex = 0
      matches.innerHTML = [...found.values()]
        .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))
        .map(
          (item, i) =>
            `<button type="button" role="option" aria-selected="${i === 0}" data-match="${esc(item.name)}">
          <canvas data-pic="${esc(item.key)}" aria-hidden="true"></canvas>${esc(item.name)}</button>`
        )
        .join('')
      matches.scrollTop = 0
      app.requestIcons()
    }
    get('.monitor-detections').innerHTML = Array.from(
      hosts.values(),
      (host) =>
        `<button type="button" data-found="${host.id}" title="${esc(host.name)} #${host.id}" style="${project(host.rect, true)}"></button>`
    ).join('')
  }
  function fit() {
    info.hidden = true
    plot.style.transform = `translate(${state.dx}px,${state.dy}px) scale(${state.zoom})`
  }
  function switchTo(mode) {
    if (mode !== state.mode) {
      state.mode = mode
      state.zoom = 1
      state.dx = state.dy = 0
    }
    root.dataset.view = mode
    for (const b of buttons) b.setAttribute('aria-pressed', String(mode === b.dataset.monitor))
    if (mode === 'ElectricalView' && !devices.children.length)
      devices.innerHTML = electricalDevices(view, projection)
    fit()
    if (mode === 'ItemFinder') findItems()
  }
  root.addEventListener('click', (ev) => {
    const b = ev.target.closest('button')
    if (!b || b.disabled) return
    const d = b.dataset
    if (d.monitor) {
      switchTo(d.monitor)
      if (d.monitor === 'ItemFinder') search.focus()
    } else if (d.match) {
      search.value = d.match
      search.blur()
      findItems()
    } else if (d.gridDevice || d.found || d.door) {
      app.select([+(d.gridDevice || d.found || d.door)], { focus: true })
    } else if (d.room) selectRoom(d.compartment)
  })
  search.oninput = () => findItems(true)
  search.onblur = () => {
    matches.hidden = true
  }
  search.onkeydown = (ev) => {
    if (matches.hidden || ev.isComposing) return
    if (!['ArrowDown', 'ArrowUp', 'Enter', 'Escape'].includes(ev.key)) return
    ev.preventDefault()
    ev.stopPropagation()
    const choices = matches.children
    if (ev.key === 'Escape') matches.hidden = true
    else if (ev.key === 'Enter') choices[activeIndex].click()
    else {
      choices[activeIndex].setAttribute('aria-selected', 'false')
      activeIndex = clamp(activeIndex + (ev.key === 'ArrowDown' ? 1 : -1), 0, choices.length - 1)
      choices[activeIndex].setAttribute('aria-selected', 'true')
      choices[activeIndex].scrollIntoView({ block: 'nearest' })
    }
  }
  search.value = state.query
  viewport.onwheel = (ev) => {
    if (state.mode === 'HullStatus') return
    ev.preventDefault()
    const rect = viewport.getBoundingClientRect(),
      z = state.zoom
    state.zoom = clamp(z * (1 - clamp(ev.deltaY / 1000, -0.5, 0.5)), 0.5, 10)
    state.dx += (ev.clientX - rect.left - rect.width / 2 - state.dx) * (1 - state.zoom / z)
    state.dy += (ev.clientY - rect.top - rect.height / 2 - state.dy) * (1 - state.zoom / z)
    fit()
    showReading(ev)
  }
  let drag
  viewport.onpointerdown = (ev) => {
    if (state.mode !== 'HullStatus' && ev.button === 0) drag = [ev.clientX, ev.clientY, state.dx, state.dy]
  }
  viewport.onpointermove = (ev) => {
    if (!drag || !(ev.buttons & 1)) return
    const [x, y, dx, dy] = drag
    if (!viewport.hasPointerCapture(ev.pointerId) && Math.hypot(ev.clientX - x, ev.clientY - y) < 4) return
    viewport.setPointerCapture(ev.pointerId)
    state.dx = dx + (ev.clientX - x)
    state.dy = dy + (ev.clientY - y)
    fit()
  }
  viewport.onpointercancel = viewport.onpointerup = () => {
    drag = null
  }
  switchTo(
    buttons.find((b) => !b.disabled && b.dataset.monitor === state.mode)?.dataset.monitor ??
      buttons.find((b) => !b.disabled)?.dataset.monitor
  )
}

export function mountNavigation(body, app, e) {
  const helm = body.querySelector('.navigation-hud'),
    monitor = body.querySelector('.game-monitor')
  if (helm) setupHelm(helm, app, e, body.local)
  if (monitor) setupMonitor(monitor, app, body.local)
}

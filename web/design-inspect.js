import { call, guard } from './client.js'
import { isWeaponTurret, mountChoices } from './coverage.js'
import { analysisFor, bounds } from './view.js'
import { $, esc, icon } from './ui.js'
import { helpFor } from './property-hints.js'
import { pinLabel } from './wiring.js'

const pct = (n) => Number(n.toFixed(1)) + '%'
const degrees = (n) => Number(n.toFixed(1)) + '°'
const arc = ([lo, hi]) => degrees(lo) + ' – ' + degrees(hi > 360 ? hi - 360 : hi)
const tag = (id, name) => '<code>#' + esc(id) + '</code> ' + esc(name)
const button = (action, glyph, title) =>
  `<button type="button" data-action="${action}">${icon(glyph, 15)}${title}</button>`

export function guns(view, list = view.order) {
  return list.filter((e) => isWeaponTurret(e, view.prefabs[e.key]))
}

export function hasMount(view, list) {
  if (list && !list.some((e) => view.prefabs[e.key]?.turret)) return false
  view.availableMounts ??= mountChoices(view)
  return list
    ? list.some((e) => view.availableMounts.some((m) => m.id === e.id))
    : view.availableMounts.length > 0
}

export function canArrangeCircuit(list) {
  return list.filter((e) => e.circuitComponent && !e.parent).length >= 2
}

export function selectionTools(app, list) {
  const { view } = app
  const single = list.length === 1 && list[0]
  const weapons = guns(view, list)
  const controls = []
  if (!weapons.length && hasMount(view, list)) controls.push(button('coverage-all', 'radar', '试装武器'))
  if (weapons.length) {
    if (!view.analysis && !single) controls.push(button('coverage', 'crosshair', '射界分析'))
    if (single || weapons.length < guns(view).length) controls.push(button('coverage-all', 'radar', '全艇射界'))
  }
  if (single?.wire) {
    controls.push(button('wire-only', 'eye', '只看这条线'))
  }
  if (single?.wire || single?.pins?.some((p) => p.wires.length))
    controls.push(button('trace', 'route', '追踪来源'))
  if (canArrangeCircuit(list))
    controls.push(
      `<button data-action="arrange-circuit" ${helpFor('Layout', 'Circuit')}>${icon('cpu', 15)}整理电路</button>`
    )
  return controls.length ? `<div class="selection-actions">${controls.join('')}</div>` : ''
}

function mountControls(layer) {
  const { report, trial } = layer
  if (!report.mounts.length) return ''
  const sizes = { small: '小型炮座', large: '大型炮座' }
  const choices = report.mounts.map((m) => {
    const selected = trial[m.id]
    const options = m.choices.map((c) => {
      const factions = c.factionNames?.length ? ' · ' + c.factionNames.join('或') : ''
      return `<option value="${esc(c.key)}" title="${esc(c.package)}" ${c.key === selected ? 'selected' : ''}>${esc(c.name + factions)}</option>`
    })
    const label = sizes[m.size] || m.name
    return `<div class="trial-mount">
      <button data-inspect-at="${m.id}" title="定位 ${esc(m.name)} #${m.id}">${icon('focus', 14)} ${tag(m.id, label)}</button>
      <select data-mount="${m.id}" aria-label="${esc(label)} #${m.id} 试装" ${m.choices.length ? '' : 'disabled'}><option value="">${m.choices.length ? '空置' : '无兼容武器'}</option>${options.join('')}</select>
    </div>`
  })
  const hasTrial = Object.keys(trial).length > 0
  return `<div class="trial-block"><div class="trial-head">
      <span ${helpFor('Trial', 'Coverage')}>预留炮座 · ${report.mounts.length}</span>
      ${hasTrial ? '<button data-trial-reset>清空试装</button>' : ''}
    </div>
    ${choices.join('')}
    ${
      hasTrial
        ? `<div class="trial-compare">
       <button data-compare="current" aria-pressed="${!report.comparison}">现有火力</button>
       <button data-compare="trial" aria-pressed="${!!report.comparison}">试装后</button>
       </div>`
        : ''
    }
    </div>`
}

function aimReport(layer) {
  const report = layer.report
  const sectors = report.blind.map((angles, i) => {
    const spot = report.blindSpots?.[i]
    const why = !report.turrets.length
      ? '尚未装炮'
      : spot?.blocked?.length
        ? '遮挡 ' + [...new Set(spot.blocked.map((p) => '#' + p.by))].join('、')
        : spot?.outsideArc?.length
          ? '射界外'
          : '超出分析范围'
    return `<button data-sector="${i}"><code>${arc(angles)}</code><span class="truncate">${esc(why)}</span>${icon('focus', 14)}</button>`
  })
  const turrets = report.turrets.map((t) => {
    const obstacles = (rows) =>
      [...new Set(rows.map((r) => r.by))]
        .map((id) => `<button class="obstruction" data-inspect-at="${esc(id)}">#${esc(id)}</button>`)
        .join('')
    const by = obstacles(t.blocked)
    return `<div class="analysis-turret"><button data-inspect-at="${t.id}"><span class="truncate">${t.hypothetical ? '<b class="trial-label">试装</b>' : ''}${tag(t.id, t.name)}</span><code>${degrees(t.clearDegrees)}</code>${icon('focus', 14)}</button>
       ${by ? `<div>遮挡 ${by}</div>` : ''}${t.partial?.length ? `<div>部分炮管受阻 ${obstacles(t.partial)}</div>` : ''}</div>`
  })
  return `<div class="coverage-report">
    <div class="coverage-total" ${helpFor('Perimeter', 'Coverage')}><span>外沿覆盖率</span>${report.comparison ? `<span class="trial-original">${pct(report.comparison.before.coveredPercent)} →</span>` : ''}<strong>${pct(report.coveredPercent)}</strong></div>
    <div class="coverage-line" aria-hidden="true"><i style="width:${Math.max(0, report.coveredPercent - report.overlapPercent)}%"></i><i style="width:${report.overlapPercent}%"></i></div>
    <div class="coverage-numbers"><span>多炮重叠 ${pct(report.overlapPercent)}</span><span>盲区 ${pct(report.blindPercent)}</span></div>
    ${mountControls(layer)}
    ${sectors.length ? `<details open><summary>盲区 · ${sectors.length}</summary>${sectors.join('')}</details>` : ''}
    <details open><summary>有效射界 · ${turrets.length} 门</summary>${turrets.join('')}</details>
  </div>`
}

function wireReport(layer) {
  const w = layer.report
  return `<div class="trace-title">${icon('cable', 18)}<strong class="truncate">${tag(w.id, w.name)}</strong></div>
    ${w.ends
      .map(
        (p) => `<button class="trace-terminal" data-inspect-at="${p.id}">
      ${icon(w.direction ? (w.direction[0] === p.id ? 'arrow-right' : 'arrow-left') : 'link', 16)}
      <span class="truncate">${tag(p.id, p.name)}</span><b>${esc(p.label)}</b></button>`
      )
      .join('')}
    <div class="trace-actions">${button('trace-active', 'route', '追踪来源')}${button('analysis-fit', 'focus', '定位全线')}</div>`
}

function traceReport(view, layer) {
  const t = layer.report
  const routes = t.powerRoutes || []
  const list = t.nodes
  const target = t.ids.map((id) => tag(id, view.byId[id]?.name)).join('、')
  const branches = routes.map((r, i) => {
    const active = r === layer.route
    return `<button class="supply-branch" data-branch="${i}" aria-pressed="${active}">${icon('zap', 14)}
      <span class="truncate">${tag(r.source.id, r.source.name)}</span><small>${r.wires.length} 段</small></button>`
  })
  const steps = layer.route
    ? layer.route.wires
        .map(
          (wire, i) =>
            t.edges.find((q) => q.wire === wire && q.from === layer.route.devices[i]) ||
            t.edges.find((q) => q.wire === wire)
        )
        .filter(Boolean)
    : t.edges
  const port = (n, p) => pinLabel(view.byId[n]?.pins?.find((pin) => pin.name === p) || { name: p })
  const node = (id, pin, output) => {
    const v = view.byId[id] || list.find((n) => n.id === id)
    const names = output && output !== pin ? [pin, output] : [pin]
    return `<button class="trace-end"  data-inspect-at="${id}"><span class="truncate">${tag(id, v?.name || '设备')}</span><small title="${esc(names.join(' → '))}">${esc(names.map((n) => port(id, n)).join(' → '))}</small></button>`
  }
  const lines = steps
    .map((edge, i) => {
      const continued = steps[i - 1]?.to === edge.from
      const next = steps[i + 1]?.from === edge.to ? steps[i + 1] : null
      const desc = edge.wireless ? '无线' : edge.box != null ? '电路盒 #' + edge.box : '#' + edge.wire
      const state =
        edge.relay?.isOn === false
          ? '继电器关闭'
          : edge.distributor
            ? `分组 ${edge.distributor.group + 1} · ${edge.distributor.ratio}%`
            : edge.control
              ? '控制端'
              : edge.candidate && !edge.power
                ? '可能来源'
                : ''
      return `<div class="trace-link${continued ? ' continuous' : ''}">
     ${continued ? '' : node(edge.from, edge.output)}
     <div class="trace-line">${icon('chevron-down', 14)}${edge.wire != null && edge.box == null ? `<button data-inspect-wire="${edge.wire}" title="只看这条线">${desc} ${icon('eye', 13)}</button>` : `<code>${desc}</code>`}<span>${esc(state)}</span></div>
     ${node(edge.to, edge.input, next?.output)}
    </div>`
    })
    .join('')
  return `<div class="trace-title">${icon('route', 17)}<strong>追踪来源</strong><button data-action="analysis-fit" title="定位全线">${icon('focus', 15)}</button></div>
    <div class="trace-target">${target}${t.pin ? ' · ' + esc(port(t.ids[0], t.pin)) : ''}</div>
    ${branches.length ? `<div class="section-title">供电路径 ${branches.length}<button data-branch="-1" aria-pressed="${!layer.route}">全部</button></div>${branches.join('')}` : ''}
    ${!layer.route && t.sources.length && t.kind !== 'power' ? `<div class="trace-sources">${t.sources.map((n) => `<button data-inspect-at="${n}">${tag(n, view.byId[n]?.name || '来源')}</button>`).join('')}</div>` : ''}
    ${t.warnings.map((s) => `<div class="trace-warning">${esc(s)}</div>`).join('')}
    ${t.cycles.length ? `<div class="trace-warning">反馈回路 · ${t.cycles.length}</div>` : ''}
    ${lines || (t.warnings.length ? '' : '<div class="trace-warning">此处没有接入的线路</div>')}`
}

export function analysisPane(view) {
  const layer = view.analysis
  if (!layer) return ''
  if (layer.mode === 'coverage') return aimReport(layer)
  return `<div class="trace-panel">${layer.mode === 'wire' ? wireReport(layer) : traceReport(view, layer)}</div>`
}

function toolbar(layer) {
  if (!layer) return ''
  const label =
    layer.mode === 'coverage'
      ? `<span class="sector-keys"><b>有效</b><b>遮挡</b><b>重叠</b><b>盲区</b></span>`
      : layer.mode === 'wire'
        ? `${icon('eye', 16)}<strong>电线 #${layer.report.id}</strong>${button('trace-active', 'route', '追踪来源')}`
        : `${icon('route', 16)}<strong>${layer.report.kind === 'power' ? '供电路径' : layer.report.kind === 'signal' ? '信号来源' : '追踪来源'}</strong>${layer.report.ids.length === 1 && layer.originWire ? button('isolate-active', 'eye', '只看这条线') : ''}`
  return (
    label +
    `<button data-action="analysis-fit" title="定位全图" aria-label="定位全图">${icon('focus', 16)}</button><button data-action="analysis-close" title="关闭 (Esc)" aria-label="关闭">${icon('x', 16)}</button>`
  )
}

export function installAnalysis(app) {
  const { view } = app
  const bar = document.createElement('div')
  bar.id = 'analysis-bar'
  bar.hidden = true
  $('#stage').append(bar)
  let saved,
    token = 0
  function repaint() {
    const layer = view.analysis
    bar.innerHTML = toolbar(layer)
    bar.hidden = !layer
    view.dirty = true
    app.draw()
  }
  function fit(rect) {
    if (!rect) return
    app.autoFit = false
    view.fit(rect, view.analysis?.wires?.size ? 0.13 : 0.045, 4)
    app.draw()
  }
  app.fitAnalysis = () => fit(view.analysis?.bounds)
  app.clearAnalysis = (restore = false) => {
    token++
    if (!view.analysis && !saved) return
    const state = saved
    saved = null
    view.analysis = null
    bar.hidden = true
    if (state?.revealedWire) view.hidden.add('@Wire')
    const available = (n) => view.byId[n] && !view.isLocked(view.byId[n]) && !view.layerHidden(view.byId[n])
    if (restore && state) {
      view.mode = state.mode
      view.cx = state.cx
      view.cy = state.cy
      view.zoom = state.zoom
      app.autoFit = state.autoFit
      app.toolName = state.tool
      app.right = state.right
      view.selection = new Set(state.ids.filter(available))
      app.device = state.device && view.selection.has(state.device.id) ? state.device : null
    } else view.selection = new Set([...view.selection].filter(available))
    repaint()
    if (restore) app.syncPanels()
  }
  function remember() {
    saved ??= {
      mode: view.mode,
      cx: view.cx,
      cy: view.cy,
      zoom: view.zoom,
      autoFit: app.autoFit,
      ids: app.getIds(),
      device: app.device,
      tool: app.toolName,
      right: app.right,
    }
  }
  app.showAnalysis = async (mode, ids = [], pin, frame = true) => {
    if (!app.scene?.hasDocument || app.busy) return
    app.layout?.close()
    app.draft?.close()
    const scene = app.scene
    const ticket = ++token
    let result
    if (mode === 'trace') {
      try {
        result = await call('trace', { ...guard(scene), ids, pin })
      } catch (err) {
        if (ticket !== token || app.scene !== scene) return
        if (err.status === 409) return app.refresh()
        throw err
      }
    }
    if (ticket !== token || app.scene !== scene) return
    const layer = analysisFor(view, mode, ids, result?.trace)
    remember()
    layer.ids = ids
    layer.originWire = ids.length === 1 && view.byId[ids[0]]?.wire
    app.resetDrag()
    app.toolName = 'select'
    app.connecting = null
    app.prefab = null
    app.device = null
    app.right = 'inspect'
    app.hint()
    view.transform = null
    view.hover = null
    view.mode = layer.wires ? 'wires' : 'design'
    if (layer.wires && view.hidden.delete('@Wire')) saved.revealedWire = true
    view.selection = new Set(ids.filter((n) => !view.isLocked(view.byId[n]) && !view.layerHidden(view.byId[n])))
    view.analysis = layer
    if (innerWidth > 960) app.expand('right')
    if (frame) fit(layer.bounds)
    repaint()
    app.syncPanels()
    view.canvas.focus({ preventScroll: true })
  }
  app.selectionCoverage = () => {
    if (
      app.device ||
      app.layout ||
      app.draft ||
      app.connecting ||
      app.toolName !== 'select' ||
      !['design', 'agent'].includes(view.mode)
    )
      return
    const ids = app.getIds()
    if (
      ids.length < 2 ||
      !ids.every(
        (id) =>
          isWeaponTurret(view.byId[id], view.prefabs[view.byId[id]?.key]) || hasMount(view, [view.byId[id]])
      )
    )
      return
    const layer = analysisFor(view, 'coverage', ids)
    remember()
    view.analysis = { ...layer, ids }
    repaint()
  }
  app.analysisWire = (hits, alternate) => {
    const active = view.analysis
    const cables = hits.filter((e) => e.wire)
    return alternate
      ? cables.find((e) => !active.wires.has(e.id)) || cables[0]
      : cables.find((e) => active.route?.wires.includes(e.id)) ||
          cables.find((e) => active.ids.includes(e.id)) ||
          cables.find((e) => active.wires.has(e.id)) ||
          cables[0]
  }
  app.pickAnalysis = (x, y, ev) => {
    const active = view.analysis
    if (!active?.wires || ev.button !== 0) return false
    const hits = view.pick(x, y, ev.altKey)
    const wire = app.analysisWire(hits, ev.altKey)
    if (wire) app.run(() => app.showAnalysis('wire', [wire.id], null, false))
    else if (hits[0] && active.items.some((e) => e.id === hits[0].id)) {
      active.focus = hits[0].id
      app.draw()
    } else app.clearAnalysis(true)
    return true
  }
  app.analysisAction = (action) => {
    const a = view.analysis
    if (action === 'analysis-close') return app.clearAnalysis(true)
    if (action === 'analysis-fit') return app.fitAnalysis()
    if (action === 'trace-active' && a?.mode === 'wire') return app.showAnalysis('trace', a.ids)
    if (action === 'isolate-active' && a?.originWire) return app.showAnalysis('wire', a.ids)
    if (action === 'wire-only') return app.showAnalysis('wire', app.getIds())
    if (action === 'trace') return app.showAnalysis('trace', app.getIds())
    if (action === 'coverage' || action === 'coverage-all') {
      const list = action === 'coverage-all' ? view.order : app.getIds().map((id) => view.byId[id])
      return app.showAnalysis(
        'coverage',
        guns(view, list).map((e) => e.id)
      )
    }
  }
  function changeTrial(trial, show = true) {
    const old = view.analysis
    if (old?.mode !== 'coverage') return
    const layer = analysisFor(view, 'coverage', old.ids, null, show ? trial : {}, old.baseline)
    layer.trial = trial
    view.analysis = layer
    repaint()
    const panel = $('#right-content'),
      top = panel.scrollTop
    app.syncPanels()
    panel.scrollTop = top
  }
  const inspector = $('#right-content')
  inspector.addEventListener('pointerover', (ev) => {
    const row = ev.target.closest('[data-inspect-wire], [data-inspect-at], [data-branch]')
    const layer = view.analysis
    if (!layer?.wires || !row || row.contains(ev.relatedTarget)) return
    const d = row.dataset
    layer.focus = Number(d.inspectWire || d.inspectAt || layer.report.powerRoutes?.[d.branch]?.source.id)
    app.draw()
  })
  inspector.addEventListener('pointerout', (ev) => {
    const row = ev.target.closest('[data-inspect-wire], [data-inspect-at], [data-branch]')
    if (view.analysis?.wires && row && !row.contains(ev.relatedTarget)) {
      view.analysis.focus = null
      app.draw()
    }
  })
  inspector.addEventListener('change', (ev) => {
    const mount = ev.target.dataset.mount
    if (!mount || view.analysis?.mode !== 'coverage') return
    const trial = { ...view.analysis.trial }
    if (ev.target.value) trial[mount] = ev.target.value
    else delete trial[mount]
    app.run(() => changeTrial(trial))
  })
  inspector.addEventListener('click', (ev) => {
    const layer = view.analysis
    if (!layer) return
    const el = ev.target.closest('button')
    if (!el) return
    const d = el.dataset
    if (d.trialReset !== undefined) return app.run(() => changeTrial({}))
    if (d.compare) return app.run(() => changeTrial(layer.trial, d.compare === 'trial'))
    if (d.branch !== undefined) {
      layer.route = layer.report.powerRoutes[+d.branch] || null
      layer.focus = null
      fit(
        layer.route
          ? bounds([...layer.route.devices, ...layer.route.wires].map((id) => view.byId[id].rect))
          : layer.bounds
      )
      app.syncPanels()
    } else if (d.inspectAt !== undefined) {
      const parts = d.inspectAt.split(':').map(Number)
      const owner = parts.length === 2 ? view.children[parts[0]] : null
      const id = parts.at(-1)
      const target = owner ? owner.byId[id] : view.byId[id]
      if (!target) return
      const box = layer.report.nodes?.find((n) => n.id === id)?.box
      const related = box ? view.byId[box] : target.parent ? view.host(target) : target
      const [x, y, w, h] = related.rect
      const [dx, dy] = owner?.pos || [0, 0]
      layer.focus = related.id
      fit([x + dx - 116, y + dy + 116, w + 232, h + 232])
    } else if (d.sector !== undefined) {
      const pt = layer.report.blindSpots?.[+d.sector]?.point
      if (pt) fit([pt[0] - 640, pt[1] + 480, 1280, 960])
    } else if (d.inspectWire) app.run(() => app.showAnalysis('wire', [+d.inspectWire]))
  })
}

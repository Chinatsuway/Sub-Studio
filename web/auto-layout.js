import { call, guard } from './client.js'
import { $, esc, icon, toast } from './ui.js'
import { helpFor } from './property-hints.js'
import { propertyName } from './zh.js'
import { bounds, inside } from './view.js'
import { layoutContext, layoutOverlay } from './layout-overlay.js'

const labels = { hulls: '舱室', waypoints: '路径点', both: '舱室和路径点' }
const option = (key, checked = false) =>
  `<label class="property" ${helpFor(key, 'Generation')}><span>${propertyName(key, 'Generation')}</span><input type="checkbox" name="${key}" ${checked ? 'checked' : ''}></label>`

function controls() {
  return `<div class="layout-title">${icon('generate', 20)}<h2>生成</h2><small>实验性</small></div>
    <div class="layout-body scroll">
      <div class="layout-options">
        <div class="layout-tabs" role="group" aria-label="生成内容">
          <button data-target="hulls">舱室</button>
          <button data-target="waypoints">路径点</button>
          <button data-target="both">同时生成</button>
        </div>
        <div class="layout-range">
          <button data-area="all">${icon('maximize', 15)}全图</button>
          <button data-area="rect">${icon('square-dashed', 15)}框选范围</button>
        </div>
        <div class="layout-coords" hidden></div>
        <div data-hull-settings>${option('gaps', true)}</div>
        <div data-path-settings>
          <div class="layout-spacing" ${helpFor('spacing', 'Generation')}>
            <label class="key" for="path-spacing">${propertyName('spacing', 'Generation')}</label>
            <input type="range" min="60" max="200" value="100" aria-label="调整路径点间距">
            <input type="number" id="path-spacing" min="60" max="200" value="100" required><span>px</span>
          </div>
          ${option('exterior')}
          ${option('rebuildPaths')}
        </div>
      </div>
      <div class="layout-preview">
        <div class="section-title"><strong>生成预览</strong><button data-locate title="定位改动" aria-label="定位改动" hidden>${icon('focus', 16)}</button></div>
        <div class="layout-result" role="status" aria-live="polite"></div>
        <div class="layout-details"></div>
      </div>
    </div>
    <div class="layout-actions">
      <button class="outline" data-layout-cancel title="取消 (Esc)">取消</button>
      <button class="solid" data-layout-apply disabled>${icon('check', 17)}应用</button>
    </div>`
}

function resultRows(info, op, byId) {
  const targets = new Set(info.bindings.map(([, id]) => (byId.get(id).kind === 'Gap' ? '间隙' : '梯子')))
  const rows = [
    ['hulls', '舱室', 'square-dashed', op.target !== 'waypoints'],
    ['gaps', '间隙', 'square-split-horizontal', op.gaps],
    ['doorLinks', '舱门关联', 'link', info.doorLinks.length],
    ['waypoints', '路径点', 'waypoints', op.target !== 'hulls'],
    ['links', '路径连线', 'link-2', op.target !== 'hulls'],
    ['bindings', '路径点关联（' + [...targets].join('、') + '）', 'link', info.bindings.length],
    ['removedPaths', '移除旧路径点', 'x', info.removedPaths],
  ]
  let html = rows
    .filter(([, , , show]) => show)
    .map(([key, name, glyph]) => {
      const count = Array.isArray(info[key]) ? info[key].length : info[key]
      const sign = !count ? '' : key === 'removedPaths' ? '−' : '+'
      return `<div data-total="${key}">${icon(glyph, 16)}${name}<strong>${sign}${count}</strong></div>`
    })
    .join('')
  for (const text of info.warnings) html += `<p>${icon('triangle-alert', 16)}${esc(text)}</p>`
  return html
}

function details(rows, issues) {
  let html = ''
  if (issues.length) {
    const items = issues.map(
      (issue, i) =>
        `<button data-layout-issue="${i}" class="${issue.severity}">${icon('triangle-alert', 16)}<span>${esc(issue.text)}</span></button>`
    )
    html += `<details open><summary>新增问题 · ${issues.length}</summary>${items.join('')}</details>`
  }
  if (rows.length) {
    const items = rows.map(
      ({ rect: [x, y, w, h], excluded, name }, i) =>
        `<div class="layout-room" data-room="${i}">
        <input type="checkbox" aria-label="生成${esc(name)} · ${i + 1}" ${excluded ? '' : 'checked'}>
        <button title="定位到${esc(name)} · X ${x}，Y ${y}"><span class="truncate">${esc(name)}</span><code>${w} × ${h}</code>${icon('focus', 15)}</button>
      </div>`
    )
    const n = rows.filter((r) => !r.excluded).length
    html += `<details open><summary>舱室选择 · ${n} / ${items.length}</summary>${items.join('')}</details>`
  }
  return html
}

function outline(g, view, rect, color, dash = []) {
  const r = view.pixels(rect)
  g.setLineDash(dash)
  g.lineWidth = 4
  g.strokeStyle = '#061219'
  g.strokeRect(...r)
  g.lineWidth = 2
  g.strokeStyle = color
  g.strokeRect(...r)
  g.setLineDash([])
}

export function openLayout(app, target, rect) {
  const { view, scene } = app
  const panel = document.createElement('aside')
  panel.id = 'layout-panel'
  panel.setAttribute('aria-label', '生成')
  panel.innerHTML = controls()
  const studio = $('#studio'),
    trigger = $('[data-action=generate]')
  studio.append(panel)
  studio.classList.add('generating')
  trigger.classList.add('active')
  trigger.setAttribute('aria-pressed', 'true')

  const find = (q) => panel.querySelector(q)
  const apply = find('[data-layout-apply]'),
    locate = find('[data-locate]'),
    result = find('.layout-result'),
    list = find('.layout-details'),
    step = find('#path-spacing'),
    slider = find('[type=range]'),
    rebuild = find('[name=rebuildPaths]'),
    exterior = find('[name=exterior]'),
    context = layoutContext(scene)
  let preview, timer, request, hover, focus
  const excluded = new Map()
  const current = () => app.layout === layout
  const layout = {
    local: !!rect,
    close() {
      clearTimeout(timer)
      panel.remove()
      studio.classList.remove('generating')
      trigger.classList.remove('active')
      trigger.setAttribute('aria-pressed', 'false')
      view.layout = null
      app.layout = null
      app.toolName = 'select'
      app.resetDrag()
    },
    range(next) {
      rect = next
      rebuild.checked = false
      excluded.clear()
      refresh()
    },
    hover(p) {
      setHover(p && candidate(p))
      view.canvas.style.cursor = hover ? 'pointer' : layout.local ? 'crosshair' : 'grab'
      if (hover) view.canvas.title = (hover.excluded ? '恢复' : '排除') + hover.name
      else view.canvas.removeAttribute('title')
    },
    toggle(p) {
      const row = candidate(p)
      if (row) toggle(row)
    },
  }
  app.layout = layout
  function candidate(p) {
    return preview?.rows.find((row) => inside(row.rect, ...p))
  }
  function toggle(row) {
    const key = row.rect.join()
    if (row.excluded) excluded.delete(key)
    else excluded.set(key, row)
    refresh(0, find('.layout-body').scrollTop)
  }
  function setHover(row) {
    if (hover === row) return
    find('.layout-room.active')?.classList.remove('active')
    hover = row
    if (row) find(`[data-room="${preview.rows.indexOf(row)}"]`).classList.add('active')
    app.draw()
  }
  function zoom(r) {
    if (!r) return
    app.autoFit = false
    view.fit(r, 0.17, 2)
    app.draw()
  }
  view.layout = (g, view) => {
    g.save()
    context(g, view, target)
    preview?.draw(g, view)
    if (rect) outline(g, view, rect, '#ffcf47', [7, 5])
    if (focus) outline(g, view, focus, '#ff7363')
    if (hover) {
      g.fillStyle = '#ffffff20'
      g.fillRect(...view.pixels(hover.rect))
      outline(g, view, hover.rect, '#ffffff')
    }
    g.restore()
  }

  async function load(op, scroll) {
    try {
      const next = await call('scene', { ...guard(scene), operations: [op] })
      if (!current() || request !== op) return
      const { generation, newIssues, noChange } = next.result
      const byId = new Map(next.entities.map((e) => [e.id, e]))
      const rows = generation.rooms.map(({ id, rect }) => ({ rect, name: byId.get(id).name }))
      for (const r of generation.excludedHulls) rows.push({ ...excluded.get(r.join()), excluded: true })
      rows.sort((a, b) => b.rect[1] - a.rect[1] || a.rect[0] - b.rect[0])
      const locked = [...next.result.changed, ...next.result.deleted, ...next.result.created]
        .map((id) => view.byId[id] || byId.get(id))
        .find((e) => view.isLocked(e))
      const changes = next.result.created.map((id) => byId.get(id).rect)
      for (const p of generation.removedWaypoints) changes.push(p.rect)
      for (const [a, b] of [...generation.addedLinks, ...generation.doorLinks, ...generation.bindings])
        changes.push(byId.get(a).rect, byId.get(b).rect)
      const issues = newIssues.map((issue) => {
        const boxes = issue.ids.map((id) => byId.get(id)?.rect).filter(Boolean)
        return issue.rect || (boxes.length ? bounds(boxes) : null)
      })
      preview = {
        op,
        rows,
        issues,
        draw: layoutOverlay(next),
        changes: changes.length ? bounds(changes) : null,
      }
      layout.bounds = bounds([next.bounds, ...changes])
      if (app.autoFit) view.fit(layout.bounds, 0.055, 2)
      locate.hidden = !preview.changes
      result.innerHTML = resultRows(generation, op, byId)
      if (locked)
        result.insertAdjacentHTML(
          'beforeend',
          `<p class="danger">${icon('lock', 16)}${esc(locked.name)}所在的图层已锁定</p>`
        )
      list.innerHTML = details(rows, newIssues)
      if (scroll) find('.layout-body').scrollTop = scroll
      apply.disabled = noChange || !!locked
      app.draw()
    } catch (err) {
      if (!current() || request !== op) return
      result.textContent = err.message
      result.classList.add('danger')
      if (err.status === 409) await app.refresh()
    } finally {
      if (current() && request === op) result.removeAttribute('aria-busy')
    }
  }

  function refresh(delay = 0, scroll = 0) {
    clearTimeout(timer)
    request = preview = focus = null
    layout.hover(null)
    apply.disabled = true
    locate.hidden = true
    result.classList.remove('danger')
    result.removeAttribute('aria-busy')
    list.replaceChildren()
    const rooms = target !== 'waypoints',
      paths = target !== 'hulls'
    for (const b of panel.querySelectorAll('[data-target],[data-area]')) {
      const on = b.dataset.target ? b.dataset.target === target : (b.dataset.area === 'rect') === layout.local
      b.classList.toggle('active', on)
      b.setAttribute('aria-pressed', String(on))
    }
    find('[data-hull-settings]').hidden = !rooms
    find('[data-path-settings]').hidden = !paths
    exterior.parentElement.hidden = layout.local || ['OutpostModule', 'Ruin'].includes(scene.kind)
    const coords = find('.layout-coords')
    coords.hidden = !rect
    if (rect) coords.textContent = `X ${rect[0]}   Y ${rect[1]}   ·   ${rect[2]} × ${rect[3]}`
    app.draw()
    if (layout.local && !rect) {
      result.textContent = '在画布上框选范围'
      return
    }
    const op = { op: 'generate', target }
    if (rect) op.rect = rect
    if (rooms) {
      op.gaps = find('[name=gaps]').checked
      if (excluded.size) op.excludeHulls = [...excluded.values()].map((row) => row.rect)
    }
    if (paths) {
      if (!step.validity.valid) {
        result.textContent = '路径点间距应为 60 至 200 的整数'
        result.classList.add('danger')
        return
      }
      op.spacing = step.valueAsNumber
      if (!exterior.parentElement.hidden && exterior.checked) op.exterior = true
      if (rebuild.checked) op.rebuildPaths = true
    }
    request = op
    result.setAttribute('aria-busy', 'true')
    result.textContent = '正在生成预览…'
    timer = setTimeout(() => app.run(() => load(op, scroll)), delay)
  }

  async function commit() {
    if (!preview || apply.disabled || app.busy) return
    const { op } = preview
    apply.disabled = true
    panel.inert = true
    try {
      const reply = await app.edit([op], '生成' + labels[op.target], { select: [], expected: scene })
      if (current()) layout.close()
      if (app.scene.session !== reply.session || app.scene.revision !== reply.revision) return
      const { generation, newIssues } = reply.result
      const bindings = generation.bindings.length
      app.mode(generation.waypoints || generation.links || bindings ? 'paths' : 'rooms')
      if (!newIssues.length) {
        const generated = [
          [generation.hulls, ' 个舱室'],
          [generation.gaps, ' 个间隙'],
          [generation.waypoints, ' 个路径点'],
          [generation.links, ' 条路径连线'],
        ]
          .filter(([n]) => n)
          .map(([n, label]) => n + label)
          .join('、')
        const linked = generation.doorLinks.length
        toast(
          [
            generated && '已生成 ' + generated,
            linked && '已关联 ' + linked + ' 扇舱门',
            bindings && '已补齐 ' + bindings + ' 处路径点关联',
          ]
            .filter(Boolean)
            .join('，')
        )
      }
    } finally {
      if (current()) {
        panel.inert = false
        apply.disabled = false
      }
    }
  }

  panel.addEventListener('input', ({ target: el }) => {
    if (el === step && step.validity.valid) slider.value = step.value
    if (el === slider) step.value = slider.value
    const room = el.closest('[data-room]')
    if (room) toggle(preview.rows[+room.dataset.room])
    else refresh(el === step || el === slider ? 160 : 0)
  })
  panel.addEventListener('click', (event) => {
    if (event.detail && event.target.matches('input[type=checkbox]')) view.canvas.focus({ preventScroll: true })
    const b = event.target.closest('button')
    if (!b || b.disabled) return
    const d = b.dataset
    if (b === apply) return app.run(commit)
    if (b === locate) return zoom(preview.changes)
    if (d.layoutCancel !== undefined) return app.tool('select')
    if (d.target && target !== d.target) {
      target = d.target
      if (target === 'hulls') rebuild.checked = false
      refresh()
    } else if (d.area && (d.area === 'rect' || layout.local)) {
      layout.local = d.area === 'rect'
      if (!layout.local) app.autoFit = true
      layout.range(null)
      view.canvas.focus({ preventScroll: true })
    } else if (d.layoutIssue !== undefined) {
      focus = preview.issues[+d.layoutIssue]
      zoom(focus)
    } else if (b.closest('[data-room]')) {
      focus = null
      zoom(preview.rows[+b.closest('[data-room]').dataset.room].rect)
    }
  })
  list.addEventListener('pointerover', (event) => {
    const row = event.target.closest('[data-room]')
    setHover(row && preview.rows[+row.dataset.room])
  })
  list.addEventListener('pointerleave', () => setHover(null))
  refresh()
  if (rect) zoom(rect)
  view.canvas.focus({ preventScroll: true })
}

import { call, guard } from './client.js'
import { $, esc, icon, toast } from './ui.js'
import { bounds, center, inside } from './view.js'
import { helpFor } from './property-hints.js'
import { propertyName } from './zh.js'

function controls(s) {
  const field = (key) => `<label class="property" ${helpFor(key, 'Circuit')}>
    <span>${propertyName(key, 'Circuit')}</span><input type="number" min="0" max="1024" step="1" required name="${key}" value="${s[key]}"><code>px</code></label>`
  return `<div class="layout-title">${icon('cpu', 18)}<h2>整理电路</h2></div>
    <div class="layout-body scroll">
      <div class="layout-options">
        ${field('columnGap')}${field('rowGap')}
        <label class="property" ${helpFor('Route', 'Circuit')}><span>整理内部走线</span><input type="checkbox" name="route" ${s.route ? 'checked' : ''}></label>
      </div>
      <div class="section-title"><strong>布局预览</strong><button data-fit title="定位电路" aria-label="定位电路">${icon('focus', 16)}</button></div>
      <div class="layout-result" aria-live="polite" role="status"></div>
      <div class="layout-details"></div>
    </div>
    <div class="layout-actions">
      <button data-before class="outline" aria-pressed="false">查看原图</button>
      <button data-cancel class="outline">取消</button>
      <button data-apply class="solid" disabled>${icon('check', 16)}应用</button>
    </div>`
}

function graphMarkup(plan, byId) {
  return plan.groups
    .map((g) => {
      const room = byId[g.room]
      return `<details open><summary>${room ? esc(room.name) + ' · #' + room.id : '选区'} · ${g.ids.length} 个元件</summary>
      ${g.columns
        .map(
          (column, i) => `<div class="logic-column"><code>${String(i + 1).padStart(2, '0')}</code>
        <div>${column.map((id) => `<button data-part="${id}"><span class="truncate">${esc(byId[id].name)}</span><code>#${id}</code></button>`).join('')}</div></div>`
        )
        .join('')}
    </details>`
    })
    .join('')
}

function drawGraph(g, view, layout, before, focus) {
  if (!layout) return
  const ids = layout.plan.ids
  const lookup = before ? view.byId : layout.byId
  g.save()
  g.fillStyle = '#04131985'
  g.fillRect(0, 0, view.w, view.h)
  g.lineCap = 'round'
  g.lineJoin = 'round'
  g.font = 'bold 12px Consolas,monospace'
  g.textBaseline = 'middle'
  for (const wire of layout.lines) {
    const e = lookup[wire.id]
    const nodes = e.nodes
    if (!nodes?.length) continue
    g.beginPath()
    for (const [i, p] of nodes.entries()) {
      const [x, y] = view.screen(...p)
      if (i) g.lineTo(x, y)
      else g.moveTo(x, y)
    }
    g.strokeStyle = '#02111a'
    g.lineWidth = 4
    g.stroke()
    g.strokeStyle = focus && e.endpoints.some((t) => t.id === focus) ? '#ffce57' : '#69e6c9'
    g.lineWidth = 1.8
    g.stroke()
  }
  g.save()
  g.translate(...view.screen(0, 0))
  g.scale(view.zoom, view.zoom)
  for (const id of ids) {
    const e = lookup[id]
    view.art.draw(g, e, view.prefabs[e.key])
  }
  g.restore()
  for (const id of ids) {
    const e = lookup[id]
    const [x, y, w, h] = view.pixels(e.rect)
    const ink = focus === id ? '#ffce57' : '#7de4ff'
    g.lineWidth = 1.5
    g.strokeStyle = ink
    g.strokeRect(x - 2, y - 2, w + 4, h + 4)
    if (focus === id || (w >= 32 && h > 20)) {
      const label = '#' + id
      const width = g.measureText(label).width + 8
      g.fillStyle = '#071820'
      g.fillRect(x - 2, y - 19, width, 17)
      g.fillStyle = ink
      g.fillText(label, x + 2, y - 10)
    }
  }
  g.restore()
}

export function editCircuit(app) {
  if (app.busy || !app.scene.hasDocument) return
  app.draft?.close()
  app.clearAnalysis()
  app.layout?.close()
  const { view, scene } = app
  const ids = app.getIds()
  const previous = { cx: view.cx, cy: view.cy, zoom: view.zoom, autoFit: app.autoFit }
  const panel = document.createElement('aside')
  panel.id = 'layout-panel'
  panel.className = 'circuit-tool'
  panel.setAttribute('aria-label', '整理电路')
  panel.innerHTML = controls(app.preferences.circuit)
  const studio = $('#studio')
  const find = (sel) => panel.querySelector(sel)
  const apply = find('[data-apply]'),
    original = find('[data-before]'),
    result = find('.layout-result'),
    list = find('.layout-details')
  let preview,
    request,
    timer,
    focus = null,
    before = false,
    first = true
  app.tool('select')
  studio.append(panel)
  studio.classList.add('generating')
  app.autoFit = false
  const draft = {
    pick: (point) => {
      const item = preview?.plan.ids.find((n) => inside((before ? view.byId : preview.byId)[n].rect, ...point))
      highlight(item)
      if (item) find(`[data-part="${item}"]`)?.scrollIntoView({ block: 'nearest' })
      return true
    },
    close: () => {
      if (app.draft !== draft) return
      clearTimeout(timer)
      app.draft = null
      unsubscribe()
      panel.remove()
      studio.classList.remove('generating')
      view.draftScene = view.draftGuide = null
      view.dirty = true
      if (app.scene === scene) {
        app.autoFit = previous.autoFit
        view.cx = previous.cx
        view.cy = previous.cy
        view.zoom = previous.zoom
      }
      app.draw()
    },
  }
  app.draft = draft
  view.draftGuide = (g, v) => drawGraph(g, v, preview, before, focus)
  function highlight(id) {
    focus = id ?? null
    for (const b of list.querySelectorAll('button')) b.classList.toggle('active', +b.dataset.part === focus)
    app.draw()
  }
  function fit() {
    if (!preview?.area) return
    view.fit(preview.area, 0.14, 5)
    app.draw()
  }
  function show(old) {
    before = old
    original.setAttribute('aria-pressed', String(old))
    original.textContent = old ? '查看预览' : '查看原图'
    view.draftScene = old ? { entities: scene.entities, byId: view.byId } : preview?.visual
    view.dirty = true
    app.draw()
  }
  async function run(op) {
    try {
      const next = await call('scene', { ...guard(scene), operations: [op] })
      if (app.draft !== draft || request !== op) return
      const plan = next.result.circuitLayouts[0]
      const byId = Object.fromEntries(next.entities.map((e) => [e.id, e]))
      const locked = next.result.changed
        .map((n) => view.byId[n])
        .find((e) => view.isLocked(e) || view.layerHidden(e))
      const selected = new Set(plan.ids)
      const lines = next.entities.filter(
        (e) => e.wire && e.endpoints?.length === 2 && e.endpoints.every((t) => selected.has(t.id))
      )
      const rects = plan.ids.flatMap((n) => [byId[n].rect, view.byId[n].rect])
      preview = {
        op,
        plan,
        byId,
        visual: { entities: next.entities, byId },
        lines,
        area: rects.length ? bounds(rects) : null,
      }
      const warnings = [...plan.warnings, ...next.result.newIssues.map((i) => i.text)]
      if (locked) warnings.unshift(`${locked.name} #${locked.id} 已隐藏或锁定`)
      if (next.result.noChange && !warnings.length) warnings.push('布局已是最新')
      const stats = [
        ['move', '移动元件', plan.moved.length],
        ['route', '调整走线', plan.wires.length],
      ]
      if (plan.cycles.length) stats.push(['rotate-ccw', '反馈回路', plan.cycles.length])
      result.innerHTML =
        stats
          .map(
            ([glyph, title, n]) =>
              `<div data-total="${glyph}">${icon(glyph, 16)}${title}<strong>${n}</strong></div>`
          )
          .join('') + warnings.map((w) => `<p>${esc(w)}</p>`).join('')
      list.innerHTML = graphMarkup(plan, byId)
      apply.disabled = !!locked || next.result.noChange
      original.disabled = !preview.area
      find('[data-fit]').disabled = !preview.area
      show(false)
      if (first && preview.area) {
        first = false
        fit()
      }
    } catch (err) {
      if (app.draft !== draft || request !== op) return
      result.textContent = err.message
      if (err.status === 409) await app.refresh()
    } finally {
      if (request === op) result.removeAttribute('aria-busy')
    }
  }
  function refresh(delay = 0) {
    clearTimeout(timer)
    request = preview = focus = null
    show(false)
    original.disabled = apply.disabled = true
    list.replaceChildren()
    result.removeAttribute('aria-busy')
    const values = {
      columnGap: find('[name=columnGap]').valueAsNumber,
      rowGap: find('[name=rowGap]').valueAsNumber,
      route: find('[name=route]').checked,
    }
    if (panel.querySelector('input:invalid')) {
      result.textContent = '间距须为 0 至 1024 的整数'
      return
    }
    const op = { op: 'arrange_circuit', ids, ...values }
    request = op
    result.setAttribute('aria-busy', 'true')
    result.textContent = '正在整理…'
    timer = setTimeout(() => app.run(() => run(op)), delay)
  }
  let applied = app.preferences.circuit
  const unsubscribe = app.onPreferencesChanged(({ circuit }) => {
    if (applied === circuit) return
    applied = circuit
    for (const [key, val] of Object.entries(circuit)) {
      const input = find('[name="' + key + '"]')
      if (input.type === 'checkbox') input.checked = val
      else if (input.valueAsNumber !== val) input.value = val
    }
    refresh(140)
  })
  panel.addEventListener('input', ({ target: input }) => {
    if (!input.validity.valid) return refresh()
    const value = input.type === 'checkbox' ? input.checked : input.valueAsNumber
    if (app.preferences.circuit[input.name] === value) return refresh()
    app.run(() => app.updatePreferences({ circuit: { [input.name]: value } }))
  })
  panel.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      ev.stopPropagation()
      draft.close()
    }
  })
  panel.addEventListener('click', (ev) => {
    const b = ev.target.closest('button')
    if (!b || b.disabled) return
    if (b.hasAttribute('data-cancel')) return draft.close()
    if (b === original) return show(!before)
    if (b.hasAttribute('data-fit')) return fit()
    if (b.dataset.part) {
      const id = +b.dataset.part
      highlight(id)
      const [cx, cy] = center((before ? view.byId : preview.byId)[id].rect)
      view.cx = cx
      view.cy = cy
      view.zoom = Math.max(view.zoom, 2)
      view.dirty = true
      return app.draw()
    }
    if (b === apply && preview && !app.busy)
      app.run(async () => {
        const { op, area } = preview
        panel.inert = apply.disabled = true
        try {
          await app.edit([op], '整理电路', { expected: scene, select: ids })
          if (area) view.fit(area, 0.12, 5)
          app.draw()
        } catch (err) {
          if (err.status === 409) await app.refresh()
          else {
            panel.inert = apply.disabled = false
            toast(err.message, true)
          }
        }
      })
  })
  list.addEventListener('pointerover', (ev) =>
    highlight(+ev.target.closest('[data-part]')?.dataset.part || null)
  )
  list.addEventListener('pointerleave', () => highlight(null))
  refresh()
  view.canvas.focus({ preventScroll: true })
}

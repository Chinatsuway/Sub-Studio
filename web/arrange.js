import { call, guard } from './client.js'
import { $, actionBtn, esc, icon, pickOptions } from './ui.js'
import { helpFor } from './property-hints.js'
import { propertyName } from './zh.js'
import { bounds } from './view.js'
import { moveTargets } from './transform.js'

const commands = {
  left: ['left', 'align-start-vertical', '左对齐'],
  cx: ['centerX', 'align-center-vertical', '水平居中'],
  right: ['right', 'align-end-vertical', '右对齐'],
  dx: ['distributeX', 'align-horizontal-space-between', '水平分布'],
  top: ['top', 'align-start-horizontal', '顶部对齐'],
  cy: ['centerY', 'align-center-horizontal', '垂直居中'],
  bottom: ['bottom', 'align-end-horizontal', '底部对齐'],
  dy: ['distributeY', 'align-vertical-space-between', '垂直分布'],
}
const centerLabels = { both: '舱内居中', x: '舱内水平居中', y: '舱内垂直居中' }
const settingsButton = `<button data-arrange-settings popovertarget="arrange-options" title="排列设置" aria-label="排列设置" aria-expanded="false">${icon('sliders-horizontal', 16)}</button>`
const hint = (key) => helpFor(key, 'Arrange')
const title = (key) => propertyName(key, 'Arrange')

export function arrangementTools(app, list) {
  if (!list.length || list.every((e) => e.parent || e.wire)) return ''
  const multi = list.length > 1
  const center = list.every((e) => e.kind !== 'Hull')
  const align = Object.entries(commands)
    .map(([key, [, glyph, label]]) => actionBtn('align-' + key, glyph, '', label))
    .join('')
  return `<div class="arrange-group">
    ${
      multi
        ? `<div class="arrange-title"><strong>排列</strong>${settingsButton}</div>
    <div class="order-tools">${align}</div>`
        : ''
    }
    <div class="actions arrange-actions">
      ${center ? actionBtn('align-center', 'focus', centerLabels[app.arrangeSettings.centerAxis]) : ''}
      <button data-mirror title="镜像复制">${icon('flip-horizontal-2', 15)}镜像复制</button>
      ${!multi && center ? settingsButton : ''}
    </div>
  </div>`
}

function options(app) {
  const panel = document.createElement('div')
  panel.id = 'arrange-options'
  panel.popover = 'auto'
  panel.setAttribute('role', 'group')
  panel.setAttribute('aria-label', '排列设置')
  const choices = (key, values) => `<label class="property" ${hint(key)}>
      <span>${esc(title(key))}</span><select name="${key}">${pickOptions(values, app.arrangeSettings[key])}</select>
    </label>`
  panel.innerHTML = `<div class="arrange-title"><strong>排列设置</strong><button data-restore title="恢复默认设置" aria-label="恢复默认设置">${icon('rotate-ccw', 16)}</button></div>
    ${choices('reference', { selection: '整个选区', first: '最先选中的部件', last: '最后选中的部件', room: '所属舱室' })}
    ${choices('basis', { gaps: '边缘间距', centers: '中心距离' })}
    <div class="arrange-spacing" ${hint('spacing')}>
      <label class="property"><span>${title('spacing')}</span><input type="checkbox" name="fixed"></label>
      <input type="number" name="spacing" min="0" step="1" required aria-label="间距"><span>px</span>
    </div>
    ${choices('centerAxis', { both: '水平和垂直', x: '仅水平', y: '仅垂直' })}`
  document.body.append(panel)
  function sync() {
    const s = app.arrangeSettings
    for (const input of panel.querySelectorAll('input,select')) {
      if (input.type === 'checkbox') input.checked = s[input.name]
      else if (input.value !== String(s[input.name])) input.value = s[input.name]
    }
    panel.querySelector('[name=spacing]').disabled = !s.fixed
    const center = $('[data-action=align-center]')
    if (center) {
      const label = centerLabels[s.centerAxis]
      center.innerHTML = icon('focus', 15) + esc(label)
      center.setAttribute('aria-label', label)
      center.title = label
    }
  }
  let anchor
  app.onPreferencesChanged(({ arrange }) => {
    if (app.arrangeSettings === arrange) return
    app.arrangeSettings = arrange
    sync()
  })
  panel.querySelector('[data-restore]').onclick = () =>
    app.run(() => app.updateArrangeSettings(app.preferenceDefaults.arrange))
  panel.addEventListener('input', ({ target }) => {
    if (!target.validity.valid) return
    const value =
      target.type === 'number'
        ? target.valueAsNumber
        : target.type === 'checkbox'
          ? target.checked
          : target.value
    app.run(() => app.updateArrangeSettings({ [target.name]: value }))
  })
  panel.addEventListener('change', ({ target }) => {
    if (!target.validity.valid) sync()
  })
  panel.addEventListener('keydown', (ev) => ev.stopPropagation())
  panel.addEventListener('beforetoggle', ({ newState }) =>
    anchor?.setAttribute('aria-expanded', String(newState === 'open'))
  )
  panel.addEventListener('toggle', ({ newState }) => {
    if (newState === 'open') panel.querySelector('select').focus({ preventScroll: true })
  })
  window.addEventListener('resize', () => panel.hidePopover())
  return (button) => {
    anchor = button
    sync()
    const r = button.getBoundingClientRect()
    panel.style.top = Math.max(8, Math.min(innerHeight - 238, r.bottom + 4)) + 'px'
    panel.style.right = Math.max(8, Math.round(innerWidth - r.right)) + 'px'
  }
}

function selection(app) {
  const ids = app.getIds()
  const rows = moveTargets(app.view, ids)
  const locked = [...ids.map((n) => app.view.byId[n]), ...rows].find(
    (e) => app.view.isLocked(e) || app.view.layerHidden(e)
  )
  if (locked) throw Error(locked.name + ' 所在的图层已锁定或隐藏')
  return ids
}

function lockCheck(view, next) {
  const { changed, created } = next.result
  const ids = new Set([...changed, ...created])
  const locked = next.entities.find((e) => ids.has(e.id) && (view.isLocked(e) || view.layerHidden(e)))
  if (locked) throw Error(locked.name + ' 所在的图层已锁定或隐藏')
}

export function installArrangement(app) {
  app.arrangeSettings = app.preferences.arrange
  app.updateArrangeSettings = (arrange) => app.updatePreferences({ arrange })
  const openOptions = options(app)
  document.addEventListener('click', (ev) => {
    const button = ev.target.closest('[data-arrange-settings]')
    if (button) return openOptions(button)
    if (ev.target.closest('[data-mirror]')) app.run(() => app.mirror())
  })
  app.arrange = async (key) => {
    if (app.busy) return
    app.draft?.close()
    const { view, scene, arrangeSettings: s } = app
    const ids = selection(app)
    const op = { op: 'arrange', ids }
    let label
    if (key === 'center') {
      op.mode = 'center'
      op.axis = s.centerAxis
      op.reference = 'room'
      label = centerLabels[s.centerAxis]
    } else {
      const [mode, , name] = commands[key]
      label = name
      op.mode = mode
      if (key === 'dx' || key === 'dy') {
        op.basis = s.basis
        if (s.fixed) op.spacing = s.spacing
      } else op.reference = s.reference
    }
    const next = await call('scene', { ...guard(scene), operations: [op] })
    if (app.scene !== scene || app.getIds().join() !== ids.join()) return
    if (next.result.noChange) return
    lockCheck(view, next)
    return app.edit([op], label, { expected: scene })
  }
  app.mirror = (axis) => startMirror(app, axis || app.arrangeSettings.axis)
}

function reflected([x, y, w, h], axis, value) {
  return axis === 'x' ? [2 * value - x - w, y, w, h] : [x, 2 * value - y + h, w, h]
}

function startMirror(app, axis) {
  if (app.busy) return
  const { scene, view } = app
  const ids = selection(app)
  const originals = moveTargets(view, ids).filter((e) => !e.parent && !e.wire)
  if (!originals.length) throw Error('请选择画布上的部件')
  app.draft?.close()
  app.tool('select')
  if (view.mode === 'clean') app.mode('design')
  const panel = document.createElement('div')
  panel.id = 'mirror-preview'
  panel.setAttribute('role', 'group')
  panel.setAttribute('aria-label', '镜像复制')
  panel.innerHTML = `<div class="mirror-controls">
    <button data-axis="x" title="以竖线为轴，左右镜像">${icon('flip-horizontal-2', 15)}竖轴</button>
    <button data-axis="y" title="以横线为轴，上下镜像">${icon('flip-vertical-2', 15)}横轴</button>
    <label ${hint('position')}><span></span><input type="number" step="0.5" required aria-label="镜像轴位置"></label>
    <button data-pick-axis title="在画布上指定镜像轴" aria-label="在画布上指定镜像轴">${icon('crosshair', 16)}</button>
    <button data-view-pair title="查看原件和副本" aria-label="查看原件和副本">${icon('maximize', 15)}</button>
    <button class="solid" data-apply-mirror disabled>复制</button>
    <button data-cancel-mirror title="取消 (Esc)" aria-label="取消">${icon('x', 17)}</button>
  </div><div class="mirror-status" role="status"></div>`
  $('#stage').append(panel)
  const find = (q) => panel.querySelector(q)
  const field = find('input'),
    status = find('[role=status]'),
    apply = find('[data-apply-mirror]'),
    pick = find('[data-pick-axis]')
  const source = bounds(originals.map((e) => e.rect))
  let valid,
    request,
    timer,
    box,
    picking = false,
    committing = false
  const live = () => app.draft === draft
  const draft = {
    close() {
      if (!live()) return
      clearTimeout(timer)
      panel.remove()
      view.transformed = null
      view.draftGuide = null
      view.canvas.style.cursor = 'default'
      app.draft = null
      view.dirty = true
      app.draw()
    },
  }
  app.draft = draft
  function change(value, delay = 0) {
    clearTimeout(timer)
    valid = request = null
    if (view.transformed) {
      view.transformed = null
      view.dirty = true
    }
    apply.disabled = true
    status.classList.remove('danger')
    if (value != null) field.value = value
    if (!field.validity.valid) {
      status.textContent = '坐标以 0.5 像素为单位'
      app.draw()
      return
    }
    const position = field.valueAsNumber
    box = reflected(source, axis, position)
    request = { op: 'mirror', ids, axis, position }
    const op = request
    status.textContent = '预览中…'
    app.draw()
    timer = setTimeout(() => load(op), delay)
  }
  async function load(op) {
    try {
      const next = await call('scene', { ...guard(scene), operations: [op] })
      if (!live() || op !== request) return
      lockCheck(view, next)
      const byId = Object.fromEntries(next.entities.map((e) => [e.id, e]))
      const { pasted, newIssues, arrangements } = next.result
      const info = arrangements[0]
      const overlaps = newIssues.filter((i) => i.code === 'overlap').map((i) => i.ids)
      view.transformed = { entities: next.entities, byId, order: next.entities, overlaps }
      view.dirty = true
      status.textContent = [
        '镜像复制 · ' + pasted.length + ' 个对象',
        info.externalWires.length && '略过 ' + info.externalWires.length + ' 根外接线',
        info.fixedOrientation.length && info.fixedOrientation.length + ' 个保留原朝向',
        newIssues.length && '新增 ' + newIssues.length + ' 个问题',
      ]
        .filter(Boolean)
        .join('　')
      status.classList.toggle('danger', !!newIssues.length)
      valid = { op, scene: next }
      apply.disabled = picking
      app.draw()
    } catch (error) {
      if (!live() || op !== request) return
      status.classList.add('danger')
      status.textContent = error.message
      if (error.status === 409) await app.refresh()
    }
  }
  function setPicking(active) {
    picking = active
    pick.classList.toggle('active', picking)
    pick.setAttribute('aria-pressed', String(picking))
    apply.disabled = picking || !valid
    view.canvas.style.cursor = picking ? 'crosshair' : 'default'
    const point = (p) => Math.round(p[axis === 'x' ? 0 : 1] * 2) / 2
    draft.hover = picking
      ? (p) => {
          if (!p || point(p) === field.valueAsNumber) return
          change(point(p), 80)
        }
      : null
    draft.pick = picking
      ? (p) => {
          if (point(p) !== field.valueAsNumber) change(point(p))
          setPicking(false)
          return true
        }
      : null
    if (picking) view.canvas.focus({ preventScroll: true })
  }
  function choose(next) {
    axis = next
    setPicking(false)
    for (const b of panel.querySelectorAll('[data-axis]')) {
      b.classList.toggle('active', b.dataset.axis === axis)
      b.setAttribute('aria-pressed', String(b.dataset.axis === axis))
    }
    find('label span').textContent = axis.toUpperCase()
    const [x, y, w, h] = source
    const low = axis === 'x' ? x : y - h,
      high = axis === 'x' ? x + w : y
    change(low <= 0 && high >= 0 ? Math.round(2 * high + view.step) / 2 : 0)
  }
  async function commit() {
    if (!valid || apply.disabled || committing || app.busy) return
    committing = true
    panel.inert = true
    try {
      lockCheck(view, valid.scene)
      const result = await app.edit([valid.op], '镜像复制', { selectPasted: true, expected: scene })
      if (result?.result?.committed) draft.close()
    } finally {
      committing = false
      panel.inert = false
    }
  }
  view.draftGuide = (g, v) => {
    if (!request) return
    const a = axis === 'x'
    const at = v.screen(request.position, request.position)[a ? 0 : 1]
    g.save()
    g.beginPath()
    g.moveTo(a ? at : 0, a ? 0 : at)
    g.lineTo(a ? at : v.w, a ? v.h : at)
    g.setLineDash([8, 5])
    g.lineWidth = 2
    g.strokeStyle = '#fb6373'
    g.stroke()
    g.strokeStyle = '#65f1ff'
    g.fillStyle = '#65f1ff1a'
    g.lineWidth = 1.5
    if (valid) g.setLineDash([])
    for (const e of originals) {
      const rect = v.pixels(reflected(e.rect, axis, request.position))
      g.strokeRect(...rect)
      g.fillRect(...rect)
    }
    g.restore()
  }
  panel.addEventListener('click', (ev) => {
    const b = ev.target.closest('button')
    if (!b || b.disabled) return
    if (b.dataset.axis) {
      app.run(() => app.updateArrangeSettings({ axis: b.dataset.axis }))
      choose(b.dataset.axis)
    } else if (b === pick) setPicking(!picking)
    else if (b === apply) app.run(commit)
    else if (b.hasAttribute('data-view-pair')) {
      if (!box) return
      app.autoFit = false
      view.fit(bounds([source, box]), 0.15, 3)
      app.draw()
    } else draft.close()
  })
  field.addEventListener('input', () => {
    setPicking(false)
    change(null, 140)
  })
  panel.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      ev.preventDefault()
      draft.close()
    } else if (ev.key === 'Enter' && ev.target === field) {
      ev.preventDefault()
      app.run(commit)
    }
    ev.stopPropagation()
  })
  choose(axis)
}

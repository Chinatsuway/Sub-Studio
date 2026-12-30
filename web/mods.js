import { call, guard } from './client.js'
import { actionBtn, close, dialog, empty, esc, icon, num, pickOptions, searchBox, toast } from './ui.js'

const sources = { local: '本地 Mod', workshop: '创意工坊', other: '其他来源' }
const filters = { all: '全部', enabled: '已启用', disabled: '未启用' }
const same = (a, b) => a.length === b.length && a.every((key, i) => key === b[i])

function packageRow(pkg, rank, total, changed, locked) {
  const { name, key, workshopId, source, version, path, count, error } = pkg
  const on = rank > 0
  const title = [name, path, error].filter(Boolean).join('\n')
  const meta = [sources[source], workshopId, version].filter(Boolean).map(esc).join(' · ')
  const step = (direction, text, glyph, limit) =>
    `<button type="button" data-mod-step="${direction}" ${limit ? 'disabled' : ''} aria-label="${text} ${esc(name)}" title="${text} (Alt+${direction < 0 ? '↑' : '↓'})">${icon(glyph, 16)}</button>`
  return `<div class="pkg ${on ? 'is-on' : ''} ${changed ? 'is-changed' : ''}" data-mod-key="${esc(key)}">
    ${on ? '<span class="mod-handle" data-mod-drag draggable="true" title="拖动排序"></span>' : '<span></span>'}
    <code>${on ? String(rank).padStart(2, '0') : ''}</code>
    <label title="${esc(title)}">
      <span class="mod-name"><strong>${esc(name)}</strong><small>${meta}</small>
        ${error ? `<small class="mod-issue">${esc(error)}</small>` : ''}</span>
      <span class="mod-defs">${count == null ? '' : num(count) + ' 项'}</span>
      <input type="checkbox" role="switch" aria-label="${esc(name)}" data-mod-toggle ${on ? 'checked' : ''} ${locked ? 'disabled' : ''}>
    </label>
    <div class="mod-steps">${on ? step(-1, '上移', 'chevron-up', rank === 1) + step(1, '下移', 'chevron-down', rank === total) : ''}</div>
  </div>`
}

export async function modLoader(app) {
  const m = dialog(
    'Mod 加载器',
    `<div class="mod-tools">
       <div class="mod-filters" role="group" aria-label="启用状态">${Object.entries(filters)
         .map(([id, label]) => `<button data-mod-filter="${id}">${label} <b></b></button>`)
         .join('')}</div>
       ${searchBox('package-search', '名称或创意工坊 ID')}
       <select id="mod-source" aria-label="Mod 来源"><option value="">全部来源</option>${pickOptions(sources, '')}</select>
     </div>
     <div class="mod-summary">
       <div id="mod-core"></div>
       <span id="mod-total"></span>
       <button id="mod-alerts" hidden aria-expanded="false" aria-controls="mod-warning-list"></button>
       <span class="spacer"></span>
       <button id="mod-reset">${icon('rotate-ccw', 15)}载入游戏配置</button>
       <button id="mod-reload">${icon('refresh-cw', 15)}重新读取</button>
     </div>
     <pre class="scroll" id="mod-warning-list" hidden></pre>
     <div class="mod-column-head"><span>顺序</span><span>Mod 名称</span><span>已载入</span><span>启用</span><span>排序</span></div>
     <div class="pkg-list scroll">${empty('正在读取 Mod…', 'package')}</div>
     <div class="mod-message" role="status" hidden></div>`,
    `<label class="mod-save" title="更新 config_player.xml 中的 Mod 和加载顺序"><input type="checkbox" id="mod-write-game">同时写入游戏配置</label>
     <span class="mod-changes" aria-live="polite"></span><span class="spacer"></span>
     ${actionBtn('close', '', '取消', '取消', 'outline')}
     <button id="mod-apply" class="solid" disabled></button>`,
    'mod-loader'
  )
  const get = (q) => m.querySelector(q)
  const search = get('#package-search'),
    source = get('#mod-source'),
    list = get('.pkg-list')
  const reset = get('#mod-reset'),
    reload = get('#mod-reload'),
    save = get('#mod-write-game'),
    apply = get('#mod-apply')
  const alerts = get('#mod-alerts'),
    warnings = get('#mod-warning-list'),
    message = get('.mod-message')
  const tabs = [...m.querySelectorAll('[data-mod-filter]')]
  let state,
    byKey,
    loaded,
    order,
    active,
    filter = 'all',
    busy = false,
    failure = ''

  const enabled = () => order.filter((key) => active.has(key))
  function stage(keys) {
    active = new Set(keys)
    order = keys.concat(state.items.map((p) => p.key).filter((key) => !active.has(key)))
  }
  function update() {
    const draft = enabled()
    const previous = save.checked ? state.gameEnabled : state.enabled
    const previousSet = save.checked ? new Set(previous) : loaded
    const added = draft.filter((k) => !previousSet.has(k)).length
    const removed = previous.filter((k) => !active.has(k)).length
    const moved = !same(
      draft.filter((k) => previousSet.has(k)),
      previous.filter((k) => active.has(k))
    )
    const changes = [added && `启用 ${added}`, removed && `停用 ${removed}`, moved && '已调整顺序'].filter(
      Boolean
    )
    const follows = same(draft, state.gameEnabled)
    const editorChanged = !same(draft, state.enabled)
    reset.disabled = follows
    get('.mod-changes').textContent =
      changes.join(' · ') || (!save.checked && !state.followsGame ? '仅在编辑器中生效' : '')
    apply.disabled = busy || (!editorChanged && !(save.checked && !follows))
    apply.innerHTML = save.checked ? icon('save', 16) + '应用并写入游戏' : icon('check', 16) + '应用到编辑器'
    const notes = [
      !state.canWrite && state.writeReason,
      save.checked && state.gameRunning && '游戏正在运行，保存设置时可能覆盖这些改动。',
      save.checked && state.autoOrder && '游戏会按依赖排序。',
    ]
    message.textContent = failure || notes.filter(Boolean).join(' ')
    message.hidden = !message.textContent
    message.classList.toggle('mod-issue', !!failure)
  }
  function render() {
    const q = search.value.trim().toLowerCase().split(/\s+/)
    const draft = enabled()
    const positions = new Map(draft.map((key, i) => [key, i + 1]))
    const counts = { all: order.length, enabled: active.size, disabled: order.length - active.size }
    for (const tab of tabs) {
      const id = tab.dataset.modFilter
      tab.setAttribute('aria-pressed', String(filter === id))
      tab.querySelector('b').textContent = counts[id]
    }
    const top = list.scrollTop
    list.innerHTML =
      order
        .map((key) => {
          const p = byKey.get(key)
          const on = active.has(key)
          if (filter !== 'all' && on !== (filter === 'enabled')) return ''
          if (source.value && source.value !== p.source) return ''
          const match = (p.name + ' ' + p.workshopId).toLowerCase()
          if (!q.every((word) => match.includes(word))) return ''
          const locked = p.error && !loaded.has(key) && !state.gameEnabled.includes(key)
          const wasOn = save.checked ? state.gameEnabled.includes(key) : loaded.has(key)
          return packageRow(p, positions.get(key), draft.length, wasOn !== on, locked)
        })
        .join('') || empty('没有符合条件的 Mod')
    list.scrollTop = top
    update()
  }
  function filterItems() {
    list.scrollTop = 0
    render()
  }
  function setBusy(value) {
    busy = value
    get('.dialog-body').inert = value
    get('.dialog-actions').inert = value
    get('.dialog-head button').disabled = value
    if (value) apply.disabled = true
  }
  const cancelBusy = (ev) => {
    if (busy) ev.preventDefault()
  }
  m.addEventListener('cancel', cancelBusy)
  m.addEventListener('close', () => m.removeEventListener('cancel', cancelBusy), { once: true })

  async function read(refresh) {
    if (busy) return
    const draft = state && !same(enabled(), state.enabled) ? enabled() : null
    setBusy(true)
    apply.textContent = '正在读取…'
    try {
      if (refresh) {
        await app.refresh()
        await call('reload', guard(app.scene))
        await app.refresh()
      }
      const mods = await call('mods')
      if (!list.isConnected || !m.open) return
      state = mods
      byKey = new Map(state.items.map((p) => [p.key, p]))
      loaded = new Set(state.enabled)
      stage(draft ? draft.filter((k) => byKey.has(k)) : state.enabled)
      failure = draft && draft.length !== active.size ? '有 Mod 已移除，请核对启用列表。' : ''
      save.checked = false
      save.disabled = !state.canWrite
      get('#mod-core').innerHTML =
        icon('lock', 14) + esc(state.core.name.toLowerCase() === 'vanilla' ? '原版' : state.core.name)
      get('#mod-core').title = `核心内容包 · ${state.core.name} · ${num(state.core.count)} 项`
      get('#mod-total').textContent = `物品与结构 ${num(Object.keys(app.catalog.prefabs).length)} 项`
      const problems = [...app.catalog.warnings, ...app.view.art.failed]
      alerts.hidden = !problems.length
      alerts.innerHTML = icon('triangle-alert', 14) + `${problems.length} 条资源提示`
      alerts.setAttribute('aria-expanded', 'false')
      warnings.hidden = true
      warnings.textContent = problems.join('\n')
      render()
    } catch (err) {
      if (!state) {
        close()
        toast(err.message, true)
      } else failure = err.message
    } finally {
      if (list.isConnected) {
        setBusy(false)
        if (state) update()
      }
    }
  }
  alerts.onclick = () => {
    warnings.hidden = !warnings.hidden
    alerts.setAttribute('aria-expanded', String(!warnings.hidden))
  }
  for (const tab of tabs)
    tab.onclick = () => {
      filter = tab.dataset.modFilter
      filterItems()
    }
  source.onchange = search.oninput = filterItems
  reset.onclick = () => {
    stage(state.gameEnabled)
    filterItems()
  }
  reload.onclick = () => read(true)
  save.onchange = render
  apply.onclick = async () => {
    setBusy(true)
    apply.textContent = '正在应用…'
    try {
      const result = await call('apply_mods', {
        ...guard(app.scene),
        token: state.token,
        enabled: enabled(),
        writeGame: save.checked,
      })
      await app.refresh()
      if (list.isConnected) close()
      toast(result.gameWritten ? '已应用并写入游戏配置' : '已应用到 SubStudio')
    } catch (err) {
      failure = err.message
      if (list.isConnected) {
        setBusy(false)
        update()
      }
    }
  }
  function focusKey(key, selector = '[data-mod-toggle]') {
    const row = [...list.children].find((el) => el.dataset.modKey === key)
    const control = row?.querySelector(selector)
    const target = control && !control.disabled ? control : row?.querySelector('[data-mod-toggle]')
    target?.focus({ preventScroll: true })
    row?.scrollIntoView({ block: 'nearest' })
  }
  list.onchange = (ev) => {
    if (!ev.target.matches('[data-mod-toggle]')) return
    const row = ev.target.closest('[data-mod-key]')
    const key = row.dataset.modKey
    if (ev.target.checked) {
      if (!loaded.has(key)) {
        const last = order.findLastIndex((k) => active.has(k))
        const index = order.indexOf(key)
        if (index > last + 1) {
          order.splice(index, 1)
          order.splice(last + 1, 0, key)
        }
      }
      active.add(key)
    } else active.delete(key)
    const next = row.nextElementSibling || row.previousElementSibling
    render()
    focusKey(filter === 'all' ? key : next?.dataset.modKey)
  }
  function move(key, target, selector) {
    if (!target || key === target) return
    const start = order.indexOf(key),
      end = order.indexOf(target)
    order.splice(start, 1)
    order.splice(end, 0, key)
    render()
    focusKey(key, selector)
  }
  function step(row, direction) {
    const key = row.dataset.modKey
    if (!active.has(key)) return
    const draft = enabled()
    move(key, draft[draft.indexOf(key) + direction], `[data-mod-step="${direction}"]`)
  }
  list.onclick = (ev) => {
    const b = ev.target.closest('[data-mod-step]')
    if (b) step(b.closest('.pkg'), Number(b.dataset.modStep))
  }
  get('.dialog-body').addEventListener('keydown', (ev) => {
    if (ev.isComposing) return
    const row = ev.target.closest('.pkg')
    if (ev.key === '/' && ev.target !== search) {
      ev.preventDefault()
      search.focus()
      search.select()
    } else if (ev.target === search && ev.key === 'Escape' && search.value) {
      ev.preventDefault()
      ev.stopPropagation()
      search.value = ''
      filterItems()
    } else if (['ArrowUp', 'ArrowDown'].includes(ev.key)) {
      const up = ev.key === 'ArrowUp'
      if (row && ev.altKey) {
        ev.preventDefault()
        step(row, up ? -1 : 1)
      } else if (row || (ev.target === search && !up)) {
        ev.preventDefault()
        const toggles = [...list.querySelectorAll('[data-mod-toggle]:enabled')]
        const index = row ? toggles.indexOf(row.querySelector('[data-mod-toggle]')) : -1
        if (up && index < 1) search.focus()
        else toggles[index + (up ? -1 : 1)]?.focus()
      }
    }
  })
  let drag, over
  function clearDrag() {
    drag?.classList.remove('is-dragging')
    over?.classList.remove('drop-before', 'drop-after')
    drag = over = null
  }
  list.ondragstart = (ev) => {
    if (!ev.target.matches('[data-mod-drag]')) return
    drag = ev.target.closest('.pkg')
    ev.dataTransfer.effectAllowed = 'move'
    ev.dataTransfer.setData('application/x-substudio-mod', drag.dataset.modKey)
    ev.dataTransfer.setDragImage(drag, 16, drag.offsetHeight / 2)
    drag.classList.add('is-dragging')
  }
  list.ondragover = (ev) => {
    if (!drag) return
    const target = ev.target.closest('.pkg.is-on')
    over?.classList.remove('drop-before', 'drop-after')
    over = target
    if (!over || over === drag) return
    ev.preventDefault()
    ev.dataTransfer.dropEffect = 'move'
    over.classList.add(over.offsetTop < drag.offsetTop ? 'drop-before' : 'drop-after')
  }
  list.ondrop = (ev) => {
    if (!drag) return
    ev.preventDefault()
    ev.stopPropagation()
    const key = drag.dataset.modKey,
      target = ev.target.closest('.pkg.is-on')?.dataset.modKey
    clearDrag()
    move(key, target)
  }
  list.ondragend = clearDrag
  await read(false)
  if (list.isConnected) search.focus()
}

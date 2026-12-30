import { slotLabel } from './zh.js'
import { call, guard } from './client.js'
import { $, $$, actionBtn, close, dialog, esc, icon, tipEvent, toast } from './ui.js'
import { center } from './view.js'

export function slotRule(c, slot) {
  return c.rules.find((r) => slot >= r.start && slot < r.start + r.count)
}

export function slotAccepts(rule, prefab, item) {
  if (prefab?.kind !== 'Item') return false
  if (!rule?.accept.length) return true
  const tags = [prefab.identifier, prefab.tags, item?.attrs?.Tags, item?.attrs?.tags]
    .join(',')
    .toLowerCase()
    .split(',')
    .map((tag) => tag.trim())
  return rule.accept.some(
    ({ items, exclude, variants }) =>
      (items.some((tag) => tags.includes(tag)) || (variants && items.includes(prefab.variantOf))) &&
      !exclude.some((tag) => tags.includes(tag))
  )
}

export function inventorySlots(
  entity,
  view,
  interactive = false,
  dense = localStorage.getItem('substudio.compactSlots') === '1'
) {
  if (!entity.containers?.length) return ''
  const guides = view.prefabs[entity.key]?.hud?.['itemcontainer.sloticon']
  const size = `<button data-slot-size title="切换格子大小">${icon(dense ? 'maximize-2' : 'minimize-2', 14)}${dense ? '放大' : '紧凑'}</button>`
  const rows = entity.containers
    .filter((c) => !interactive || (c.drawInventory && c.allowDragAndDrop && c.capacity))
    .map((c, position) => {
      const used = c.slots.filter((s) => s.length).length
      const columns = Math.min(c.slotsPerRow, c.slots.length)
      const icons = guides?.[c.index]
      const cells = c.slots
        .map((stack, i) => {
          const item = view.byId[stack.at(-1)]
          const rule = slotRule(c, i)
          const label = slotLabel(rule, view.prefabs)
          const heading =
            rule?.start === i && c.rules.length > 1 && (i > 0 || label) && (!interactive || i % columns === 0)
              ? `<span class="slot-group">${esc(label || '专用槽位')}</span>`
              : ''
          const description = item ? item.name + ' × ' + stack.length + '  #' + item.id : label || '空槽位'
          const title = `槽位 ${i + 1} · ${description}`
          const guide = icons?.[i] ?? icons?.[-1]
          return `${heading}<button class="slot ${item ? 'filled' : ''}" data-stow="${entity.id}" data-index="${c.index}" data-slot="${i}" ${item ? 'draggable="true" data-item="' + item.id + '"' : ''} aria-label="${esc(title)}" title="${esc(title)}">
        <span class="slot-index">${i + 1}</span>${item ? '<canvas data-pic="' + esc(item.key) + '"></canvas>' : guide ? `<img alt="" class="slot-guide" src="${guide}">` : icon('plus', 17)}
        ${stack.length ? '<b>×' + stack.length + '</b>' : ''}</button>`
        })
        .join('')
      const heading =
        interactive && entity.containers.length === 1
          ? '库存'
          : `容器 ${c.index + 1}${c.drawInventory && c.allowDragAndDrop ? '' : ' · 内部'}`
      return `<div class="inventory-head"><strong>${heading}</strong><span>${used} / ${c.capacity} 个槽位</span>${position === 0 ? size : ''}</div><div class="slots" style="--slot-columns:${columns}">${cells}</div>`
    })
    .join('')
  return `<div class="inventory ${dense ? 'compact-slots' : ''}">${rows}</div>`
}

function chooseCount(app, item, target, max, submit) {
  const { slot, used, limit } = target
  dialog(
    '放入物品',
    `<div class="stock-item"><canvas data-pic="${esc(item.key)}"></canvas>
      <div><strong>${esc(item.name)}</strong><small>槽位 ${slot + 1}　已有 ${used} / ${limit}</small></div></div>
      <div class="stock-step">
        <button id="stock-minus" aria-label="减少数量">${icon('minus', 16)}</button>
        <input id="stock-count" type="number" aria-label="放入数量" min="1" max="${max}" step="1" value="1" required>
        <button id="stock-plus" aria-label="增加数量">${icon('plus', 16)}</button>
        <button id="stock-max">最大 ${max}</button>
      </div>
      <input id="stock-range" type="range" aria-label="调整数量" min="1" max="${max}" step="1" value="1">`,
    `<output id="stock-total" for="stock-count"></output>` +
      actionBtn('close', '', '取消', '取消', 'outline') +
      '<button id="confirm" class="solid"></button>',
    'stock-dialog'
  )
  app.requestIcons()
  const input = $('#stock-count'),
    slider = $('#stock-range'),
    confirm = $('#confirm')
  function update(n) {
    if (n !== undefined) input.value = n
    const value = input.valueAsNumber
    const valid = input.validity.valid
    confirm.disabled = !valid
    confirm.textContent = valid ? '放入 ' + value + ' 件' : '放入'
    $('#stock-total').textContent = valid ? `放入后 ${used + value} / ${limit}` : `数量范围 1 – ${max}`
    input.setAttribute('aria-invalid', String(!valid))
    $('#stock-minus').disabled = value <= 1
    $('#stock-plus').disabled = value >= max
    if (valid) slider.value = value
  }
  input.oninput = () => update()
  slider.oninput = () => update(slider.value)
  $('#stock-max').onclick = () => update(max)
  $('#stock-minus').onclick = () => {
    input.stepDown()
    update()
  }
  $('#stock-plus').onclick = () => {
    input.stepUp()
    update()
  }
  confirm.onclick = () =>
    app.run(async () => {
      if (!input.validity.valid || app.busy) return
      confirm.disabled = true
      try {
        await submit(input.valueAsNumber)
      } finally {
        if (confirm.isConnected) update()
      }
    })
  update()
  input.focus()
  input.select()
}

export async function requestStore(app, entity, index, slot, source) {
  const scene = guard(app.scene)
  const target = { container: entity.id, index, slot }
  const existing = source.id != null
  const ref = existing ? { id: source.id } : { identifier: source.key }
  const item = existing ? app.view.byId[source.id] : app.catalog.prefabs[source.key]
  const stack =
    source.slot === undefined
      ? [source.id]
      : app.view.byId[item.parent].containers[source.index].slots[source.slot]
  const check = () => {
    if (app.scene.session !== scene.session || app.scene.revision !== scene.revision)
      throw Error('蓝图已变更，请重新选择槽位')
  }
  const room = await call('capacity', { ...scene, ...target, ...ref })
  check()
  if (room.alreadyContained) throw Error('物品已在这个槽位中')
  if (!room.remaining) throw Error(`槽位已满（${room.used} / ${room.limit}）`)
  const max = existing ? Math.min(room.remaining, stack.length) : room.remaining
  async function submit(count) {
    const ops = existing
      ? stack.slice(-count).map((id) => ({ op: 'contain', id, ...target }))
      : [{ op: 'stock', ...ref, ...target, count }]
    const label = `${item.name} ×${count}`
    await app.edit(() => {
      check()
      return ops
    }, '放入 ' + label)
    if ($('#modal').open) close()
    const placed = $(`[data-stow="${entity.id}"][data-index="${index}"][data-slot="${slot}"]`)
    placed?.classList.add('just-filled')
    setTimeout(() => placed?.classList.remove('just-filled'), 800)
    toast(`${label} · 槽位 ${slot + 1}（${room.used + count} / ${room.limit}）`)
  }
  if (max === 1) return submit(1)
  chooseCount(app, item, room, max, submit)
}

export function dragInventory(app) {
  const left = $('#left-content'),
    workspace = $('#studio')
  function begin(ev, source) {
    const { key, id } = source
    const mime = id ? 'application/x-substudio-item' : 'application/x-substudio'
    ev.dataTransfer.setData(mime, String(id || key))
    ev.dataTransfer.effectAllowed = id ? 'move' : 'copy'
    app.dragItem = { ...source, revision: app.scene.revision }
    tipEvent()
    workspace.classList.add('stock-drag')
    const inventory = workspace.querySelector('.inventory')
    if (inventory) {
      const fold = inventory.closest('details')
      if (fold && !fold.open) fold.open = true
      if (inventory.getBoundingClientRect().top > innerHeight - 85)
        inventory.scrollIntoView({ block: 'nearest' })
    }
  }
  function reset() {
    app.dragItem = null
    workspace.classList.remove('stock-drag')
    $$('.slot.drop-target').forEach((el) => el.classList.remove('drop-target', 'incompatible'))
    app.draw()
  }
  left.addEventListener('dragstart', (ev) => {
    const b = ev.target.closest('[data-prefab]')
    if (b) begin(ev, { key: b.dataset.prefab })
  })
  workspace.addEventListener('dragstart', (ev) => {
    const cell = ev.target.closest('[data-item]')
    if (!cell) return
    const e = app.view.byId[+cell.dataset.item]
    begin(ev, { key: e.key, id: e.id, slot: +cell.dataset.slot, index: +cell.dataset.index })
  })
  window.addEventListener('dragend', reset)
  window.addEventListener('drop', reset)
  workspace.addEventListener('dragover', (ev) => {
    const el = ev.target.closest('[data-stow]')
    const src = app.dragItem
    if (!src || !el) return
    ev.preventDefault()
    ev.dataTransfer.dropEffect = src.id ? 'move' : 'copy'
    const container = app.view.byId[el.dataset.stow].containers[+el.dataset.index]
    const rule = slotRule(container, +el.dataset.slot)
    const conflict =
      !slotAccepts(rule, app.catalog.prefabs[src.key], app.view.byId[src.id]) ||
      (el.dataset.item && app.view.byId[+el.dataset.item].key !== src.key)
    el.classList.add('drop-target')
    el.classList.toggle('incompatible', !!conflict)
  })
  workspace.addEventListener('dragleave', (ev) => {
    const el = ev.target.closest('[data-stow]')
    if (el && !el.contains(ev.relatedTarget)) el.classList.remove('drop-target', 'incompatible')
  })
  workspace.addEventListener('drop', (ev) =>
    app.run(async () => {
      const cell = ev.target.closest('[data-stow]'),
        src = app.dragItem
      if (!cell || !src) return
      ev.preventDefault()
      const { stow, index, slot } = cell.dataset
      if (src.revision !== app.scene.revision) throw Error('蓝图已变更，请重新拖动物品')
      if (src.id && app.view.byId[src.id].parent === +stow && src.index === +index && src.slot === +slot) return
      if (app.catalog.prefabs[src.key]?.kind === 'Structure') throw Error('结构无法放入容器')
      const e = app.view.byId[+stow]
      await requestStore(app, e, +index, +slot, src)
    })
  )
  workspace.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-slot-size]')
    if (!btn) return
    const dense = btn.closest('.inventory').classList.toggle('compact-slots')
    const unit = btn.closest('[data-device-id]')
    if (unit) unit.local.dense = dense
    localStorage.setItem('substudio.compactSlots', dense ? '1' : '0')
    btn.innerHTML = icon(dense ? 'maximize-2' : 'minimize-2', 14) + (dense ? '放大' : '紧凑')
    app.requestIcons()
  })
}

export async function unpack(app, src, point) {
  const e = app.view.byId[src.id]
  const [x, y] = center(e.rect)
  const op = { op: 'move', ids: [e.id], dx: Math.round(point[0] - x), dy: Math.round(point[1] - y) }
  await app.edit([{ op: 'contain', id: e.id, container: null }, op], '取出 ' + e.name, { select: [e.id] })
}

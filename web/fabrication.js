import { call, guard } from './client.js'
import { openDevicePair } from './devices.js'
import { searchParts } from './panels.js'
import { esc, icon } from './ui.js'

const pageSize = 32
const picture = (item) => `<canvas data-pic="${esc(item.identifier)}" aria-hidden="true"></canvas>`
const origin = (item) => (item.package === 'Vanilla' ? '原版' : item.package)
const caption = (item) => [item.name, item.identifier, origin(item)].filter(Boolean).join(' · ')
const range = (a, b) => (a === b ? a + '%' : Math.max(0, a) + '–' + b + '%')

function sources(data, app) {
  const inputs = data.sources
    .map((box) => {
      const label =
        box.role === 'input' ? '投料口' : box.name + ' #' + box.id + (box.role === 'output' ? ' · 产出' : '')
      const value = `<span>${esc(label)}</span><b>${box.count}</b>`
      if (box.role === 'input' || !app.view.selectable(app.view.byId[box.id])) return `<div>${value}</div>`
      return `<button type="button" title="并排查看${esc(label)}" data-fab-link="${box.id}">${icon('link', 13)}${value}</button>`
    })
    .join('')
  if (!data.showOutput || (!data.outputs.length && !data.randomOutput)) return inputs
  const totals = data.outputs
    .map(
      (item) => `<div data-fab-output="${esc(item.identifier)}" title="${esc(caption(item))}">
        ${picture(item)}<span>${esc(item.name)}</span><b>×${item.amount}</b></div>`
    )
    .join('')
  return `${inputs}<span class="fab-total">分解为</span>${totals}${data.randomOutput ? '<b title="随机产出">?</b>' : ''}`
}

function entry(item) {
  const quantity = item.available ?? item.amount
  return `<button type="button" data-recipe="${esc(item.key)}" title="${esc(caption(item))}" aria-pressed="false">
    ${picture(item)}<span>${esc(item.name)}</span>
    ${quantity > 1 ? `<small>×${quantity}</small>` : ''}${item.ready ? icon('check', 14) : ''}
    </button>`
}

function part(item, label, amount, hint, warning) {
  const title = [hint, '在部件库中查看'].filter(Boolean).join('\n')
  return `<button type="button" data-fab-part="${esc(item.identifier)}" class="fab-part ${warning ? 'fab-missing' : ''}" title="${esc(title)}">
    ${picture(item)}<span><b>${esc(item.name)}</b>${label ? `<small>${esc(label)}</small>` : ''}</span>
    <strong>${esc(amount)}</strong></button>`
}

function material(item, sources) {
  const locations = Object.entries(item.sources).map(
    ([id, count]) => `${sources.find((s) => s.id === +id)?.name || ''} #${id} ×${count}`
  )
  const options = item.alternatives.map((a) => a.name).join('、')
  const health = range(item.minCondition, item.maxCondition)
  const hint = [item.identifier, options, `耐久度 ${health}`, ...locations].filter(Boolean).join('\n')
  const label = []
  if (item.missing) label.push('缺 ' + item.missing + ' 件')
  if (item.choices > 1) label.push(item.choices + ' 种可选')
  if (item.outsideCondition || item.minCondition !== 100 || item.maxCondition !== 100)
    label.push('耐久 ' + health)
  if (!label.length && locations.length)
    label.push(
      locations.length === 1
        ? locations[0]
        : locations.map((loc) => loc.slice(loc.lastIndexOf('#'))).join(' · ')
    )
  return part(item, label.join(' · '), `${item.available} / ${item.amount}`, hint, !!item.missing)
}

function product(item, random) {
  const label = []
  if (item.otherNames?.length) label.push('搭配 ' + item.otherNames.join(' / '))
  if (item.minCondition > 0 || item.maxCondition < 100)
    label.push('原料耐久 ' + range(item.minCondition, item.maxCondition))
  if (item.outMin !== 100 || item.outMax !== 100) label.push('产出耐久 ' + range(item.outMin, item.outMax))
  if (random) label.push('权重 ' + item.weight)
  const amount = item.eligible ? '×' + item.amount : item.otherIds?.length === 0 ? '缺搭配材料' : '耐久度不符'
  return part(item, label.join(' · '), amount, caption(item), !item.eligible)
}

function detail(data, crafting) {
  const item = data.selected
  const info = data.infoText ? `<div class="fab-info">${esc(data.infoText)}</div>` : ''
  if (!item)
    return `${info}<div class="fab-empty">${icon('search-x', 24)}<button type="button" data-fab-reset>查看全部配方</button></div>`
  const cost = []
  if (item.seconds != null) cost.push(`基准 ${item.seconds} 秒`)
  if (crafting) {
    for (const skill of item.skills) cost.push(skill.name + ' ' + skill.level)
    if (item.requiredMoney || item.baseMoney) cost.push(item.requiredMoney + ' 马克')
    if (item.requiresRecipe) cost.push('需解锁配方')
    if (item.hideForNonTraitors) cost.push('叛徒专用')
  }
  if (item.condition !== 100) cost.push('耐久度 ' + item.condition + '%')
  const amount = crafting ? item.amount : 1
  const heading = `<div class="fab-result" title="${esc(caption(item))}">${picture(item)}
    <div><b>${esc(item.name)} ×${amount}</b><small>${esc(origin(item))}${item.inputId ? ' · #' + item.inputId : ''}</small></div></div>
    <div class="fab-cost">${cost.map((s) => `<span>${esc(s)}</span>`).join('')}</div>${info}`
  if (data.showOutput === false) return heading
  const output = crafting
    ? '已有 / 需求'
    : item.randomCount
      ? '随机产出 ' + item.randomCount + ' 项'
      : '单件产出'
  return `${heading}
    <div class="fab-subhead"><span>${crafting ? '材料' : '分解预览'}</span><span>${output}</span></div>
    ${crafting ? item.ingredients.map((i) => material(i, data.sources)).join('') : item.products.map((i) => product(i, item.randomCount)).join('')}`
}

export function mountFabrication(root, app, machine, previous) {
  const crafting = root.parentElement.dataset.instrument === 'fabricator'
  const state = (root.recipeState = { q: '', key: '', offset: 0, ready: false, ...previous?.recipeState })
  if (!crafting) {
    root.inputs = machine.containers[0]?.slots.flat() || []
    const fresh = previous?.inputs && root.inputs.findLast((id) => !previous.inputs.includes(id))
    if (fresh) Object.assign(state, { q: '', key: app.view.byId[fresh].key, offset: 0 })
  }
  const filter = crafting ? '材料齐全' : '已投料'
  const placeholder = crafting ? '搜索配方或 Mod' : '搜索可分解的物品'
  root.innerHTML = `<div class="fab-toolbar">
    <label>${icon('search', 15)}<input type="search" data-fab-q aria-label="${placeholder}" placeholder="${placeholder}" value="${esc(state.q)}" autocomplete="off"></label>
    <button type="button" data-fab-ready aria-pressed="${state.ready}">${icon('check', 14)}${filter}</button>
  </div>
  <div class="fab-board">
    <div class="fab-list"><div class="fab-items scroll"></div>
      <div class="fab-pagination"><button data-fab-page="-1" aria-label="上一页">${icon('arrow-left', 14)}</button>
      <output aria-live="polite"></output>
      <button data-fab-page="1" aria-label="下一页">${icon('arrow-right', 14)}</button></div></div>
    <div class="fab-preview scroll"></div>
  </div>
  <div class="fab-sources scroll"></div>`
  const get = (selector) => root.querySelector(selector)
  const list = get('.fab-items'),
    info = get('.fab-preview'),
    field = get('[data-fab-q]')
  const toggle = get('[data-fab-ready]')
  const check = guard(app.scene)
  let generation = 0,
    timer,
    selectedPage
  list.onscroll = info.onscroll = app.requestIcons

  async function load() {
    const current = ++generation
    root.setAttribute('aria-busy', 'true')
    let data
    try {
      data = await call('fabrication', { ...check, ...state, id: machine.id, limit: pageSize })
    } catch (err) {
      if (!root.isConnected || current !== generation) return
      throw err
    } finally {
      if (current === generation) root.removeAttribute('aria-busy')
    }
    if (!root.isConnected || current !== generation) return
    state.key = data.selected?.key || ''
    state.offset = data.offset
    const page = data.items.map((i) => i.key).join('\n')
    if (page !== selectedPage) {
      selectedPage = page
      list.innerHTML = data.items.map(entry).join('')
      list.scrollTop = 0
    }
    for (const node of list.querySelectorAll('[data-recipe]')) {
      const active = node.dataset.recipe === state.key
      node.setAttribute('aria-pressed', String(active))
      if (active) {
        const y = node.offsetTop
        if (y < list.scrollTop || y + node.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = y
      }
    }
    info.innerHTML = detail(data, crafting)
    const chosen = new Set(
      crafting ? data.selected?.ingredients.flatMap((i) => i.ids) : [data.selected?.inputId]
    )
    const frame = root.closest('#device')
    for (const cell of frame.querySelectorAll('.slot[data-item]')) {
      const { stow, index, slot } = cell.dataset
      if (!data.sources.some((s) => s.id === +stow && s.index === +index)) continue
      const ids = app.view.byId[stow].containers[index].slots[slot]
      cell.classList.toggle(
        'fab-stock',
        ids.some((id) => chosen.has(id))
      )
    }
    info.scrollTop = 0
    get('.fab-sources').innerHTML = sources(data, app)
    const start = data.offset + (data.total ? 1 : 0),
      end = data.offset + data.items.length
    get('.fab-pagination output').textContent =
      data.total > pageSize ? `${start}–${end} / ${data.total}` : data.total + ' 项'
    get('[data-fab-page="-1"]').disabled = !data.offset
    get('[data-fab-page="1"]').disabled = end >= data.total
    app.requestIcons()
  }
  function search(delay = 0) {
    generation++
    clearTimeout(timer)
    state.q = field.value
    state.offset = 0
    state.key = ''
    toggle.setAttribute('aria-pressed', String(state.ready))
    timer = setTimeout(() => {
      if (root.isConnected) app.run(load)
    }, delay)
  }
  field.oninput = (ev) => {
    if (!ev.isComposing) search(110)
  }
  field.oncompositionend = () => search(110)
  root.onclick = (ev) => {
    const button = ev.target.closest('button')
    if (!button || button.disabled) return
    const d = button.dataset
    if (d.fabReady != null) {
      state.ready = !state.ready
      return search()
    }
    if (d.fabReset != null) {
      state.ready = false
      field.value = ''
      return search()
    }
    if (d.fabPart) return searchParts(d.fabPart)
    if (d.fabLink) return openDevicePair(app, machine, app.view.byId[d.fabLink], 'control')
    if (d.recipe || d.fabPage) {
      if (d.fabPage) state.offset += pageSize * Number(d.fabPage)
      state.key = d.recipe || ''
      clearTimeout(timer)
      app.run(load)
    }
  }
  return load()
}

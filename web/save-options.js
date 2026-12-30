import { Art } from './art.js'
import { classes, esc, icon, pickOptions } from './ui.js'
import { helpFor } from './property-hints.js'

const hint = (key) => helpFor(key, 'Submarine')
const options = (rows) => Object.fromEntries(rows.map(({ id, name }) => [id, name]))
const directions = { Left: '左', Right: '右', Top: '上', Bottom: '下' }

function field(key, label, control) {
  return `<label class="field" ${hint(key)}><span>${label}</span>${control}</label>`
}
function number(key, label, value, min = 0, max = 2147483647, placeholder = '') {
  return field(key, label, `<input type="number" id="save-${key}" min="${min}" max="${max}"
    step="1" value="${esc(value)}" placeholder="${placeholder}" ${placeholder ? '' : 'required'}>`)
}
function select(key, label, items, value) {
  if (!Object.hasOwn(items, value)) items[value] = value
  return field(key, label, `<select id="save-${key}">${pickOptions(items, value)}</select>`)
}
function tick(key, label, value) {
  return `<label class="row" ${hint(key)}><input type="checkbox" id="save-${key}" ${value ? 'checked' : ''}>${label}</label>`
}

function shipForm(s) {
  const price = Math.max(s.price, s.minPrice)
  return `<div class="save-grid">
    ${number('price', '售价 · 马克', price, s.minPrice, 999999)}
    ${select('class', '艇型', { ...classes, Shuttle: '穿梭艇' }, s.class)}
    ${select('tier', '级别', { 1: 'I', 2: 'II', 3: 'III' }, s.tier)}
  </div>
  <div class="save-checks">
    ${tick('ismanuallyoutfitted', '已手动配备物资', s.ismanuallyoutfitted)}
    ${tick('hideinmenus', '在菜单中隐藏', s.hideinmenus)}
  </div>
  <details class="save-more"><summary>船员与出售条件</summary>
    <div class="save-grid">
      ${number('recommendedcrewsizemin', '最少船员', s.recommendedcrewsizemin, 1, 128)}
      ${number('recommendedcrewsizemax', '最多船员', s.recommendedcrewsizemax, 1, 128)}
      ${select('recommendedcrewexperience', '船员经验', {
        CrewExperienceLow: '初级', CrewExperienceMid: '中级', CrewExperienceHigh: '高级',
      }, s.recommendedcrewexperience)}
    </div>
    <div class="save-sales">
      ${number('minreputationtobuy', '最低声望', s.minreputationtobuy, 0, 100)}
      <fieldset ${hint('SellingFactions')}><legend>出售阵营</legend>
        ${s.factions.map(({ id, name }) => `<label class="row"><input type="checkbox" name="seller" value="${esc(id)}"
          ${s.soldbyfaction.includes(id) ? 'checked' : ''}>${esc(name)}</label>`).join('')}
      </fieldset>
    </div>
  </details>`
}

function harborForm(info) {
  const h = info.harbor
  const sides = Object.keys(directions).filter((side) => info.directions.includes(side))
    .map((side) => directions[side]).join(' · ')
  return `<div class="save-harbor-head">
    ${tick('HarborSale', '加入港口建设菜单', h.enabled)}
    <span id="harbor-ports" ${hint('HarborPorts')}>${sides ? '接口　' + sides : '缺少外侧接口'}</span>
  </div>
  <div id="harbor-settings" ${h.enabled ? '' : 'hidden'}>
    ${info.dlcEnabled ? '' : '<p class="notice">在 Mod 加载器中启用 Home &amp; Harbor，载入港口科技和材料。</p>'}
    <div class="save-grid">
      ${select('HarborCategory', '模块分类', options(info.categories), h.category)}
      ${number('HarborPrice', '建造价格 · 马克', h.price)}
      ${number('BuildSteps', '工期 · 工作班次', h.timeStepsToBuild)}
      <div class="save-tech">${select('BuildResearch', '前置科技', { '': '无需研究', ...options(info.technologies) }, h.requiredResearch)}</div>
      ${number('BuildLimit', '同类上限', h.maxCountPerCategory, 1, 2147483647, '不限')}
    </div>
    <div class="cost-head">
      <strong ${hint('BuildMaterials')}>建造材料</strong>
      <button type="button" id="add-cost">${icon('plus', 16)}添加材料</button>
    </div>
    <div id="cost-picker" hidden>
      <input id="cost-search" type="search" autocomplete="off" placeholder="搜索物品名称或标识符" aria-label="搜索建造材料">
      <div id="cost-results" class="scroll"></div>
    </div>
    <div id="cost-items"></div>
  </div>`
}

export function saveFields(info) {
  if (!info) return ''
  return `${info.ship ? shipForm(info.ship) : harborForm(info)}
    <details class="save-more"><summary>描述</summary><textarea id="save-description" maxlength="500"
     aria-label="描述" rows="3">${esc(info.description)}</textarea></details>`
}

function materials(modal, catalog, initial) {
  const list = modal.querySelector('#cost-items')
  const picker = modal.querySelector('#cost-picker')
  const add = modal.querySelector('#add-cost')
  const input = picker.querySelector('input')
  const results = picker.querySelector('#cost-results')
  const prefabs = catalog.prefabs
  const items = Object.values(prefabs).filter((p) => p.kind === 'Item')
  const art = new Art(paint)
  function paint() {
    if (!modal.open || !list.isConnected) return
    for (const c of modal.querySelectorAll('[data-cost-icon]')) {
      const p = prefabs[c.dataset.costIcon]
      const ctx = c.getContext('2d')
      ctx.clearRect(0, 0, c.width, c.height)
      if (p) art.icon(ctx, p, 0, 0, c.width, c.height)
    }
  }
  function itemLabel(key) {
    const p = prefabs[key]
    return `${p ? `<canvas width="60" height="60" data-cost-icon="${esc(key)}"></canvas>` : icon('box')}
      <span class="truncate" title="${esc(key)}">${esc(p?.name || key)}</span>`
  }
  function append(item, amount) {
    const found = [...list.children].find((row) => row.dataset.cost === item)
    if (found) {
      const field = found.querySelector('input')
      field.valueAsNumber += amount
      return field
    }
    list.insertAdjacentHTML('beforeend', `<div class="cost-entry" data-cost="${esc(item)}">
      ${itemLabel(item)}
      <input type="number" value="${amount}" min="1" max="2147483647" required aria-label="${esc(prefabs[item]?.name || item)}数量">
      <button type="button" aria-label="移除${esc(prefabs[item]?.name || item)}">${icon('x', 16)}</button>
    </div>`)
    return list.lastElementChild.querySelector('input')
  }
  function search() {
    const q = input.value.trim().toLowerCase()
    const rank = (p) => {
      const name = p.name.toLowerCase()
      if (p.identifier === q || name === q) return 0
      return name.startsWith(q) || p.identifier.startsWith(q) ? 1 : 2
    }
    const found = q
      ? items.filter((p) => p.name.toLowerCase().includes(q) || p.identifier.includes(q))
        .sort((a, b) => rank(a) - rank(b) || a.name.length - b.name.length)
      : ['constructionmaterials', 'steel', 'computersystems', 'fpgacircuit', 'titaniumaluminiumalloy']
        .map((key) => prefabs[key]).filter(Boolean)
    results.innerHTML = found.slice(0, 40).map((p) =>
      `<button type="button" data-material="${esc(p.identifier)}">${itemLabel(p.identifier)}
      <code class="truncate">${esc(p.identifier)}</code></button>`
    ).join('') || '<div class="cost-empty">未找到物品</div>'
    results.scrollTop = 0
    paint()
  }
  for (const cost of initial) append(cost.item, cost.amount)
  paint()
  add.onclick = () => {
    picker.hidden = !picker.hidden
    if (!picker.hidden) {
      input.value = ''
      search()
      input.focus()
      picker.scrollIntoView({ block: 'nearest' })
    }
  }
  input.oninput = search
  input.onkeydown = (ev) => {
    if (ev.isComposing || !['Enter', 'Escape'].includes(ev.key)) return
    ev.preventDefault()
    ev.stopPropagation()
    if (ev.key === 'Enter') results.querySelector('button')?.click()
    else {
      picker.hidden = true
      add.focus()
    }
  }
  results.onclick = (ev) => {
    const key = ev.target.closest('[data-material]')?.dataset.material
    if (!key) return
    const field = append(key, 1)
    picker.hidden = true
    paint()
    field.focus()
    field.select()
  }
  list.onclick = (ev) => ev.target.closest('button')?.closest('[data-cost]').remove()
  return () => [...list.children].map((row) => ({
    item: row.dataset.cost, amount: row.querySelector('input').valueAsNumber,
  }))
}

export function initSaveFields(modal, info, catalog) {
  const find = (key) => modal.querySelector('#save-' + key)
  const enabled = find('HarborSale')
  let costs
  if (info.harbor) {
    costs = materials(modal, catalog, info.harbor.materials)
    enabled.onchange = () => {
      modal.querySelector('#harbor-settings').hidden = !enabled.checked
      modal.querySelector('#harbor-ports').hidden = !enabled.checked
      const publish = modal.querySelector('#save-publish')
      if (publish) publish.hidden = !enabled.checked
    }
    enabled.onchange()
  } else {
    const min = find('recommendedcrewsizemin')
    const max = find('recommendedcrewsizemax')
    function pair(input, other, limit) {
      let initial = other.valueAsNumber
      input.onfocus = () => { initial = other.valueAsNumber }
      input.oninput = () => {
        if (input.validity.valid) other.value = limit(initial, input.valueAsNumber)
      }
    }
    pair(min, max, Math.max)
    pair(max, min, Math.min)
  }
  return () => {
    for (const field of modal.querySelectorAll('input[type=number]')) {
      if (field.closest('[hidden]') || field.checkValidity()) continue
      const details = field.closest('details')
      if (details) details.open = true
      field.focus()
      if (field.id === 'save-price' && field.validity.rangeUnderflow)
        throw Error(`这艘艇的最低售价是 ${info.ship.minPrice} 马克。`)
      const label = field.getAttribute('aria-label') || field.closest('label')?.querySelector('span')?.textContent
      if (field.max === '2147483647') throw Error(`${label}须为${field.min === '0' ? '非负整数' : '正整数'}。`)
      throw Error(`${label}应为 ${field.min} 至 ${field.max} 之间的整数。`)
    }
    const settings = {}
    const description = find('description').value
    if (description !== info.description) settings.description = description
    if (info.ship) {
      const ship = {}
      for (const [key, original] of Object.entries(info.ship)) {
        const input = find(key)
        if (!input) continue
        const value = input.type === 'checkbox' ? input.checked : typeof original === 'number' ? +input.value : input.value
        if (value !== original) ship[key] = value
      }
      const sellers = [...modal.querySelectorAll('[name=seller]:checked')].map((el) => el.value)
      if (sellers.length !== info.ship.soldbyfaction.length || sellers.some((id) => !info.ship.soldbyfaction.includes(id)))
        ship.soldbyfaction = sellers
      if (Object.keys(ship).length) settings.ship = ship
    } else if (enabled.checked) {
      settings.harbor = {
        enabled: true,
        category: find('HarborCategory').value,
        price: find('HarborPrice').valueAsNumber,
        timeStepsToBuild: find('BuildSteps').valueAsNumber,
        maxCountPerCategory: find('BuildLimit').value ? find('BuildLimit').valueAsNumber : null,
        requiredResearch: find('BuildResearch').value,
        materials: costs(),
      }
    } else if (info.harbor.enabled) {
      settings.harbor = { enabled: false }
    }
    return settings
  }
}

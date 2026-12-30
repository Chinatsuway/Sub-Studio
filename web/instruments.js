import { esc } from './ui.js'
import { componentAttrs } from './game-ui.js'
import { inventorySlots } from './inventory.js'
import { machineryPanel, updateMachinery } from './machinery-hud.js'
import { updateBattery, updateReactor } from './reactor-hud.js'
import { clamp } from './math.js'
import { helmScreen, hullDisplay, mountNavigation } from './navigation-hud.js'

const types = [
  'reactor',
  'reactorbase',
  'steering',
  'minimap',
  'sonar',
  'pump',
  'engine',
  'powercontainer',
  'powerdistributor',
  'relaycomponent',
  'fabricator',
  'deconstructor',
  'powertransfer',
  'custominterface',
]

export function instrumentKind(e) {
  if (e?.kind !== 'Item' || e.wire) return ''
  return (
    types.find(
      (name) =>
        e.components.some((c) => c.hasPanel && c.name.toLowerCase() === name) &&
        (name !== 'custominterface' || e.pins.some((p) => /^signal_out\d+$/i.test(p.name)))
    ) || ''
  )
}

const numeric = (v) => (v == null || v === '' ? undefined : Number(v))
const toBool = (v) =>
  v == null ? undefined : v === true || v === 1 || String(v).toLowerCase() === 'true' || v === '1'
const finite = Number.isFinite
const roundEven = (n) => (Math.abs(n % 1) === 0.5 ? 2 * Math.round(n / 2) : Math.round(n))
const maxRecharge = (a) => Math.max(1, numeric(a.maxrechargespeed) ?? 10)
function rechargeSpeed(max, speed) {
  const step = Math.max(max / 10, 1)
  return roundEven(clamp(speed, 0, max) / step) * step
}

const read = (field) => `<output data-read="${field}">—</output>`
function slider(label, key, pin, min, max, step) {
  return `<label class="inst-slide">
    <input type="range" aria-label="${esc(label)}" min="${min}" max="${max}" step="${step}" data-adjust="${key}" data-control="${esc(pin)}">
  </label>`
}
function reactor(e, app) {
  const fuel = e.containers.find((c) => c.drawInventory && c.allowDragAndDrop && c.capacity > 0)
  const icons = app.view.prefabs[e.key]?.hud?.['itemcontainer.sloticon']?.[fuel?.index]
  const slots = fuel?.slots
    .map((stack, i) => {
      const item = app.view.byId[stack.at(-1)]
      const guide = icons?.[i] ?? icons?.[-1]
      const label = `燃料槽 ${i + 1} · ${item ? item.name : '空'}`
      return `<button class="slot fuel-cell" data-stow="${e.id}" data-index="${fuel.index}" data-slot="${i}" title="${esc(label)}" aria-label="${esc(label)}" ${item ? `draggable="true" data-item="${item.id}"` : ''}>
      ${item ? `<canvas data-pic="${esc(item.key)}"></canvas><i data-rod="${item.id}" hidden></i>` : guide ? `<img alt="" class="slot-guide" src="${esc(guide)}">` : ''}
    </button>`
    })
    .join('')
  const channel = (label, key, pin) => `<div class="reactor-channel">
    <div class="reactor-meter">
      <span>${esc(label)}</span>
      <canvas width="882" height="480" data-dial="${key}" role="img" aria-label="${esc(label)}"></canvas>
    </div>
    ${slider(label, key, pin, 0, 100, 100 / 255)}
  </div>`
  const warning = (key, name, tip) => `<div data-alarm="${key}" title="${tip}"><i></i>${name}</div>`
  const alarm = (key, name) => `<div data-alarm="${key}">${name}</div>`
  return `<div class="reactor-ui">
    ${slots ? `<aside class="reactor-fuel"><div>${slots}</div></aside>` : ''}
    <div class="reactor-console">
      <div class="reactor-alarms">
        ${warning('hot', '临界<br>热量', '降低裂变速率或提高涡轮输出。')}
        ${warning('excess', '临界<br>输出', '过载会损坏电网设备。')}
        ${warning('cold', '临界<br>低温', '堆温不足，涡轮输出受限。')}
      </div>
      <div class="reactor-controls">
        <button data-control="auto" data-switch="auto" aria-label="自动控制" title="自动调节裂变速率和涡轮输出">
          <i></i><b></b><span>自动<br>控制</span>
        </button>
        <button data-control="power_on" data-switch="active" aria-label="反应堆电源" title="反应堆电源">
          <span><i></i>电力</span><b></b>
        </button>
      </div>
      <div class="reactor-instruments">
        <div class="reactor-meters">
          ${channel('裂变速率', 'fission', 'set_fissionrate')}
          ${channel('涡轮输出', 'turbine', 'set_turbineoutput')}
        </div>
        <div class="reactor-indicators">
          ${alarm('lowTemp', '温度过低')}
          ${alarm('lowOutput', '输出低')}
          ${alarm('lowFuel', '燃料不足')}
          ${alarm('meltdown', '熔毁')}
          ${alarm('overheat', '过热')}
          ${alarm('overproduce', '输出过高')}
          ${alarm('empty', '燃料耗尽')}
          ${alarm('scram', '紧急停堆')}
        </div>
      </div>
      <div class="reactor-monitor">
        <div class="reactor-temperature">
          <button type="button" disabled data-control="temperature_boost" data-value="1" aria-label="升高堆温" title="提高压力，暂时升高堆温"></button>
          <canvas width="90" height="630" data-reactor-temp role="img" aria-label="堆芯温度"></canvas>
          <button type="button" disabled data-control="temperature_boost" data-value="-1" aria-label="降低堆温" title="降低压力，暂时降低堆温"></button>
        </div>
        <div class="reactor-readings">
          <div>负载：${read('load')} 千瓦</div>
          <div class="reactor-screen"><canvas width="680" height="428" data-reactor-graph aria-label="输出与负载曲线" role="img"></canvas></div>
          <div>输出：${read('power')} 千瓦</div>
        </div>
      </div>
    </div>
  </div>`
}

function battery(a) {
  const warnings = [
    ['low', numeric(a.rechargewarningindicatorlow)],
    ['high', numeric(a.rechargewarningindicatorhigh)],
  ]
    .map(([level, n]) => (n > 0 && n < 1 ? `<i class="${level}" style="left:${n * 100}%"></i>` : ''))
    .join('')
  return `<div class="battery-ui">
    <div class="battery-caption"><span>充电速率</span><span>${read('load')} 千瓦 (${read('rate')} %)</span></div>
    <div class="battery-input">
      <div class="battery-bands">${warnings}</div>
      ${slider('充电速率', 'rate', 'set_rate', 0, 100, 10)}
    </div>
    <div class="battery-caption"><span>电量</span><span>${read('charge')}/${read('capacity')} 千瓦·分 (${read('chargePercent')} %)</span></div>
    <div class="battery-gauge" data-battery-gauge role="meter" aria-label="电量" aria-valuemin="0" aria-valuemax="100"><i></i></div>
  </div>`
}

function customControls(e) {
  const custom = e.components.find((c) => c.name.toLowerCase() === 'custominterface')
  if (!custom) return ''
  const settings = componentAttrs(e, 'custominterface')
  const signals = settings.signals?.split(';')
  const disabled = toBool(settings.isenabled) === false
  const ports = e.pins.filter((p) => /^signal_out\d+$/i.test(p.name))
  if (!ports.length) return ''
  return `<div class="interface-keys">${ports
    .map((p) => {
      const i = Number(p.name.match(/\d+$/)[0]) - 1
      const label = custom.labels[i]
      const text = label && !/^(label\.|signal out #)/i.test(label) ? label : p.label || p.name
      const title = [disabled ? '已禁用' : '查看接线', p.name, signals?.[i]].filter(Boolean).join(' · ')
      return `<button class="game-key" data-signal-port="${p.name}" title="${esc(title)}" ${disabled ? 'disabled' : ''}>${esc(text)}</button>`
    })
    .join('')}</div>`
}

function markup(kind, app, e, a) {
  switch (kind) {
    case 'reactor':
    case 'reactorbase':
      return reactor(e, app)
    case 'powercontainer':
      return battery(a)
    case 'powertransfer':
    case 'relaycomponent':
    case 'powerdistributor':
    case 'pump':
    case 'engine':
      return machineryPanel(kind, e, a, { read, slider })
    case 'steering':
    case 'sonar':
      return helmScreen(e, kind === 'steering') + customControls(e)
    case 'minimap':
      return hullDisplay(app, e)
    case 'fabricator':
    case 'deconstructor':
      return `<div class="fabrication"></div>
        <div class="machine-store production-slots">${inventorySlots(e, app.view, true, true)}</div>`
    case 'custominterface':
      return customControls(e)
    default:
      return ''
  }
}

function values(app, e, body) {
  const a = body.settings
  const kind = body.dataset.instrument
  const component = e.components.find((c) => c.name.toLowerCase() === kind)
  const state = {
    active: toBool(a.ison ?? a.poweron ?? a.isactive),
    voltage: numeric(a.voltage) ?? 0,
    forceSet: body.local.force ?? numeric(a.force) ?? 0,
    ratios: component.ratios,
    power: numeric(a.currpowerconsumption) ?? 0,
    load: numeric(a.load) ?? 0,
  }
  if (kind === 'reactor' || kind === 'reactorbase') {
    const rods = e.containers
      .flatMap((c) => c.slots.flat())
      .map((id) => app.view.byId[id])
      .filter(Boolean)
    const fuelRods = Object.fromEntries(
      rods.map((r) => [r.id, Number(r.attrs.conditionpercentage ?? r.attrs.ConditionPercentage ?? 100)])
    )
    Object.assign(state, {
      active: toBool(a.poweron) ?? false,
      auto: toBool(a.autotemp) ?? false,
      power: -state.power,
      temperature: numeric(a.temperature) ?? 0,
      fission: numeric(a.fissionrate) ?? 0,
      turbine: numeric(a.turbineoutput) ?? 0,
      targetFission: numeric(a.targetfissionrate) ?? 0,
      targetTurbine: numeric(a.targetturbineoutput) ?? 0,
      correctTurbine: numeric(a.correctturbineoutput) ?? 0,
      fuelPower: numeric(a.availablefuel) ?? 0,
      fuelRods,
    })
  } else if (kind === 'powercontainer') {
    const max = maxRecharge(a)
    state.capacity = Math.max(1, numeric(a.capacity) ?? 10)
    state.charge = clamp(numeric(a.charge) ?? 0, 0, state.capacity)
    state.chargePercent = (state.charge * 100) / state.capacity
    state.load = state.power
    state.rate = (rechargeSpeed(max, numeric(a.rechargespeed) ?? 0) * 100) / max
  } else if (kind === 'pump') {
    state.active ??= true
    state.flow = roundEven(clamp(numeric(a.flowpercentage) ?? 0, -100, 100))
    const minVoltage = numeric(a.powerconsumption) > 0 ? (numeric(a.minvoltage) ?? 0.5) : 0
    state.powered = state.voltage >= minVoltage && !toBool(a.disabled)
  }
  return state
}

function changeSetting(body, app, e, pin, value) {
  const kind = body.dataset.instrument
  const component = e.components.find((c) => c.name.toLowerCase() === kind)
  const op = { op: 'set', id: e.id, component: component.name, index: component.index }
  if (pin === 'set_force') {
    body.local.force = value
    return
  }
  if (pin === 'set_speed') op.attrs = { FlowPercentage: value }
  else if (pin === 'set_active') op.attrs = { IsOn: !!value }
  else if (pin === 'power_on') op.attrs = { PowerOn: !!value }
  else if (pin === 'auto') op.attrs = { AutoTemp: !!value }
  else if (pin === 'set_fissionrate') op.attrs = { TargetFissionRate: value }
  else if (pin === 'set_turbineoutput') op.attrs = { TargetTurbineOutput: value }
  else if (pin === 'set_rate') {
    const max = maxRecharge(body.settings)
    op.attrs = { RechargeSpeed: rechargeSpeed(max, (value * max) / 100) }
  } else if (pin.startsWith('group_name_') || pin.startsWith('set_supply_ratio')) {
    const name = pin.startsWith('group_name_')
    op.group = name
      ? Number(pin.slice(11))
      : e.pins.filter((p) => p.name.startsWith('set_supply_ratio')).findIndex((p) => p.name === pin)
    op.attrs = name ? { name: value } : { ratio: value / 100 }
  }
  if (op.attrs) return app.edit([op], e.name + ' · 设备设置')
}

export function mountInstrument(unit, app, e, previous) {
  const body = document.createElement('section')
  body.className = 'instrument scroll'
  const kind = (body.dataset.instrument = instrumentKind(e))
  body.settings = componentAttrs(e, kind)
  body.innerHTML = markup(kind, app, e, body.settings)
  body.local = unit.local
  unit.append(body)
  const station = body.querySelector('.fabrication')
  if (station) {
    const heads = body.querySelectorAll('.production-slots .inventory-head strong')
    if (heads[0]) heads[0].textContent = '投入'
    if (heads[1]) heads[1].textContent = '产出'
    app.run(async () => {
      const { mountFabrication } = await import('./fabrication.js')
      if (station.isConnected) return mountFabrication(station, app, e, previous?.querySelector('.fabrication'))
    })
  }
  const send = (pin, value) =>
    app.run(async () => {
      await changeSetting(body, app, e, pin, value)
      updateInstruments(app)
    })
  body.send = send
  mountNavigation(body, app, e)
  body.oninput = (ev) => {
    const slider = ev.target.closest('[data-adjust]')
    if (!slider) return
    slider.classList.add('adjusting')
    const key = slider.dataset.adjust
    const value = slider.valueAsNumber
    const display = body.querySelector(`[data-read="${key}"]`)
    if (display) display.textContent = value
  }
  body.onchange = async (ev) => {
    const slider = ev.target.closest('[data-adjust]')
    if (!slider) return
    const value = slider.valueAsNumber
    try {
      await send(slider.dataset.control, value)
    } finally {
      slider.classList.remove('adjusting')
      updateInstruments(app)
    }
  }
  body.onclick = (ev) => {
    const button = ev.target.closest('button[data-switch]:enabled')
    if (button) return send(button.dataset.control, Number(!values(app, e, body)[button.dataset.switch]))
  }
}

function setText(el, value) {
  if (el && el.textContent !== value) el.textContent = value
}
function updateDisplay(body, v, e) {
  updateMachinery(body, v)
  const reactor = body.querySelector('.reactor-ui')
  const moving = body.querySelector('[data-adjust].adjusting')?.dataset.adjust
  for (const out of body.querySelectorAll('[data-read]')) {
    const key = out.dataset.read
    if (key === moving) continue
    let value = v[key]
    if (body.dataset.instrument === 'powercontainer') {
      value = key === 'capacity' ? Math.trunc(value) : roundEven(value)
    } else if (reactor) {
      value = Math.trunc(value)
    }
    const formatted = finite(value) ? value.toFixed(0).replace(/^-0$/, '0') : '—'
    setText(out, formatted)
  }
  for (const slider of body.querySelectorAll('[data-adjust]')) {
    if (slider.classList.contains('adjusting')) continue
    const key = slider.dataset.adjust
    let value = v[key]
    if (reactor) {
      slider.disabled = !v.active || v.auto
      if (!slider.disabled) value = key === 'fission' ? v.targetFission : v.targetTurbine
    }
    if (finite(value)) slider.value = value
  }
  for (const el of body.querySelectorAll('[data-switch]')) {
    el.setAttribute('aria-pressed', String(!!v[el.dataset.switch]))
  }
  if (reactor) updateReactor(body, e, v)
  if (body.dataset.instrument === 'powercontainer') updateBattery(body, v)
}

export function updateInstruments(app) {
  const root = document.getElementById('device')
  if (root.hidden) return
  for (const body of root.querySelectorAll('.instrument')) {
    const e = app.view.byId[+body.parentElement.dataset.deviceId]
    if (e) updateDisplay(body, values(app, e, body), e)
  }
}

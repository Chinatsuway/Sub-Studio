import { flag } from './art.js'
import { esc } from './ui.js'

function indicator(role, label, color = 'green') {
  return `<span class="machine-lamp lamp-${color}" data-lamp="${role}"><i aria-hidden="true"></i>${label}</span>`
}
function lcd(label, field, unit = 'kW') {
  return `<span class="machine-lcd"><span>${label}</span><output data-read="${field}">—</output><small>${unit}</small></span>`
}

function distribution(e, kind, { slider }) {
  const meters = `<div class="machine-bus">
      <div>${indicator('live', '已通电')}${indicator('high', '电压过载', 'red')}${indicator('low', '电压过低', 'red')}</div>
      <div>${lcd('功率', 'power')}${lcd('负载', 'load')}</div>
    </div>`
  if (kind !== 'powerdistributor') return meters
  const part = e.components.find((c) => c.name.toLowerCase() === 'powerdistributor')
  const outputs = e.pins.filter((p) => p.power && p.direction === 'output')
  const channels = e.pins.filter((p) => /^set_supply_ratio/i.test(p.name))
  const rows = []
  for (const [i, pin] of channels.entries()) {
    const out = outputs[i]
    if (!out?.wires.length) continue
    const raw = part?.groups?.[i] || out.customLabel || pin.customLabel || `分组 ${i + 1}`
    const name = raw.replace(/^Group (\d+)$/i, '分组 $1')
    rows.push(`<div class="machine-channel">
      <div>
        <label class="machine-name"><input type="text" value="${esc(name)}" maxlength="32" data-group-name="${i}" aria-label="分组 ${i + 1} 名称"></label>
        ${lcd('负载', `load${i}`)}
      </div>
      ${slider(name, `ratio${i}`, pin.name, 0, 100, 5)}
      <div>${lcd('', `ratio${i}`, '%')}${lcd('供电', `power${i}`)}</div>
    </div>`)
  }
  return meters + (rows.join('') || '<div class="machine-no-output">输出端未接线</div>')
}

function throttle(title, field, pin, low, high, { slider, read }) {
  return `<div class="machine-throttle">
    <strong>${title}　${read(field)} %</strong>
    ${slider(title, field, pin, low ? -100 : 0, 100, low ? 10 : 5)}
    <div><span>${low || '停止'}</span><span>${high}</span></div>
  </div>`
}

export function machineryPanel(kind, e, settings, controls) {
  let content
  if (kind === 'pump') {
    content = `<div class="machine-pump">
      <div class="machine-supply">${indicator('supply', '电力', 'power')}
        <div><button type="button" class="machine-power" data-control="set_active" data-switch="active" aria-label="水泵电源" aria-pressed="false"></button></div>
      </div>
      <div>${indicator('auto', '自动控制', 'yellow')}
        ${throttle('泵送速度', 'flow', 'set_speed', '泵出', '泵入', controls)}
      </div>
    </div>`
  } else if (kind === 'engine') {
    const reverse = settings.allowbackwardsthrust == null || flag(settings.allowbackwardsthrust)
    content = `<div class="machine-engine">
      <div>${indicator('live', '已通电')}${indicator('auto', '自动控制', 'yellow')}</div>
      ${throttle('推力', 'forceSet', 'set_force', reverse ? '后退' : '', '前进', controls)}
    </div>`
  } else if (['powertransfer', 'relaycomponent', 'powerdistributor'].includes(kind)) {
    content = distribution(e, kind, controls)
  } else return ''
  return `<div class="machinery" data-machine="${kind}">${content}</div>`
}

export function updateMachinery(body, v) {
  const root = body.querySelector('.machinery')
  if (!root) return
  const kind = root.dataset.machine
  const powered = v.active !== false && (v.powered ?? v.voltage > 0)
  const lit = {
    supply: v.active === true,
    live: powered,
    high: powered && v.voltage > 1.2,
    low: powered && v.voltage < 0.8,
    auto: !!v.auto,
  }
  for (const node of root.querySelectorAll('[data-lamp]'))
    node.classList.toggle('lit', !!lit[node.dataset.lamp])
  if (kind === 'pump') {
    root.querySelector('[data-lamp=supply]').classList.toggle('flicker', v.active && !v.powered)
    root.querySelector('[data-control=set_speed]').disabled = v.active === false
  } else if (kind === 'powerdistributor') {
    for (const input of root.querySelectorAll('[data-group-name]')) {
      const i = Number(input.dataset.groupName)
      v['ratio' + i] ??= v.ratios?.[i] ?? 100
      v['load' + i] = v['power' + i] = 0
      input.onchange = () => {
        if (input.value === input.defaultValue) return
        body.send('group_name_' + i, input.value)
      }
      input.onkeydown = (ev) => {
        if (ev.isComposing) return
        if (ev.key === 'Escape') input.value = input.defaultValue
        if (ev.key === 'Enter' || ev.key === 'Escape') input.blur()
      }
    }
  }
}

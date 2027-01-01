import { esc, icon } from './ui.js'
import { propertyName } from './zh.js'
import { helpFor } from './property-hints.js'
import { clamp } from './math.js'

const bounds = {
  rotation: [0.1],
  scale: [0.1, 0.01, 10],
  spritedepth: [0.1, 0.001, 0.999],
  texturescale: [0.1, 0.01, 10],
  textureoffset: [1],
  dropshadowoffset: [1],
  maxhealth: [1, 0],
  conditionpercentage: [1, 0, 100],
  water: [1, 0],
  oxygen: [1, 0],
  extrastacksize: [1, 0],
  capacity: [1, 0],
  range: [1, 0],
  rangex: [1, 0, 1000],
  rangey: [1, 0, 1000],
  raycastrange: [1, 0, 5000],
  flicker: [0.1, 0, 1],
  flickerspeed: [0.1, 0],
  pulseamount: [0.1, 0, 1],
  pulsefrequency: [0.1, 0, 60],
  blinkfrequency: [0.1, 0, 60],
  lightspritescale: [0.1, 0],
  qualitylevel: [1, 0, 3],
  powerconsumption: [1],
  maxpoweroutput: [1],
  voltage: [0.1, 0],
  minvoltage: [0.1, 0],
  maxvoltage: [0.1, 0],
  overloadvoltage: [0.1, 0],
  impacttolerance: [0.1],
  impactdamage: [0.1],
  impactdamageprobability: [0.1, 0, 1],
  pickingtime: [0.1],
  maxflow: [1],
  maxforce: [1],
  openingspeed: [0.1],
  closingspeed: [0.1],
  maxchargetime: [0.1, 0],
  delay: [0.1, 0, 60],
  timeframe: [0.1, 0],
  shotsperburst: [1, 1, 100],
  delaybetweenbursts: [0.1, 0, 1000],
}
const textFields = new Set(
  `name tags layer linked identifier specialtag text output falseoutput value outputvalue falseoutputvalue
   targetsignal job password combination label labels signals channelname roomname colorname separator
   expression welcomemessage linestartsymbol`.split(/\s+/)
)
const decimal = /^(?:[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?)$/
const rgb = /^(?:\d{1,3},\s*){2,3}\d{1,3}$/
const pairNames =
  /^(?:textureoffset|texturescale|dropshadowoffset|offset|holdpos|aimpos|guiframeoffset|propellerpos|barrelpos|rotationlimits|size|swingamount|swingspeed|offsetonselectedmultiplier|disallowattachingoversize|offsetonselected|lightoffset|triggerdistance|detectoffset|bodyoffset|exitpointsize|(?:spawn|crew)area(?:bounds|offset))$/i
function limits(key, e, p, component) {
  const l = key.toLowerCase()
  if (l === 'reload') return [0.1, 0, component?.toLowerCase() === 'electricaldischarger' ? 60 : 1000]
  if (l === 'range' && component?.toLowerCase() === 'lightcomponent') return [10, 0, 4096]
  if (l === 'scale') return [0.1, e?.kind === 'Structure' ? 0.1 : (p?.minScale ?? 0.01), p?.maxScale ?? 10]
  if (l === 'spritedepth' && e?.kind === 'Item') return [0.1, 0.001, 0.9]
  return bounds[l]
}
function stepper(label, [step, minimum, maximum]) {
  const buttons = [1, -1]
    .map((sign) => {
      const title = (sign > 0 ? '增加' : '减少') + label + ' ' + step
      return `<button type="button" data-step="${sign}" aria-label="${esc(title)}">${icon(sign > 0 ? 'chevron-up' : 'chevron-down', 14)}</button>`
    })
    .join('')
  return `<span class="stepper" data-amount="${step}" data-min="${minimum ?? ''}" data-max="${maximum ?? ''}">${buttons}</span>`
}
export function coordinate(value, i, owner) {
  const label = ['横坐标', '纵坐标', '宽度', '高度'][i]
  return `<div class="coordinate" ${helpFor(['X', 'Y', 'Width', 'Height'][i], owner)}><b>${['X', 'Y', '宽', '高'][i]}</b>${stepper(label, [1, i >= 2 ? 1 : undefined])}<input type="number" step="1" value="${esc(value)}" data-dim="${i}" aria-label="${label}"></div>`
}
export function rotationFields(angle, transform) {
  return ['absolute', 'relative']
    .map((mode) => {
      const relative = mode === 'relative'
      const label = relative ? '相对旋转' : '绝对旋转'
      const active = !!transform?.rotation && !!transform.relative === relative
      return `<div class="property rotation-field" ${helpFor('Rotation', mode)}>
        <button type="button" data-action="rotation-${mode}" aria-pressed="${active}">${label}</button>
        <div class="editor">${stepper(label, bounds.rotation)}<input type="number" step="any"
          ${relative ? '' : 'data-field="Rotation"'} data-rotation="${mode}" aria-label="${label}角度"
          value="${relative ? 0 : angle}"><span class="suffix">°</span></div></div>`
    })
    .join('')
}
export function field(key, value, e, component, index, prefab) {
  const lower = key.toLowerCase(),
    label = propertyName(key, component || e?.kind || '')
  const help = helpFor(key, component || e?.kind || '')
  const part = component ? `data-component="${esc(component)}" data-index="${index}"` : ''
  const data = `data-field="${esc(key)}" ${part}`
  const raw = String(value),
    safe = esc(raw)
  const isText = textFields.has(lower) || /^(msg\d*|color\d+)$/.test(lower)
  const isColor = /color\d*$|^ambientlight$|tint$/i.test(key) && !isText
  const attr = `${data} aria-label="${esc(label)}"`
  const config = limits(key, e, prefab, component)
  let input,
    vector = false
  if (isColor) {
    const picker = rgb.test(raw)
      ? `<input type="color" value="#${raw
          .split(',')
          .slice(0, 3)
          .map((c) => clamp(+c, 0, 255).toString(16).padStart(2, '0'))
          .join('')}" data-tint aria-label="选择${esc(label)}">`
      : ''
    input = `${picker}<input type="text" ${attr} value="${safe}" placeholder="R,G,B 或 R,G,B,A">`
  } else if (!isText && /^(true|false)$/i.test(raw)) {
    input = `<input type="checkbox" ${attr} ${raw.toLowerCase() === 'true' ? 'checked' : ''}>`
  } else if (
    pairNames.test(key) &&
    raw.split(',').length === 2 &&
    raw.split(',').every((n) => decimal.test(n.trim()))
  ) {
    vector = true
    input = raw
      .split(',')
      .map((n, i) => {
        const axis = lower === 'rotationlimits' ? (i ? '止' : '起') : i ? 'Y' : 'X'
        return `<div class="coordinate"><b>${axis}</b>${stepper(label + ' ' + axis, config || [1])}<input type="number" step="any" ${data} data-axis="${i}" aria-label="${esc(label + ' ' + axis)}" value="${esc(n.trim())}"></div>`
      })
      .join('')
  } else if (!isText && decimal.test(raw)) {
    const spec = config || [Number.isInteger(+raw) ? 1 : 0.1]
    input = stepper(label, spec) + `<input type="number" step="any" ${attr} value="${safe}">`
    if (lower === 'rotation') input += '<span class="suffix">°</span>'
    if (['reload', 'maxchargetime', 'delaybetweenbursts'].includes(lower))
      input += '<span class="suffix">秒</span>'
  } else if (lower === 'name' && raw && e?.name && e.name !== raw && /[\u3400-\u9fff]/.test(e.name)) {
    input = `<input type="text" ${attr} data-raw-name="${safe}" value="${esc(e.name)}">`
  } else input = `<input type="text" ${attr} value="${safe}">`
  return `<div class="property${vector ? ' vector' : ''}" ${help}><span class="key">${esc(label)}</span><div class="${vector ? 'numeric-vector' : 'editor'}">${input}</div></div>`
}
function adjust(input, sign, modifiers) {
  const spec = input.previousElementSibling?.dataset
  if (!spec?.amount) return
  const base = +spec.amount
  const unit = base * (modifiers.shiftKey ? 10 : modifiers.altKey && base < 1 ? 0.1 : 1)
  const n = Number(input.value) + sign * unit
  const value = clamp(
    +n.toFixed(6),
    spec.min === '' ? -Infinity : +spec.min,
    spec.max === '' ? Infinity : +spec.max
  )
  input.value = String(value)
  if (input.dataset.rotation) input.dispatchEvent(new Event('input', { bubbles: true }))
}
export function controlEvents(root) {
  let hold = null
  let keyboard = null
  function commit({ input, initial }) {
    if (input.isConnected && initial !== input.value)
      input.dispatchEvent(new Event('change', { bubbles: true }))
  }
  function stop() {
    if (!hold) return
    const pending = hold
    hold = null
    clearTimeout(pending.timer)
    commit(pending)
  }
  function finishKeys() {
    if (!keyboard) return
    const pending = keyboard
    keyboard = null
    commit(pending)
  }
  root.addEventListener('pointerdown', (ev) => {
    const b = ev.target.closest('[data-step]')
    if (!b || ev.button !== 0) return
    ev.preventDefault()
    const input = b.parentElement.nextElementSibling
    b.setPointerCapture(ev.pointerId)
    hold = { input, initial: input.value }
    const tick = (delay = 75) => {
      if (!hold || hold.input !== input || !input.isConnected) return
      adjust(input, +b.dataset.step, ev)
      hold.timer = setTimeout(() => tick(), delay)
    }
    tick(380)
  })
  root.addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-step]')
    if (!b || ev.detail !== 0) return
    const input = b.parentElement.nextElementSibling
    adjust(input, +b.dataset.step, ev)
    input.dispatchEvent(new Event('change', { bubbles: true }))
  })
  root.addEventListener('pointerup', stop)
  root.addEventListener('pointercancel', stop)
  root.addEventListener('lostpointercapture', stop)
  window.addEventListener('blur', () => {
    stop()
    finishKeys()
  })
  root.addEventListener('keydown', (ev) => {
    const input = ev.target
    if (
      input.type !== 'number' ||
      !['ArrowUp', 'ArrowDown'].includes(ev.key) ||
      !input.previousElementSibling?.dataset.amount
    )
      return
    ev.preventDefault()
    if (keyboard?.input !== input) keyboard = { input, initial: input.value }
    adjust(input, ev.key === 'ArrowUp' ? 1 : -1, ev)
  })
  root.addEventListener('keyup', (ev) => {
    if (keyboard?.input === ev.target && ['ArrowUp', 'ArrowDown'].includes(ev.key)) finishKeys()
  })
  root.addEventListener('focusin', (ev) => {
    const el = ev.target
    if (el.hasAttribute('data-raw-name')) {
      el.value = el.dataset.rawName
      el.select()
    }
  })
  root.addEventListener('focusout', (ev) => {
    const el = ev.target
    if (keyboard?.input === el) finishKeys()
    if (el.hasAttribute('data-raw-name') && el.value === el.dataset.rawName) el.value = el.defaultValue
  })
  root.addEventListener('change', (ev) => {
    if (keyboard?.input === ev.target) keyboard = null
    if (!ev.target.hasAttribute('data-tint')) return
    const field = ev.target.nextElementSibling
    const alpha = field.value.split(',').slice(3)
    field.value = ev.target.value
      .slice(1)
      .match(/../g)
      .map((v) => parseInt(v, 16))
      .concat(alpha)
      .join(',')
    field.dispatchEvent(new Event('change', { bubbles: true }))
  })
}

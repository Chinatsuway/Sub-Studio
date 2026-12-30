import { gameSprite, itemSprite, spriteImage } from './game-ui.js'
import { clamp } from './math.js'

const layers = [
  'FissionRateMeter',
  'TurbineOutputMeter',
  'MeterPointer',
  'SectorSprite',
  'TempMeterFrame',
  'TempMeterBar',
  'TempRangeIndicator',
  'GraphLine',
]
const tinted = new WeakMap()

function tint(img, color) {
  if (!color) return img
  if (!tinted.has(img)) tinted.set(img, new Map())
  const variants = tinted.get(img)
  if (variants.has(color)) return variants.get(color)
  const layer = document.createElement('canvas')
  layer.width = img.naturalWidth
  layer.height = img.naturalHeight
  const g = layer.getContext('2d')
  g.drawImage(img, 0, 0)
  g.globalCompositeOperation = 'multiply'
  g.fillStyle = color
  g.fillRect(0, 0, layer.width, layer.height)
  g.globalCompositeOperation = 'destination-in'
  g.drawImage(img, 0, 0)
  variants.set(color, layer)
  return layer
}

function loadLayers(body, item) {
  const atlas = {}
  const ready = () => {
    if (body.isConnected && body.reactorHud) render(body.reactorHud)
  }
  for (const name of layers) {
    const source = itemSprite(item, body.dataset.instrument + '.' + name)
    if (!source) continue
    const image = spriteImage(source)
    if (!image.complete) image.addEventListener('load', ready, { once: true })
    atlas[name] = { image, ...source }
  }
  return atlas
}

function paint(g, sprite, x, y, angle = 0, scale = 1, color) {
  if (!sprite?.image.naturalWidth) return
  const { width, height, origin, image } = sprite
  g.save()
  g.translate(x, y)
  g.rotate(angle)
  g.scale(scale, scale)
  g.drawImage(tint(image, color), -width * origin[0], -height * origin[1], width, height)
  g.restore()
}

function limits(v, fission) {
  if (fission) {
    const fuel = v.fuelPower
    return [Math.min(20, fuel - 10), Math.min(30, fuel - 30), fuel - 20, fuel]
  }
  const mid = v.correctTurbine
  return mid > 102.5 ? [85, 92, 110, 110] : [mid - 5, mid - 2.5, mid + 2.5, mid + 5]
}

const angleOf = (value) => (value * 0.01 - 0.5) * 2.7

function drawDial(canvas, { atlas, values }) {
  const value = values[canvas.dataset.dial]
  const fission = canvas.dataset.dial === 'fission'
  const meter = atlas[fission ? 'FissionRateMeter' : 'TurbineOutputMeter']
  if (!meter?.image.naturalWidth) return
  const g = canvas.getContext('2d')
  g.resetTransform()
  g.clearRect(0, 0, canvas.width, canvas.height)
  const scale = Math.min(canvas.width / meter.width, canvas.height / meter.height)
  g.scale(scale, scale)
  const x = canvas.width / scale / 2
  const y = meter.origin[1] * meter.height
  const base = y - 30
  const range = limits(values, fission).map((v, i) => clamp(v, 0, i < 2 ? 95 : 100))
  const [left, green, amber, right] = range.map(angleOf)
  canvas.title = fission ? '提高裂变速率会增加产热和燃料消耗。' : '提高涡轮输出会增加发电量，并降低堆温。'
  const sector = (angle, color) => paint(g, atlas.SectorSprite, x, base, angle, 0.95, color)
  g.save()
  g.beginPath()
  g.rect(0, 0, meter.width, base - 3)
  g.clip()
  if (green === amber) sector(Math.PI / 2, '#ff0000')
  else {
    sector(Math.PI / 2 + (left + right) / 2, '#4aee68')
    sector(green, '#ffa500')
    sector(left, '#ff0000')
    sector(Math.PI + amber, '#ffa500')
    sector(Math.PI + right, '#ff0000')
  }
  g.restore()
  paint(g, meter, x, y)
  paint(g, atlas.MeterPointer, x, base, angleOf(clamp(value ?? 0, 0, 100)))
}

function gradient(colors, fraction) {
  const t = clamp(fraction, 0, 1) * (colors.length - 1)
  const i = Math.min(Math.floor(t), colors.length - 2)
  return 'rgb(' + colors[i].map((v, j) => Math.round(v + (colors[i + 1][j] - v) * (t - i))).join(',') + ')'
}

const temperatures = [
  [0, 0, 255],
  [173, 216, 230],
  [255, 165, 0],
  [255, 0, 0],
]
const charges = [
  [255, 0, 0],
  [255, 165, 0],
  [0, 128, 0],
]

function temperature({ heat, atlas, values }) {
  const { TempMeterFrame: frame, TempMeterBar: bar, TempRangeIndicator: marker } = atlas
  if (!frame?.image.naturalWidth || !bar || !marker) return
  const w = 30,
    h = 210
  const g = heat.getContext('2d')
  g.setTransform(heat.width / w, 0, 0, heat.height / h, 0, 0)
  g.clearRect(0, 0, w, h)
  g.drawImage(frame.image, 0, 0, w, h)
  const fill = clamp(values.temperature / 100, 0, 1)
  const s = w / bar.width
  for (let y = h - bar.height * s - 5; y > h + 5 - fill * h; y -= bar.height * s + 2) {
    paint(g, bar, w / 2, y, 0, s, gradient(temperatures, 1 - y / h))
  }
  if (fill > 0.6 || fill < 0.4) {
    g.fillStyle = 'rgba(255,0,0,.2)'
    g.fillRect(0, fill > 0.6 ? 0 : 0.6 * h, w, 0.4 * h)
  }
  for (const stop of [0.4, 0.6]) paint(g, marker, w / 2, h * stop, 0, w / marker.width)
}

function graph({ chart, values, atlas }) {
  const line = atlas.GraphLine?.image
  if (!line?.naturalWidth) return
  const g = chart.getContext('2d')
  g.clearRect(0, 0, chart.width, chart.height)
  const scale = chart.height / Math.max(10000, values.load)
  const width = chart.width / 23
  for (const [value, color] of [
    [values.power, '#daa520'],
    [values.load, '#b0c4de'],
  ]) {
    g.drawImage(tint(line, color), chart.width - width, chart.height - 2.5 - value * scale, width, 5)
  }
}

function render(hud) {
  for (const dial of hud.dials) drawDial(dial, hud)
  temperature(hud)
  graph(hud)
}

export function updateReactor(body, item, values) {
  const hud = (body.reactorHud ??= {
    atlas: loadLayers(body, item),
    dials: body.querySelectorAll('[data-dial]'),
    heat: body.querySelector('[data-reactor-temp]'),
    chart: body.querySelector('[data-reactor-graph]'),
  })
  hud.values = values
  const { temperature: temp, load, power, fuelPower, fission, active } = values
  body.querySelector('[data-control=auto]').disabled = !active
  const attrs = item.attrs
  const condition = attrs.conditionpercentage ?? attrs.ConditionPercentage ?? attrs.condition ?? attrs.Condition
  const warnings = {
    hot: active && temp > 70,
    excess: active && power > load * 1.5,
    cold: active && temp < 30,
    lowTemp: active && temp < 40,
    lowOutput: active && power < load * 0.9,
    lowFuel: active && fuelPower < fission,
    meltdown: active && Number(condition) === 0,
    overheat: active && temp > 60,
    overproduce: active && power > load * 1.1,
    empty: active && fuelPower < fission * 0.01,
    scram: !active && temp > 0.1,
  }
  for (const lamp of body.querySelectorAll('[data-alarm]'))
    lamp.classList.toggle('lit', !!warnings[lamp.dataset.alarm])
  for (const rod of body.querySelectorAll('[data-rod]')) {
    const remaining = values.fuelRods?.[rod.dataset.rod]
    rod.hidden = remaining == null
    if (remaining != null) rod.style.setProperty('--fuel', remaining + '%')
  }
  render(hud)
}

export function updateBattery(body, values) {
  const level = clamp((values.chargePercent || 0) / 100, 0, 1)
  const bar = body.querySelector('[data-battery-gauge]')
  const sprite = gameSprite('DeviceProgressBar.Slider')
  if (sprite) {
    const [, right, , left] = sprite.slice
    const sample = sprite.width / (sprite.width - left - right)
    bar.style.setProperty('--sample', sample * 100 + '%')
    bar.style.setProperty('--origin', (left / (left + right) || 0) * 100 + '%')
  }
  bar.style.setProperty('--charge', level * 100 + '%')
  bar.style.setProperty('--fill', gradient(charges, level))
  bar.setAttribute('aria-valuenow', (level * 100).toFixed(1))
}

import { easeOutQuart as lift, lerp, norm, smoothStep } from './math.js'

const rush = (x) => (x < 0.5 ? 8 * x ** 4 : 1 - 8 * (1 - x) ** 4)
const fract = (n) => n - Math.floor(n)
const seed = (i) => fract(Math.sin(i * 1962.417 + 3.87) * 2437.41)
const red = '#c2061c',
  ink = '#101115'
const shutter = (dark) => (dark ? '#870b1d' : '#b8091f')
const mono = '"Cascadia Mono", Consolas, monospace'
const display = 'Bahnschrift,"Arial Narrow",sans-serif'
export const runningTime = 6.84

function text(g, str, x, y, font, color, align = 'left', spacing = 0) {
  g.textBaseline = 'middle'
  g.textAlign = align
  g.font = font
  g.fillStyle = color
  g.letterSpacing = spacing + 'px'
  g.fillText(str, x, y)
}
function rect(g, x, y, w, h, c) {
  g.fillStyle = c
  g.fillRect(x, y, w, h)
}
function cross(g, x, y, r, c) {
  rect(g, x - r, y, r * 2, 1, c)
  rect(g, x, y - r, 1, r * 2, c)
}
function hair(g, a, b, x, y, c) {
  g.beginPath()
  g.moveTo(a, b)
  g.lineTo(x, y)
  g.lineWidth = 0.85
  g.strokeStyle = c
  g.stroke()
}
function ticks(g, w, h, c, phase) {
  const margin = Math.max(48, w * 0.054)
  cross(g, margin, h * 0.13, 8, c)
  cross(g, w - margin, h * 0.13, 8, c)
  cross(g, margin, h * 0.875, 8, c)
  const micro = '600 13px ' + mono
  text(g, 'EUROPA', margin + 24, h * 0.13, micro, c, 'left', 1.1)
  text(g, 'SubStudio', margin + 24, h * 0.875, micro, c, 'left', 1.05)
  text(g, String(phase).padStart(2, '0') + ' / 04', w - margin - 21, h * 0.13, micro, c, 'right', 0.4)
  for (let i = -7; i <= 7; i++) {
    const length = i === 0 ? 22 : i % 3 === 0 ? 13 : 5
    rect(g, w - margin - length, h * 0.5 + i * 9, length, i === 0 ? 3 : 1, c)
  }
}

const commands = ['studio.init()', 'render("COALITION")']
function typed(str, t, d) {
  let p = 0
  const intervals = [...str].map(
    (_, i) => 0.58 + seed(i + 41) * 0.86 + (str[i] === '.' || str[i] === '(' ? 1.52 : 0)
  )
  const clock = (t / d) * intervals.reduce((sum, n) => sum + n, 0)
  return [...str].filter((_, i) => (p += intervals[i]) <= clock).join('')
}

function terminal(g, w, h, t, buffer) {
  const scale = buffer.width / w
  const c = buffer.getContext('2d')
  c.setTransform(scale, 0, 0, scale, 0, 0)
  c.clearRect(0, 0, w, h)
  const x = w * 0.245,
    y = h * 0.5
  const big = '600 44px ' + mono
  const micro = '500 13px ' + mono
  const soft = '#888f9a'
  c.save()
  c.globalAlpha = lift(norm(t, 0, 0.25))
  const grid = 12
  for (let j = 0; j < 7; j++)
    for (let i = 0; i < 40; i++) {
      if (seed(i + j * 7) < 0.2) continue
      rect(c, x + i * grid, y - 125 + j * grid, 1, 1, '#888b9360')
    }
  text(c, 'EUROPA', x, y - 100, micro, '#f13248', 'left', 1.5)
  text(c, '/    SubStudio', x + 73, y - 100, micro, soft, 'left', 1.2)
  hair(c, x, y - 74, w - x, y - 74, '#515461')
  const stages = [0.091, 0.541]
  for (let i = 0; i < 2; i++) {
    const yy = y - 26 + i * 60
    const command = typed(commands[i], t - stages[i], i === 0 ? 0.391 : 0.578)
    if (t < stages[i]) continue
    text(c, '>', x, yy, big, '#ec3445')
    const cursor = x + 51
    c.shadowColor = '#ebf7ff52'
    c.shadowBlur = 10
    text(c, command, cursor, yy, big, '#dde3e8')
    c.shadowBlur = 0
    const tw = c.measureText(command).width
    if ((i === 0 && t < stages[1]) || i === 1) rect(c, cursor + tw + 4, yy - 23, 19, 43, '#ec384d')
    if (command.length === commands[i].length) text(c, '[ OK ]', w - x - 1, yy, micro, '#cbd3dc', 'right', 1)
  }
  const load = norm(t, 0.18, 1.4)
  for (let i = 0; i < 47; i++) {
    const k = (w - 2 * x) / 47
    rect(c, x + i * k, y + 94, k - 4, 6, load * 47 > i ? '#d01b2e' : '#262731')
  }
  c.restore()
  rect(g, 0, 0, w, h, '#07090d')
  const frame = norm(t, 0.03, 0.25)
  const wave = lift(norm(t, 0.12, 1.62))
  const band = (smoothStep(norm(t, 0.09, 1.39)) * 1.23 - 0.09) * h
  if (t > 0.045) {
    g.save()
    g.beginPath()
    g.rect(0, (h * (1 - lift(frame))) / 2, w, h * lift(frame))
    g.clip()
    const step = Math.max(1.6, 2 / scale)
    for (let j = 0; j < h; j += step) {
      const pulse = Math.exp(-((j - band) ** 2) / (h * h * 0.00078))
      const shift = pulse * (12 + 8 * Math.sin(j * 0.62 + t * 46)) + Math.sin(t * 190 + j * 0.46) * 0.38
      const width = w * (1 - 0.045 * ((j - h / 2) / h) ** 2)
      g.drawImage(
        buffer,
        0,
        j * scale,
        buffer.width,
        step * scale,
        (w - width) * 0.5 + shift,
        j,
        width,
        step + 0.5
      )
    }
    g.restore()
    const scan = g.createLinearGradient(0, band - h * 0.13, 0, band + 22)
    scan.addColorStop(0, '#6798ae00')
    scan.addColorStop(0.83, '#c1eeff16')
    scan.addColorStop(0.88, '#d3f6ff3d')
    scan.addColorStop(1, '#6798ae00')
    rect(g, 0, band - h * 0.13, w, h * 0.13 + 22, scan)
    rect(g, 0, band, w, 1.4, '#c4e7e828')
  }
  if (t < 0.26) {
    const k = lift(norm(t, 0, 0.125))
    g.globalAlpha = 1 - frame
    g.shadowColor = '#effcff'
    g.shadowBlur = 22
    rect(g, w * (0.5 - 0.473 * k), h / 2 - 1, w * 0.946 * k, 2, '#fff')
    g.shadowBlur = 0
    g.globalAlpha = 1
  }
  const vig = g.createRadialGradient(w * 0.5, h * 0.5, h * 0.18, w * 0.5, h * 0.5, Math.max(h, w) * 0.61)
  vig.addColorStop(0, '#00000000')
  vig.addColorStop(1, '#000000d6')
  rect(g, 0, 0, w, h, vig)
  if (wave > 0.3) ticks(g, w, h, '#838894', 1)
  if (t > 1.25) {
    const k = norm(t, 1.25, 1.54)
    for (let i = 0; i < 15; i++) {
      const yy = seed(i * 61 + Math.floor(t * 23)) * h
      rect(g, 0, yy, w, (seed(i + 28) * 10 + 1) * k, '#a2a9b417')
    }
    rect(
      g,
      w * 0.5 - w * 0.277 * lift(k),
      h * 0.5 - 3 - 43 * rush(k),
      w * 0.554 * lift(k),
      6 + 86 * rush(k),
      red
    )
  }
}

function initialize(g, w, h, t, dark) {
  const k = norm(t, 1.47, 2.29)
  const day = t > 1.66
  const color = day ? (dark ? '#e1e1e4' : ink) : '#e6eaf2'
  if (!day) rect(g, 0, 0, w, h, '#090a0d')
  ticks(g, w, h, color, 1)
  const s = 28
  for (let i = 0; i < 44; i++) {
    const x = Math.floor((seed(i + 35) - 0.5) * 45)
    const y = Math.floor((seed(i + 170) - 0.5) * 7)
    if (seed(11 + i) * 0.84 + 0.14 < k) continue
    g.strokeStyle = day ? (dark ? '#cccdd87c' : '#1113169b') : '#dadce8b4'
    g.lineWidth = 1
    g.strokeRect(w / 2 + x * s, h / 2 + y * s, s, s)
  }
  const variations = [
    '300 113px ' + display,
    'italic 900 102px Arial',
    'bold 135px Impact',
    'bold 96px ' + mono,
  ]
  const font = variations[k < 0.21 ? 0 : k < 0.35 ? 1 : k < 0.53 ? 2 : 3]
  const str = 'INITIALIZING'
  g.save()
  g.translate(w / 2, h / 2)
  g.scale(1 - 0.111 * lift(k), 1)
  text(g, str, 0, 1, font, color, 'center', -3)
  if (!day) {
    g.strokeStyle = '#07080b'
    g.lineWidth = 1.65
    g.strokeText(str, 0, 1)
  }
  g.restore()
  if (k > 0.65) {
    const a = lift(norm(k, 0.65, 0.875))
    const b = rush(norm(k, 0.79, 1))
    rect(g, w * 0.5 - w * 0.36 * a, h * 0.5 - 58, w * 0.72 * a, 116, red)
    rect(g, 0, h * 0.5 - h * 0.5 * b, w, h * b, shutter(dark))
  }
}

function focusBrackets(g, cx, cy, s, c) {
  const d = Math.min(15, s * 0.2)
  for (const a of [-1, 1])
    for (const b of [-1, 1]) {
      const x = cx + a * s,
        y = cy + b * s
      rect(g, x, y, d * -a, -b * 2, c)
      rect(g, x, y, -a * 2, d * -b, c)
    }
}

function prisms(g, w, h, t, dark) {
  const k = norm(t, 2.29, 3.61)
  const c = dark ? '#ff4453' : red
  const fg = dark ? '#dbdce9' : '#17181c'
  ticks(g, w, h, fg, 2)
  const y = h * (0.48 + 0.09 * k)
  const x = w * (0.15 + 0.03 * lift(k))
  const a = lift(norm(k, 0.07, 0.41))
  const b = rush(norm(k, 0.65, 0.87))
  g.save()
  g.translate(x, y)
  g.scale(0.72, 1)
  g.beginPath()
  g.rect(-5, -100, 703 * a, 200)
  g.clip()
  text(g, 'COALITION', 0, -11, '128px Impact,' + display, c, 'left', -3)
  g.restore()
  if (k > 0.13) {
    rect(g, x, y + 63, 137, 5, c)
    text(g, '01', x + 155, y + 67, 'bold 16px ' + mono, c)
  }
  for (let i = 0; i < 5; i++) {
    const p = norm(k, 0.04 + i * 0.062, 0.31 + i * 0.065)
    const x = w * (0.572 + 0.058 * i) - 24 * (1 - p)
    const y = h * (0.262 + 0.107 * i) + 42 * (1 - lift(p))
    const d = lerp(12, 76, seed(i + 2)) * lift(p)
    if (p === 0) continue
    if (i % 2 === 0) {
      g.save()
      g.globalAlpha = 0.86
      g.globalCompositeOperation = dark ? 'source-over' : 'multiply'
      rect(g, x - d * 0.5, y - d * 0.5, d, d, c)
      g.restore()
    }
    g.lineWidth = 1.2
    g.strokeStyle = c
    g.strokeRect(x - d * 0.63, y - d * 0.63, d * 1.26, d * 1.26)
    if (i) hair(g, x - w * 0.058, y - h * 0.107, x, y, c)
  }
  for (let i = 0; i < 28; i++) {
    const px = w * (0.15 + seed(i * 5) * 0.69),
      py = h * (0.18 + seed(i + 293) * 0.62)
    const sz = 1 + seed(i + 28) * 3
    if (seed(i + 31) > k) continue
    rect(g, px, py, sz, sz, c)
  }
  if (b > 0) {
    g.save()
    g.translate(w * 0.5, h * 0.5)
    g.rotate(-0.49)
    rect(g, -2 * w, -h + b * h * 0.85, w * 4, Math.min(h * 3, b * h * 3), dark ? '#050609' : '#14151a')
    g.restore()
  }
  if (k > 0.855) {
    rect(g, 0, 0, w, h, '#0a0b0e')
    const m = norm(k, 0.855, 1)
    rect(g, 0, h * 0.48, w * (1 - m), h * 0.043, c)
    text(g, 'EUROPA', w * 0.5, h * 0.5, 'bold 24px ' + mono, '#e9e9f1', 'center', 8 + 15 * m)
  }
}
function glassTitles(g, w, h, t, dark) {
  const k = norm(t, 3.61, 4.98)
  const c = dark ? '#f45565' : '#a50c1b'
  const fg = dark ? '#c8cbd1' : '#272932'
  ticks(g, w, h, c, 3)
  if (k < 0.2) rect(g, 0, 0, w * (1 - lift(k * 5)), h, '#090a0e')
  const y = h * 0.496
  const cut = lift(norm(k, 0.36, 0.64))
  const x = w * 0.076
  g.save()
  g.translate(w / 2, y)
  g.rotate(-0.34)
  for (let i = 0; i < 5; i++) {
    const r = norm(k, 0.12 + i * 0.04, 0.55 + i * 0.04)
    const l = 110 + 38 * i
    for (const sign of [-1, 1]) {
      const py = sign * (i - 2) * 21
      hair(g, sign * 59, py, sign * (59 + l * r), py, fg)
      if (r > 0.82) text(g, '0' + (i + 1), sign * (77 + l * r), py, '11px ' + mono, fg, 'center')
    }
  }
  g.restore()
  for (const sign of [-1, 1]) {
    const a = lift(norm(k, 0.17 + (sign < 0 ? 0.11 : 0), 0.56 + (sign < 0 ? 0.11 : 0)))
    g.save()
    if (sign > 0) {
      g.translate(w, 0)
      g.scale(-1, 1)
    }
    g.translate(x, y)
    g.beginPath()
    g.rect(0, -44, 342 * a, 88)
    g.clip()
    text(g, 'SubStudio', 5, 0, 'bold 58px ' + display, c, 'left', -1.6)
    if (cut < 1) rect(g, 0, -36, 332 * (1 - cut), 72, c)
    g.restore()
  }
  if (k > 0.82) {
    const m = rush(norm(k, 0.82, 1))
    g.save()
    g.translate(w * (1.15 - 1.6 * m), 0)
    g.transform(1, 0, 0.39, 1, 0, 0)
    rect(g, 0, -1, 2 * w, h + 2, shutter(dark))
    g.restore()
  }
}
function registration(g, w, h, t, dark) {
  const k = norm(t, 4.98, 6.23)
  const color = dark ? '#ff4557' : red
  ticks(g, w, h, color, 4)
  if (k < 0.18) rect(g, 0, 0, w * (1 - lift(k / 0.18)), h, shutter(dark))
  const cx = w * 0.525,
    cy = h * 0.477
  const lock = lift(norm(k, 0.08, 0.62))
  focusBrackets(g, cx, cy, w * (0.32 - 0.215 * lock), color)
  if (k < 0.69) {
    g.globalAlpha = 1 - norm(k, 0.47, 0.69)
    text(g, '01', w * 0.159, h * 0.66, '128px Impact,' + display, color, 'center', -3)
    text(g, 'COALITION', w * 0.159, h * 0.66 + 77, 'bold 17px ' + mono, color, 'center', 3)
    g.globalAlpha = 1
  }
  for (let i = 0; i < 45; i++) {
    const x = w * (0.112 + 0.0174 * i)
    const y = h * 0.785
    const extent = i % 5 === 0 ? 14 : 5
    rect(g, x, y, 1, extent, color)
    if (i < lock * 45) rect(g, x - 1, y - 8, 5, 3, color)
  }
  if (k > 0.47) {
    const fade = norm(k, 0.47, 0.86)
    for (let i = 0; i < 12; i++) {
      const n = i % 4
      const e = lift(norm(fade, 0.07 * n, 0.66 + 0.07 * n))
      const rowH = h / 12
      rect(g, 0, i * rowH, w * e, rowH + 1, dark ? '#101114ba' : '#e8ebf1a1')
    }
  }
}

const scanAt = (sec) => lerp(4.87, -1.94, lift(norm(sec, 4.98, 4.98 + (runningTime - 4.98) * 0.719)))

export function drawSequence(g, w, h, sec, dark, buffer) {
  g.clearRect(0, 0, w, h)
  if (sec < 1.47) {
    terminal(g, w, h, sec, buffer)
    return null
  }
  if (sec < 2.29) {
    initialize(g, w, h, sec, dark)
    const k = norm(sec, 1.47, 2.29)
    return {
      showSub: false,
      section: false,
      pages: 0.5 * k,
      phase: k,
      fan: 1 - k,
      span: 11,
      distance: 10,
      yaw: 0.9,
      roll: -0.23,
      blur: 15,
    }
  }
  if (sec < 3.61) {
    const t = norm(sec, 2.29, 3.61)
    const k = 0.59 * lift(t) + 0.16 * t + 0.25 * rush(norm(t, 0.49, 0.93))
    prisms(g, w, h, sec, dark)
    return {
      showSub: false,
      section: false,
      phase: 1.36 + 2.3 * k,
      cloud: 1.35,
      time: sec - 2.29,
      ox: 0.065,
      yaw: lerp(0.33, 1.014, k),
      pitch: lerp(0.11, 0.42, k),
      roll: lerp(-0.9, 0.52, k),
      span: lerp(11.5, 4.45, k),
      distance: lerp(9, 5.8, k),
      blur: 17 + 13 * lift(t),
    }
  }
  if (sec < 4.98) {
    const t = norm(sec, 3.61, 4.98)
    const k = 0.77 * lift(t) + 0.23 * smoothStep(t)
    glassTitles(g, w, h, sec, dark)
    return {
      showSub: false,
      section: false,
      pages: 1,
      phase: 2.39 * k,
      fan: 1 - k * 0.94,
      ox: 0,
      oy: 0,
      yaw: lerp(-0.18, 0.537, k),
      pitch: 0.165,
      roll: lerp(1.038, 0.687, k),
      span: lerp(5.6, 12.42, k),
      distance: lerp(5.35, 9.25, k),
      blur: 24,
      focus: lerp(4.6, 9.25, k),
    }
  }
  const k = norm(sec, 4.98, runningTime)
  const m = 0.88 * lift(k) + 0.12 * k
  registration(g, w, h, sec, dark)
  return {
    cut: scanAt(sec),
    time: sec,
    scanAt,
    section: true,
    phase: k * 2.7,
    cloud: 1,
    pages: 1,
    trace: 1,
    spread: 1 - lift(norm(k, 0, 0.75)),
    yaw: lerp(0.97, 0.57, m),
    roll: lerp(-0.54, 0.21, m),
    ox: 0.012,
    pitch: lerp(0.46, 0.29, m),
    span: lerp(4.2, 12.33, m),
    distance: lerp(9, 15, m),
    blur: 7 + 20 * rush(norm(k, 0.42, 0.7)),
  }
}

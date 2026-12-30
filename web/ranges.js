import { flag, lightSettings, scaleOf, turretPose } from './art.js'
import { clamp, rotate } from './math.js'

const ink = '#08171e'
const mint = '#72ebbe'
const cyan = '#74e5fc'
const red = '#ff846e'
const number = (v) => +v.toFixed(1)
const add = ([x, y], [u, v]) => [x + u, y + v]
const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1])

function stroke(g, color, dashed = false, fill = false) {
  if (fill) {
    g.fillStyle = color + '10'
    g.fill()
  }
  g.setLineDash(dashed ? [5, 4] : [])
  g.strokeStyle = ink + 'bd'
  g.lineWidth = 3
  g.stroke()
  g.strokeStyle = color
  g.lineWidth = dashed ? 1.2 : 1.5
  g.stroke()
  g.setLineDash([])
}

function line(g, p, q, color) {
  g.beginPath()
  g.moveTo(...p)
  g.lineTo(...q)
  stroke(g, color, true)
}

function caption(g, [x, y], title, color, view, occupied) {
  g.font = '600 12px "Segoe UI","Microsoft YaHei UI",sans-serif'
  const w = Math.ceil(g.measureText(title).width) + 14
  y = clamp(y, 33, view.h - 13)
  const candidates = [
    [0, 0],
    [0, 23],
    [0, -23],
    [w / 2 + 20, 0],
    [-w / 2 - 20, 0],
    [w / 2 + 20, 23],
    [-w / 2 - 20, 23],
  ]
  const at = candidates
    .map(([u, v]) => [
      Math.round(clamp(x + u - w / 2, 24, view.w - w - 5)),
      Math.round(clamp(y + v - 10, 23, view.h - 23)),
    ])
    .find(
      ([left, top]) =>
        !occupied.some(
          ([u, v, a, b]) => left + w + 3 > u && left < u + a + 3 && top + 22 > v && top < v + b + 2
        )
    )
  if (!at) return
  const [left, top] = at
  occupied.push([left, top, w, 20])
  g.fillStyle = ink + 'ed'
  g.fillRect(left, top, w, 20)
  g.textBaseline = 'middle'
  g.fillStyle = color
  g.textAlign = 'center'
  g.fillText(title, left + w / 2, top + 10)
}

function drawKnob(g, h, active) {
  g.save()
  g.translate(...h.pt)
  if (h.part === 'move') g.rotate(Math.PI / 4)
  g.fillStyle = ink
  g.fillRect(-7, -7, 14, 14)
  g.fillStyle = active ? '#ffcc00' : h.color
  g.fillRect(-5, -5, 10, 10)
  if (!active) {
    g.fillStyle = ink
    g.fillRect(-2, -2, 4, 4)
  }
  g.restore()
}

function shapesOf(e, prefab, lighting) {
  const attrs = e.attrs
  const exit = e.kind === 'WayPoint' && attrs.spawn?.toLowerCase() === 'exitpoint'
  const lamp =
    lighting &&
    e.kind === 'Item' &&
    prefab?.lights &&
    !prefab.turret &&
    !prefab.door &&
    !e.hidden &&
    !e.disabled &&
    Number(
      attrs.conditionpercentage ?? attrs.ConditionPercentage ?? attrs.condition ?? attrs.Condition ?? 100
    ) > 0 &&
    (/lighting/i.test(prefab.subcategory) ||
      prefab.category === 'Electrical' ||
      /lamp|light/i.test(e.identifier))
  if ((!exit && !e.ranges && !lamp) || e.parent) return []
  const [x, y, w, h] = e.rect
  const origin = [x + w / 2, -y + h / 2]
  const ranges = e.ranges || {}
  const shapes = []
  const box = (shape, width, height) => shapes.push({ ...shape, width, height })
  const circle = (shape, radius) => shapes.push({ ...shape, radius })
  const scale = prefab ? scaleOf(e, prefab) : 1
  const rotation = (+(attrs.Rotation ?? attrs.rotation ?? 0) * Math.PI) / 180
  const flipX = flag(attrs.flippedx ?? attrs.FlippedX) ? -1 : 1
  const flipY = flag(attrs.flippedy ?? attrs.FlippedY) ? -1 : 1
  function at(
    component,
    index,
    values,
    field,
    title,
    color,
    offset = null,
    unit = 1,
    angle = 0,
    fx = 1,
    fy = 1
  ) {
    const [u, v] = values[offset] || [0, 0]
    const center = add(origin, rotate(u * fx * unit, -v * fy * unit, angle))
    return { component, index, values, field, title, color, offset, center, angle, unit, fx, fy }
  }

  for (const [tx, ty, tw, th] of ranges.Trigger || []) {
    const width = tw ? Math.trunc(tw * scale) : w
    const height = th ? Math.trunc(th * scale) : h
    let left = Math.trunc(x + tx * scale),
      top = Math.trunc(y + ty * scale)
    if (flipX < 0) left = x * 2 + w - left - width
    if (flipY < 0) top = y * 2 - h - top + height
    shapes.push({
      interaction: true,
      center: [left + width / 2, -top + height / 2],
      width,
      height,
      unit: 1,
      angle: 0,
    })
  }

  const each = (name, fn) =>
    ranges[name]?.forEach((values, index) => fn(at.bind(null, name, index, values), values))
  each('MotionSensor', (shape, a) => {
    box(shape('sensor', '探测区', cyan, 'DetectOffset', 1, 0, flipX, flipY), a.RangeX * 2, a.RangeY * 2)
  })
  each('WifiComponent', (shape, a) => circle(shape('Range', '无线', cyan), a.Range))
  if (lamp) {
    const lights = prefab.lights
      .map((def, i) => ({ i, light: lightSettings(e, def, i) }))
      .filter(
        ({ light: l }) =>
          l.on &&
          !l.parent &&
          !l.directional &&
          l.texture &&
          l.color[3] > 0 &&
          l.texture.origin.every((n) => Math.abs(n - 0.5) < 0.05)
      )
      .sort((a, b) => b.light.range - a.light.range)
    if (lights.length) {
      const { i, light } = lights[0]
      const source = at('LightComponent', i, {}, 'Range', '照明', mint)
      const [dx, dy] = light.offset
      const fx = prefab.canFlipX === false ? 1 : flipX
      const fy = prefab.canFlipY === false ? 1 : flipY
      source.center = add(origin, rotate(dx * scale * fx, -dy * scale * fy, rotation))
      circle(source, light.range)
    }
  }
  each('Engine', (shape, a) => {
    const turret = turretPose(e, prefab)
    const prop = shape(
      null,
      '螺旋桨',
      mint,
      'PropellerPos',
      scale,
      turret ? turret.angle - Math.PI : rotation,
      turret ? 1 : flipX,
      flipY
    )
    circle(prop, a.DisablePropellerDamage ? 0 : a.DamageRange)
  })
  each('TriggerComponent', (shape, a) => {
    const rect = a.Width > 0 && a.Height > 0
    const trigger = shape(rect ? 'body' : 'Radius', '触发区', cyan, 'BodyOffset', scale, rotation, flipX, flipY)
    if (rect) box(trigger, a.Width, a.Height)
    else circle(trigger, a.Radius)
  })
  each('EntitySpawnerComponent', (shape, a) => {
    const area = (prefix, name, color) => {
      const rect = a[prefix + 'Shape'] !== 'Circle'
      const guide = shape(prefix + (rect ? 'Bounds' : 'Radius'), name, color, prefix + 'Offset')
      if (prefix === 'SpawnArea') guide.padding = a.MaximumAmountRangePadding
      if (rect) box(guide, ...a[guide.field])
      else circle(guide, a[guide.field])
    }
    area('SpawnArea', '生成区', red)
    if (a.OnlySpawnWhenCrewInRange) area('CrewArea', '船员检测区', mint)
  })
  each('ElectricalDischarger', (shape, a) => {
    const arc = shape('Range', '分支电弧', cyan)
    if (a.RaycastRange > 0) {
      const angle = prefab?.hasBody ? rotation + (flipX < 0 ? Math.PI : 0) : (turretPose(e, prefab)?.angle ?? 0)
      arc.center = add(origin, rotate(a.RaycastRange, 0, angle))
      arc.rayAngle = angle
    }
    circle(arc, a.Range)
  })
  if (exit) {
    const size = (attrs.exitpointsize ?? attrs.ExitPointSize ?? '0,0').split(',').map(Number)
    box(at(null, 0, {}, 'exitpointsize', '出口区', cyan), ...size)
  }

  return shapes
}

export function rangeBounds(e, prefab, lighting = false) {
  let left = Infinity,
    top = Infinity,
    right = -Infinity,
    bottom = -Infinity
  for (const shape of shapesOf(e, prefab, lighting)) {
    if (shape.component === 'WifiComponent' && shape.radius > 2000) continue
    const {
      center: [x, y],
      angle,
      unit,
      padding = 0,
    } = shape
    const c = Math.abs(Math.cos(angle)),
      s = Math.abs(Math.sin(angle))
    const dx = (shape.radius ?? (shape.width * c + shape.height * s) / 2) * unit + padding
    const dy = (shape.radius ?? (shape.height * c + shape.width * s) / 2) * unit + padding
    left = Math.min(left, x - dx)
    top = Math.min(top, y - dy)
    right = Math.max(right, x + dx)
    bottom = Math.max(bottom, y + dy)
  }
  return left === Infinity ? null : [left, -top, right - left, bottom - top]
}

export function rangeGuide(view, e, g = null) {
  const shapes = shapesOf(e, view.prefabs[e.key], view.lighting)
  if (!shapes.length) return []
  const [x, y, w, h] = e.rect
  const origin = view.screen(x + w / 2, y - h / 2)
  const zoom = view.zoom
  const handles = []
  const blocked = [
    origin,
    ...Object.values(view.turretArc?.handles ?? {}),
    ...(view.handles?.(e) || []).map((h) => h.pt),
  ]
  const tagY = clamp(origin[1] - (h * zoom) / 2 - 19, 35, view.h - 18)
  const hasTag = view.mode !== 'agent' && !view.annotateIds?.length
  const labels = []
  g?.save()

  function knob(shape, part, anchor, title, cursor, extra = {}) {
    if (shape.values.readOnly) return
    const key = ['range', shape.component, shape.index, shape.field, part].join(':')
    const onScreen = ([u, v]) => u >= 31 && v >= 31 && u <= view.w - 11 && v <= view.h - 11
    if (!onScreen(anchor)) return
    const open = (p) =>
      onScreen(p) &&
      !blocked.some((q) => distance(p, q) < 20) &&
      !(hasTag && Math.abs(p[0] - origin[0]) < 76 && Math.abs(p[1] - tagY) < 18)
    let pt = anchor
    if (!open(pt)) {
      const candidates = [
        [24, 0],
        [-24, 0],
        [0, 24],
        [0, -24],
        [24, 24],
        [-24, 24],
        [24, -24],
        [-24, -24],
        [48, 0],
        [-48, 0],
        [0, 48],
      ]
      pt = candidates.map((delta) => add(anchor, delta)).find(open)
      if (!pt) return
      if (g) line(g, anchor, pt, shape.color)
    }
    blocked.push(pt)
    handles.push({ ...shape, ...extra, key, pt, title, cursor, part, label: shape.title })
  }

  function box(shape, width, height) {
    const { center, angle, unit, field, title, color, offset } = shape
    const hx = (width * unit) / 2,
      hy = (height * unit) / 2
    if (g) {
      g.save()
      g.translate(...center)
      g.rotate(angle)
      g.beginPath()
      g.rect(-hx, -hy, hx * 2, hy * 2)
      stroke(g, color, shape.values.readOnly, true)
      g.restore()
      labels.push([
        add(center, [0, Math.abs(Math.sin(angle)) * hx + Math.abs(Math.cos(angle)) * hy + 18]),
        title + '  ' + number(width) + ' × ' + number(height),
        color,
      ])
    }
    if (offset) knob(shape, 'move', center, '移动' + title, 'move')
    const compact = Math.min(hx, hy) < 39
    const sides = compact
      ? [
          [center[0] > origin[0] ? 1 : -1, 0],
          [0, center[1] < origin[1] ? -1 : 1],
        ]
      : [
          [1, 0],
          [-1, 0],
          [0, -1],
          [0, 1],
        ]
    for (const [sx, sy] of sides) {
      const point = add(center, rotate(sx * hx, sy * hy, angle))
      const vertical = !!sx !== Math.abs(Math.sin(angle)) < Math.SQRT1_2
      knob(
        shape,
        sx ? 'x' + sx : 'y' + sy,
        point,
        title + (sx ? '宽度' : '高度'),
        vertical ? 'ns-resize' : 'ew-resize',
        { sx, sy, width, height }
      )
    }
    if (!compact && (field === 'sensor' || field === 'exitpointsize')) {
      for (const sx of [-1, 1])
        for (const sy of [-1, 1]) {
          knob(
            shape,
            'xy' + sx + sy,
            add(center, [sx * hx, sy * hy]),
            '调整' + title,
            sx === sy ? 'nwse-resize' : 'nesw-resize',
            { sx, sy, width, height }
          )
        }
    }
  }

  function circle(shape, radius) {
    const { center, unit, color, title, offset, field } = shape
    const r = radius * unit
    const [cx, cy] = center
    const lengths = [view.w - cx - 26, cy - 44, cx - 42, view.h - cy - 70]
    const axis = lengths.indexOf(Math.max(...lengths))
    const dir = [
      [1, 0],
      [0, -1],
      [-1, 0],
      [0, 1],
    ][axis]
    const room = Math.max(35, lengths[axis])
    const factor =
      e.rangeRatio?.field === field &&
      e.rangeRatio.component === shape.component &&
      e.rangeRatio.index === shape.index
        ? e.rangeRatio.factor
        : Math.max(1, r / room)
    const point = add(
      center,
      dir.map((d) => (d * r) / factor)
    )
    if (g) {
      if (shape.component === 'WifiComponent') {
        for (const [u, v] of [
          [r, 0],
          [0, r],
        ])
          line(g, [cx - u, cy - v], [cx + u, cy + v], color + '80')
      }
      g.beginPath()
      g.arc(cx, cy, r, 0, 2 * Math.PI)
      stroke(
        g,
        color,
        !field || shape.values.readOnly,
        shape.component !== 'LightComponent' && r < Math.max(view.w, view.h)
      )
      if (factor > 1 && field) line(g, center, point, color)
      labels.push([
        add(field ? point : center, [0, field ? 20 : r + 16]),
        title + '  半径 ' + number(radius),
        color,
      ])
    }
    if (offset) knob(shape, 'move', center, '移动' + title, 'move')
    if (field)
      knob(
        shape,
        'radius',
        point,
        '调整' + title + '半径' + (factor > 1 ? '（按比例）' : ''),
        dir[0] ? 'ew-resize' : 'ns-resize',
        { radius, factor, dir }
      )
  }

  for (const shape of shapes) {
    const [u, v] = shape.center
    const [cx, cy] = (shape.center = view.screen(u, -v))
    shape.unit *= zoom
    const { component, width, height, radius, padding, center, color, unit } = shape
    if (shape.interaction) {
      if (g) {
        g.beginPath()
        g.rect(cx - (width * zoom) / 2, cy - (height * zoom) / 2, width * zoom, height * zoom)
        stroke(g, mint, true)
        if (width * zoom >= 72) labels.push([[cx, cy + (height * zoom) / 2 + 15], '交互区', mint])
      }
      continue
    }
    if (component === 'Engine') {
      if (g) line(g, origin, center, mint)
      if (radius > 0)
        circle({ ...shape, title: '伤害区', offset: null, color: red, unit: zoom }, (radius * unit) / zoom)
      knob(shape, 'move', center, '移动螺旋桨', 'move')
      continue
    }
    if (g && padding > 0) {
      g.beginPath()
      if (radius != null) g.arc(cx, cy, (radius + padding) * unit, 0, Math.PI * 2)
      else {
        const a = (width + 2 * padding) * unit,
          b = (height + 2 * padding) * unit
        g.rect(cx - a / 2, cy - b / 2, a, b)
      }
      stroke(g, color, true)
    }
    if (shape.rayAngle != null) {
      if (g) line(g, origin, center, cyan)
      knob({ ...shape, field: 'RaycastRange', angle: shape.rayAngle }, 'ray', center, '调整主电弧长度', 'grab')
    }
    if (radius != null) circle(shape, radius)
    else box(shape, width, height)
  }
  if (g) {
    const occupied = blocked.map(([x, y]) => [x - 7, y - 7, 14, 14])
    if (hasTag) occupied.push([origin[0] - 66, tagY - 10, 132, 20])
    for (const { x, y, w, h } of view.labels || []) occupied.push([x, y, w, h])
    for (const [pt, text, color] of labels) {
      caption(g, pt, text, color, view, occupied)
    }
    for (const handle of handles) drawKnob(g, handle, view.activeHandle === handle.key)
    g.restore()
  }
  return handles
}

export function adjustRange(view, e, handle, worldPoint, ev) {
  const { field, component, index, values, pt, angle, unit, fx, fy, offset, part } = handle
  const screen = view.screen(...worldPoint)
  const [dx, dy] = rotate((screen[0] - pt[0]) / unit, (screen[1] - pt[1]) / unit, -angle)
  const step = ev.shiftKey ? 10 : ev.altKey && component ? 0.1 : 1
  const round = (n) => +(Math.round(n / step) * step).toFixed(1)
  const attrs = {}
  const preview = { ...e }
  if (part === 'move') {
    const [x, y] = values[offset]
    attrs[offset] = [round(x + dx * fx), round(y - dy * fy)]
  } else if (part === 'radius') {
    const [u, v] = handle.dir
    const anchor = add(handle.center, [
      (u * handle.radius * unit) / handle.factor,
      (v * handle.radius * unit) / handle.factor,
    ])
    const target = add(anchor, [screen[0] - pt[0], screen[1] - pt[1]])
    const max = component === 'ElectricalDischarger' ? 5000 : component === 'LightComponent' ? 4096 : Infinity
    attrs[field] = clamp(round((distance(target, handle.center) * handle.factor) / unit), 0, max)
    preview.rangeRatio = { field, component, index, factor: handle.factor }
  } else if (part === 'ray') {
    attrs[field] = clamp(round(values[field] + dx), 0, 5000)
  } else {
    const { sx, sy, width, height } = handle
    const w = sx ? Math.max(0, round(width / 2 + sx * dx) * 2) : width
    const h = sy ? Math.max(0, round(height / 2 + sy * dy) * 2) : height
    if (field === 'sensor') {
      if (sx) attrs.RangeX = Math.min(1000, w / 2)
      if (sy) attrs.RangeY = Math.min(1000, h / 2)
    } else if (field === 'body') {
      if (sx) attrs.Width = Math.max(step, w)
      if (sy) attrs.Height = Math.max(step, h)
    } else attrs[field] = [w, h]
  }
  if (field === 'sensor') {
    const { RangeX, RangeY, DetectOffset } = { ...values, ...attrs }
    const x = clamp(DetectOffset[0], -RangeX, RangeX),
      y = clamp(DetectOffset[1], -RangeY, RangeY)
    if (attrs.DetectOffset || x !== DetectOffset[0] || y !== DetectOffset[1]) attrs.DetectOffset = [x, y]
  }
  const op = { op: 'set', id: e.id, attrs }
  if (component === 'LightComponent') {
    Object.assign(op, { component, index })
    const components = [...e.components]
    const i = components.findIndex((row) => row.name.toLowerCase() === 'lightcomponent' && row.index === index)
    const row = components[i] || { name: component, index, attrs: {} }
    components[i < 0 ? components.length : i] = { ...row, effective: { ...row.effective, range: attrs.Range } }
    preview.components = components
  } else if (component) {
    Object.assign(op, { component, index })
    const all = [...e.ranges[component]]
    all[index] = { ...values, ...attrs }
    preview.ranges = { ...e.ranges, [component]: all }
  } else preview.attrs = { ...e.attrs, exitpointsize: attrs.exitpointsize.join(',') }
  return {
    preview,
    operations: [op],
    label: '调整' + (offset === 'PropellerPos' ? '螺旋桨位置' : handle.label),
  }
}

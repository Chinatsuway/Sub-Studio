import { lerp, randomSequence, rotate, smoothStep } from './math.js'

const RAD = Math.PI / 180
const WHITE = [255, 255, 255, 255]
const ZERO = [0, 0]
const ONE = [1, 1]
const CENTER = [0.5, 0.5]

export function line(g, a, b, color, width = 1) {
  g.lineWidth = width
  g.strokeStyle = color
  g.beginPath()
  g.moveTo(...a)
  g.lineTo(...b)
  g.stroke()
}

function pair(value, fallback = ZERO) {
  if (value == null) return fallback
  const [x, y] = Array.isArray(value) ? value : value.split(',')
  return Number.isFinite(+x) && Number.isFinite(+y) ? [+x, +y] : fallback
}

export function color(value, fallback = WHITE) {
  if (Array.isArray(value)) return value
  if (!value) return fallback
  if (/^#([0-9a-f]{6}|[0-9a-f]{8})$/i.test(value)) {
    const [r, g, b, a = 255] = value
      .slice(1)
      .match(/../g)
      .map((n) => parseInt(n, 16))
    return [r, g, b, a]
  }
  const c = value.split(',').map(Number)
  if (c.length < 3 || !c.every(Number.isFinite)) return fallback
  const scale = c.some((n) => n > 1) ? 1 : 255
  return [c[0] * scale, c[1] * scale, c[2] * scale, c[3] == null ? 255 : c[3] * scale]
}

function multiply(a, b) {
  if (!b) return a
  return a.map((v, i) => Math.round((v * b[i]) / 255))
}

export function flag(v) {
  return v === true || v === '1' || /^true$/i.test(v)
}

export function storedRect(e) {
  const rect = e.attrs.rect ?? e.attrs.Rect
  return rect ? rect.split(',').map(Number) : e.rect.slice()
}

export function scaleOf(e, p) {
  const value = Number(e.turret?.scale ?? e.attrs?.Scale ?? e.attrs?.scale ?? p.scale)
  const min = e.kind === 'Structure' ? 0.1 : (p.minScale ?? 0.01)
  return Math.min(p.maxScale ?? 10, Math.max(min, value))
}

function component(e, name) {
  return e.components?.find((c) => c.name === name && (c.index ?? 0) === 0)?.attrs
}

export function turretPose(e, p) {
  const t = e.turret
  if (!p) return null
  const raw = e.components?.find((c) => c.name.toLowerCase() === 'turret')?.attrs
  if (!t && !p?.turret && !raw) return null
  const [left, top, w, h] = e.rect
  const scale = scaleOf(e, p)
  const base =
    t?.baseRotation ?? raw?.BaseRotation ?? raw?.baserotation ?? e.attrs?.Rotation ?? e.attrs?.rotation ?? 0
  const [bx, by] = t?.barrelPos ?? pair(raw?.BarrelPos ?? raw?.barrelpos, p?.turret?.barrelPos)
  const limits = t?.limits ?? pair(raw?.RotationLimits ?? raw?.rotationlimits, p?.turret?.rotationLimits)
  const halfW = Math.trunc(w / 2),
    halfH = Math.trunc(h / 2)
  const [dx, dy] = rotate(bx * scale - halfW, by * scale - halfH, base * RAD)
  const degrees = (limits[0] + limits[1]) / 2
  return { x: left + halfW + dx, y: -top + halfH + dy, limits, angle: degrees * RAD }
}

export function doorOpening(e, door) {
  const c = e.components?.find((c) => c.name.toLowerCase() === 'door')
  return Number(flag(c?.loaded?.IsOpen ?? c?.attrs?.IsOpen ?? c?.attrs?.isopen ?? door.isOpen))
}

function layer(e, p, depth) {
  if (e.kind === 'Structure') {
    if (depth >= 0.9) return 0
    if (depth <= 0.5 && p?.hasBody && !p.platform) return 2
  }
  return depth > 0.5 ? 1 : 3
}

function compare(a, b) {
  return a.layer - b.layer || b.depth - a.depth || b.tie - a.tie
}

function boundsOf(list, fallback) {
  if (!list.length) return fallback
  let left = Infinity,
    top = Infinity,
    right = -Infinity,
    bottom = -Infinity
  for (const part of list) {
    left = Math.min(left, part.left)
    top = Math.min(top, part.top)
    right = Math.max(right, part.right)
    bottom = Math.max(bottom, part.bottom)
  }
  return [left, -top, right - left, bottom - top]
}

export function shape(
  sprite,
  x,
  y,
  width,
  height,
  angle,
  flipX,
  flipY,
  tint,
  depth,
  group,
  tie,
  origin = CENTER
) {
  const dx = (0.5 - origin[0]) * width * (flipX ? -1 : 1)
  const dy = (0.5 - origin[1]) * height * (flipY ? -1 : 1)
  const cos = Math.cos(angle),
    sin = Math.sin(angle)
  const cx = x + dx * cos - dy * sin,
    cy = y + dx * sin + dy * cos
  const rx = (Math.abs(width * cos) + Math.abs(height * sin)) / 2
  const ry = (Math.abs(width * sin) + Math.abs(height * cos)) / 2
  return {
    sprite,
    cx,
    cy,
    width,
    height,
    angle,
    flipX,
    flipY,
    tint,
    depth,
    layer: group,
    tie,
    left: cx - rx,
    right: cx + rx,
    top: cy - ry,
    bottom: cy + ry,
  }
}

function wireParts(e, p, tint, depth) {
  const a = component(e, 'Wire') || {}
  const sprite = p?.wire
  const width = Number(a.Width ?? a.width ?? 0.3) * (sprite?.src[3] ?? 16)
  const z = flag(a.UseSpriteDepth ?? a.usespritedepth) ? depth : (sprite?.depth ?? 0.855)
  const out = []
  if (width > 0) {
    for (let i = 1; i < e.nodes.length; i++) {
      const [x0, y0] = e.nodes[i - 1],
        [x1, y1] = e.nodes[i]
      const length = Math.hypot(x1 - x0, y1 - y0)
      if (!length) continue
      const part = shape(
        sprite,
        (x0 + x1) / 2,
        -(y0 + y1) / 2,
        length,
        width,
        Math.atan2(y0 - y1, x1 - x0),
        false,
        false,
        tint,
        z,
        layer(e, p, depth),
        e.id % 100
      )
      part.wire = true
      out.push(part)
    }
  }
  return out
}

function placeLights(output, e, p, x, y, angle, scale, fx, fy, turret, tile) {
  if (!p.lights || e.hidden || e.disabled) return
  const a = e.attrs || {}
  if (Number(a.conditionpercentage ?? a.ConditionPercentage ?? a.condition ?? a.Condition ?? 100) <= 0) return
  p.lights.forEach((def, i) => {
    if (def.parent === 'wearable') return
    const light = lightSettings(e, def, i)
    if (!light.on) return
    const [ox, oy] = light.offset
    const [dx, dy] = rotate(ox * scale * (fx ? -1 : 1), oy * scale * (fy ? 1 : -1), angle)
    output.push({
      id: e.id,
      light,
      x: (turret?.x ?? x) + dx,
      y: (turret?.y ?? y) + dy,
      angle: turret && def.parent === 'turret' ? turret.angle : angle + light.rotation * RAD,
      fx,
      fy,
      size: scale * light.scale,
      tile,
    })
  })
}

export function lightSettings(e, def, i) {
  const row = e.components?.find((c) => c.name.toLowerCase() === 'lightcomponent' && c.index === i)
  return row?.effective ? { ...def, ...row.effective } : def
}

// A single structure flip reverses the stored angle, not the direction of a screen-space turn.
export function rotationOf(e, p) {
  const a = e.attrs || {}
  const angle = Number(e.turret?.baseRotation ?? a.Rotation ?? a.rotation ?? 0)
  if (e.kind !== 'Structure') return angle
  const fx = p?.canFlipX !== false && flag(a.flippedx ?? a.FlippedX)
  const fy = p?.canFlipY !== false && flag(a.flippedy ?? a.FlippedY)
  return fx !== fy ? -angle : angle
}

function visibleDecorations(p, attached) {
  const behavior = p.attachedSprite?.decorationBehavior
  if (behavior === (attached ? 'hidewhenvisible' : 'hidewhennotvisible')) return
  return p.decorations
}

export function variableAppearance(p, e) {
  if (!p?.decorations || e?.parent) return false
  const attached = !!(e ? e.attached : p.previewAttached)
  return visibleDecorations(p, attached)?.some(
    (d) => (d.attached == null || d.attached === attached) &&
      (d.choice || d.randomOffset || d.randomRotation || d.randomScale)
  )
}

function parts(e, p, prefabs, contentsById, lights) {
  const a = e.attrs || {}
  const [left, y, w, h] = e.rect
  const top = -y
  const structure = e.kind === 'Structure'
  const depth = Number(e.depth ?? a.SpriteDepth ?? a.spritedepth ?? p?.depth ?? 0.5)
  const group = layer(e, p, depth)
  const tie = e.id % 100
  let tint = color(a.SpriteColor ?? a.spritecolor, p?.color)
  if (flag(a.HiddenInGame ?? a.hiddeningame) || flag(a.IsDisabled ?? a.isdisabled)) {
    tint = tint.map((c) => c * 0.5)
  }
  if (e.nodes?.length) return wireParts(e, p, tint, depth)
  if (e.wire) return []
  if (!structure && e.kind !== 'Item') return []
  if (!p?.sprite) {
    if (p?.lights && lights)
      placeLights(
        lights,
        e,
        p,
        left + w / 2,
        top + h / 2,
        Number(a.Rotation ?? a.rotation ?? 0) * RAD,
        scaleOf(e, p),
        flag(a.flippedx ?? a.FlippedX),
        flag(a.flippedy ?? a.FlippedY),
        turretPose(e, p),
        null
      )
    return [shape(null, left + w / 2, top + h / 2, w, h, 0, false, false, WHITE, depth, group, tie)]
  }
  const out = []
  const cx = left + w / 2,
    cy = top + h / 2
  const scale = scaleOf(e, p)
  const fx = p.canFlipX !== false && flag(a.flippedx ?? a.FlippedX)
  const fy = p.canFlipY !== false && flag(a.flippedy ?? a.FlippedY)
  const angle = Number(e.turret?.baseRotation ?? a.Rotation ?? a.rotation ?? 0) * RAD
  const tiled = structure || p.resizeX || p.resizeY
  const rotation = structure ? angle * (fx !== fy ? -1 : 1) : tiled ? 0 : angle
  const texScale = structure
    ? pair(a.TextureScale ?? a.texturescale, p.textureScale ?? ONE).map((n) => Math.min(10, Math.max(0.01, n)))
    : ONE
  const offset = structure ? pair(a.TextureOffset ?? a.textureoffset) : ZERO
  const condition = flag(a.FakeBroken) ? 0 : Number(a.conditionpercentage ?? 100)
  const attached = !e.parent && !!(e.id ? e.attached : p.previewAttached)
  const active = (attached && p.attachedSprite) || p.sprite
  const relDepth = (sprite) => depth + sprite.depth - active.depth

  function add(
    sprite,
    z,
    x = cx,
    y = cy,
    rot = rotation,
    sx = scale,
    sy = sx,
    flipX = fx,
    flipY = fy,
    rgba = tint,
    origin = sprite.origin
  ) {
    const part = shape(
      sprite,
      x,
      y,
      sprite.src[2] * sx,
      sprite.src[3] * sy,
      rot,
      flipX !== !!sprite.flipX,
      flipY !== !!sprite.flipY,
      rgba,
      z,
      group,
      tie,
      origin
    )
    out.push(part)
    return part
  }

  function tile(sprite, z, rgba, x = cx, y = cy, width = w, height = h) {
    const part = shape(
      sprite,
      x,
      y,
      width,
      height,
      rotation,
      fx !== !!sprite.flipX,
      fy !== !!sprite.flipY,
      rgba,
      z,
      group,
      tie
    )
    part.tile = [scale * texScale[0], scale * texScale[1], ...offset]
    out.push(part)
    return part
  }

  if (p.background) {
    const bg = p.background
    tile(bg, Math.max(bg.depth, depth + 1e-6), bg.color ?? WHITE).layer = 0
    if (flag(a.UseDropShadow)) {
      let [dx, dy] = pair(a.DropShadowOffset)
      if (!dx && !dy) {
        if (w > h) dy = Math.sign(cy) * 10
        else dx = -Math.sign(cx) * 10
      }
      tile(bg, (depth + bg.depth) / 2, [0, 0, 0, 128], cx + dx, cy - dy).layer = 0
    }
  }

  let main = active
  if (condition < 100 && active === p.sprite) {
    for (const broken of p.broken ?? []) {
      if (condition > broken.maxCondition) continue
      if (!broken.fadeIn) {
        main = broken
        break
      }
      const opacity = 1 - condition / broken.maxCondition
      if (!(opacity > 0)) continue
      const fade = tint.map((c) => c * opacity)
      const [dx, dy] = broken.offset || ZERO
      if (tiled) tile(broken, relDepth(broken) - 1e-6, fade, cx + dx * scale, cy + dy * scale)
      else
        add(
          broken,
          relDepth(broken) - 1e-6,
          cx + dx * scale,
          cy + dy * scale,
          rotation,
          scale,
          scale,
          fx,
          fy,
          fade
        )
    }
  }
  const [dx, dy] = main.offset || ZERO
  if (tiled) tile(main, depth, tint, cx + dx * scale, cy + dy * scale)
  else add(main, depth, cx + dx * scale, cy + dy * scale)

  const decorations = p.decorations && visibleDecorations(p, attached)
  if (decorations) {
    // Only the group index follows the game. The unsaved jitter is a stable illustration.
    let sample
    for (const d of decorations) {
      if (d.choice && e.id % d.choice[1] !== d.choice[0]) continue
      if (d.attached != null && d.attached !== attached) continue
      let [ox, oy] = d.offset
      if (d.randomOffset || d.randomScale || d.randomRotation) sample ??= randomSequence((e.id + 1) * 16807)
      if (d.randomOffset) {
        ox += (sample() * 2 - 1) * d.randomOffset[0]
        oy += (sample() * 2 - 1) * d.randomOffset[1]
      }
      const [x, y] = rotate(ox * scale * (fx ? -1 : 1), oy * scale * (fy ? 1 : -1), rotation)
      const size = scale * (d.randomScale ? lerp(...d.randomScale, sample()) : d.scale)
      const turn = d.rotation + (d.randomRotation ? lerp(...d.randomRotation, sample()) : 0)
      const rgba = structure ? tint : multiply(tint, d.color)
      if (!structure && tiled) tile(d, relDepth(d), rgba, cx + x, cy + y)
      else add(d, relDepth(d), cx + x, cy + y, rotation + turn * RAD, size, size, fx, fy, rgba)
    }
  }

  if (p.ladder) {
    const bg = p.ladder
    const width = bg.src[2] * scale
    tile(
      bg,
      depth + 0.05,
      tint,
      cx - Math.trunc(w / 2) * scale + (0.5 - bg.origin[0]) * width,
      cy - bg.origin[1] * bg.src[3] * scale,
      width
    )
  }

  if (p.door?.sprite) {
    const door = component(e, 'Door') || {}
    const { sprite, broken, welded, horizontal } = p.door
    if (welded && +door.Stuck > 0) {
      add(
        welded,
        welded.depth,
        cx,
        cy,
        0,
        scale,
        scale,
        false,
        false,
        tint.map((c) => c * (+door.Stuck / 100))
      )
    }
    const open = doorOpening(e, p.door)
    if (open < 1) {
      const drawDoor = (s, factor = 1) => {
        const [u, v] = s.origin
        const [sx, sy, sw, sh] = s.src
        const width = horizontal ? Math.trunc(sw * (1 - open)) : sw
        const height = horizontal ? sh : Math.trunc(sh * (1 - open))
        if (!width || !height) return
        const ox = horizontal ? Math.trunc(sw * open) : 0
        const oy = horizontal ? 0 : Math.trunc(sh * open)
        const ax = (u * sw) / width,
          ay = (v * sh) / height
        add(
          open ? { ...s, src: [sx + ox, sy + oy, width, height] } : s,
          s.depth,
          horizontal ? left + (fx ? Math.trunc(sw * scale * open) : 0) : cx,
          horizontal ? cy : top + (fy ? Math.trunc(sh * scale * open) : 0),
          0,
          horizontal ? scale : scale * factor,
          horizontal ? scale * factor : scale,
          fx,
          fy,
          tint,
          [fx ? 1 - ax : ax, fy ? 1 - ay : ay]
        )
      }
      if (!broken || condition > 0) drawDoor(sprite)
      if (broken && condition < 100) drawDoor(broken, 1 - condition / 100)
    }
  }

  let turret
  if (p.turret) {
    const t = e.components?.find((c) => c.name.toLowerCase() === 'turret')
    turret = turretPose(e, p)
    const barrelAngle = turret.angle + Math.PI / 2
    // The editor previews an uncharged weapon. Charge offsets apply only while firing.
    const { rail, barrel, charge, spinning: barrels } = p.turret
    if (rail) add(rail, relDepth(rail), turret.x, turret.y, p.turret.railSpin ? 0 : barrelAngle, scale, scale, false, false)
    if (barrel) add(barrel, relDepth(barrel), turret.x, turret.y, barrelAngle, scale, scale, false, false)
    for (const s of charge ?? []) {
      add(s, relDepth(s), turret.x, turret.y, barrelAngle, scale, scale, false, false)
    }
    const radius = Number(t?.loaded?.SpinningBarrelDistance ?? t?.attrs.SpinningBarrelDistance ??
      t?.attrs.spinningbarreldistance ?? p.turret.spinningDistance ?? 0)
    barrels?.forEach((s, index) => {
      const phase = index / barrels.length
      const gray = 128 * Math.abs(((phase + 0.25) % 1) * 2 - 1)
      const distance = smoothStep(Math.abs(2 * phase - 1)) * radius * scale
      const [rx, ry] = rotate(distance, 0, barrelAngle)
      add(
        s,
        relDepth(s) + (phase <= 0.5 ? 0.001 : 0),
        turret.x - rx,
        turret.y - ry,
        barrelAngle,
        scale,
        scale,
        false,
        false,
        tint.map((value, i) => Math.round(lerp(value, i === 3 ? 255 : gray, 0.8)))
      )
    })
  }

  if (p.engine?.sprite) {
    const [px, py] =
      e.ranges?.Engine?.[0]?.PropellerPos ?? pair(component(e, 'Engine')?.PropellerPos, p.engine.pos)
    const [x, y] = rotate(
      px * scale * (flag(a.flippedx ?? a.FlippedX) && !turret ? -1 : 1),
      -py * scale * (flag(a.flippedy ?? a.FlippedY) ? -1 : 1),
      turret ? turret.angle - Math.PI : angle
    )
    const s = p.engine.sprite
    add(s, s.depth, cx + x, cy + y, 0, 1, 1, false, false, WHITE)
  }

  if (p.lights) {
    const sources = []
    const tile = structure ? [w, h, scale * texScale[0], scale * texScale[1], ...offset] : null
    placeLights(sources, e, p, cx, cy, angle, scale, fx, fy, turret, tile)
    for (const source of sources) {
      lights?.push(source)
      const { light, x, y, angle, size } = source
      if (!light.sprite || !light.alphaBlend || condition <= 0) continue
      if (light.powerConsumption > 0 && !(light.voltage > 0)) continue
      const c = [...light.color]
      if (light.alpha != null) c[3] = light.alpha * 255
      if (c[3]) {
        add(light.sprite, depth - 0.0001, x, y, angle, size, size, fx, fy, c)
      }
    }
  }

  const label = e.components?.find((c) => c.name.toLowerCase() === 'itemlabel')
  const text = label?.displayText ?? label?.effective?.text
  if (text) {
    const part = shape(
      null,
      cx,
      cy,
      w,
      h,
      0,
      false,
      false,
      color(label.effective.textcolor, [0, 0, 0, 255]),
      depth - 0.0001,
      group,
      tie
    )
    part.label = label.effective
    part.text = text
    part.scale = scale
    out.push(part)
  }

  if (contentsById && p.containers) {
    p.containers.forEach((container, index) => {
      if (container.hideItems) return
      const slots = e.containers?.[index]?.slots
      if (!slots) return
      const [px, py] = container.itemPos
      const [ix, iy] = container.itemInterval
      const row = container.itemsPerRow
      const tags = p.tags.split(',')
      let drawn = 0
      slots.forEach((slot, slotIndex) => {
        for (const id of slot) {
          const item = contentsById[id]
          if (!item) continue
          const def = prefabs[item.key]
          if (!def?.sprite) continue
          const sprite =
            def.containedSprites?.find(
              (s) => s.ids.includes(p.identifier) || s.tags.some((tag) => tags.includes(tag))
            ) ?? def.sprite
          const i = container.itemsUseInventoryPlacement ? slotIndex : drawn++
          const grid = ix && iy
          const ox = (px + ix * (grid ? i % row : i)) * scale
          const oy = -(py + iy * (grid ? Math.floor(i / row) : i)) * scale
          const [x, y] = rotate((ox - w / 2) * (fx ? -1 : 1), (oy - h / 2) * (fy ? -1 : 1), angle)
          const size = scaleOf(item, def)
          const rot = def.hasBody ? angle - container.itemRotation * RAD * (fx !== fy ? -1 : 1) : 0
          if (lights && !e.hidden && !e.disabled) {
            placeLights(lights, item, def, cx + x, cy + y, rot, size, fx, fy)
          }
          const z =
            container.containedSpriteDepths?.[i] ??
            (container.containedSpriteDepth < 0 ? sprite.depth : container.containedSpriteDepth)
          add(
            sprite,
            depth + (z - p.sprite.depth) / 10000,
            cx + x,
            cy + y,
            rot,
            size,
            size,
            fx,
            fy,
            color(item.attrs?.SpriteColor, def.color)
          )
        }
      })
    })
  }
  return out
}

function drawLabel(ctx, part, time) {
  const a = part.label
  const [left, top, right, bottom] = (a.padding || '0,0,0,0').split(',').map((n) => n * part.scale)
  const width = part.width - left - right
  const height = part.height - top - bottom
  const size = Number(a.textscale ?? 1) * 12
  if (!(width > 0 && height > 0 && size > 0)) return
  const x = part.left + left,
    y = part.top + top
  const value = part.text
  const scrolling = flag(a.scrollable)
  ctx.font = size + 'px "Segoe UI", "Microsoft YaHei UI", sans-serif'
  ctx.textAlign = scrolling ? 'left' : 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'rgb(' + part.tint.slice(0, 3).join(',') + ')'
  ctx.beginPath()
  ctx.rect(x, y, width, height)
  ctx.clip()
  if (scrolling) {
    const speed = Number(a.scrollspeed ?? 20)
    let offset = 0
    if (time != null && speed && Number.isFinite(speed)) {
      if (part.period == null) {
        const length = ctx.measureText(value).width
        const space = ctx.measureText(' ').width
        part.period = length > width && space ? length + Math.ceil(width / space) * space : 0
      }
      if (part.period) {
        part.start ??= time
        offset = mod((time - part.start) * speed + width, part.period) - width
      }
    }
    ctx.fillText(value, x - offset, y + height / 2)
  } else {
    const lines = []
    for (const text of value.split(/\r?\n/)) {
      let line = ''
      for (const c of text) {
        if (line && ctx.measureText(line + c).width > width) {
          lines.push(line)
          line = ''
        }
        line += c
      }
      lines.push(line)
    }
    const cy = y + height / 2
    lines.forEach((line, i) =>
      ctx.fillText(line, x + width / 2, cy + (i - (lines.length - 1) / 2) * size * 1.15)
    )
  }
}

function missing(ctx, w, h) {
  ctx.fillStyle = 'rgba(255,80,0,.22)'
  ctx.fillRect(0, 0, w, h)
  ctx.lineWidth = 2
  ctx.strokeStyle = '#161616'
  ctx.strokeRect(0, 0, w, h)
  ctx.strokeStyle = '#ff5300'
  ctx.setLineDash([5, 5])
  ctx.strokeRect(0, 0, w, h)
  const size = Math.min(w, h, 36)
  ctx.font = 'bold ' + size + 'px sans-serif'
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'center'
  ctx.fillStyle = '#ff5300'
  ctx.fillText('?', w / 2, h / 2)
}

function canvas(width, height) {
  return new OffscreenCanvas(width, height)
}

function mod(n, size) {
  return ((n % size) + size) % size
}

// Keep one byte per source pixel, shared by instances and released with the loaded texture.
function spriteAlpha(entry, sprite) {
  const masks = (entry.masks ??= new WeakMap())
  const cached = masks.get(sprite)
  if (cached) return cached
  const [x, y, w, h] = sprite.src
  const ctx = canvas(w, h).getContext('2d', { willReadFrequently: true })
  ctx.drawImage(entry.image, x, y, w, h, 0, 0, w, h)
  const pixels = ctx.getImageData(0, 0, w, h).data
  const alpha = new Uint8Array(w * h)
  for (let i = 0; i < alpha.length; i++) alpha[i] = pixels[4 * i + 3]
  masks.set(sprite, alpha)
  return alpha
}

function crossesPart(part, images, [x, y, w, h]) {
  const dx = x + w / 2 - part.cx
  const dy = -y + h / 2 - part.cy
  const c = Math.cos(part.angle)
  const s = Math.sin(part.angle)
  const fx = part.flipX ? -1 : 1
  const fy = part.flipY ? -1 : 1
  // Project the marquee onto the sprite axes before touching any texture pixels.
  const u = part.width / 2 + fx * (dx * c + dy * s)
  const v = part.height / 2 + fy * (dy * c - dx * s)
  const du = (w * Math.abs(c) + h * Math.abs(s)) / 2
  const dv = (w * Math.abs(s) + h * Math.abs(c)) / 2
  const left = Math.max(0, u - du)
  const right = Math.min(part.width, u + du)
  const top = Math.max(0, v - dv)
  const bottom = Math.min(part.height, v + dv)
  if (left > right || top > bottom) return false
  const sprite = part.sprite
  const entry = sprite && images.get(sprite.texture)
  if (!entry?.image) return true
  const [, , sw, sh] = sprite.src
  if (!(sw > 0 && sh > 0)) return true
  const [sx, sy, ox, oy] = part.tile ?? [part.width / sw, part.height / sh, 0, 0]
  const alpha = spriteAlpha(entry, sprite)
  const first = Math.max(Math.floor(-oy / sy), Math.ceil((top - oy) / sy) - 1)
  let last = Math.min(Math.ceil((part.height - oy) / sy) - 1, Math.floor((bottom - oy) / sy))
  if (!part.angle) last = Math.min(last, first + sh - 1)
  for (let j = first; j <= last; j++) {
    let lo = left
    let hi = right
    if (part.angle) {
      // Clip each sprite row against both canvas axes, not the rotated bounding box.
      const t = Math.max(top, oy + j * sy)
      const b = Math.min(bottom, oy + (j + 1) * sy)
      const mid = fy * (t + b - part.height) / 2
      if (Math.abs(c) > 1e-10) {
        const center = part.width / 2 + fx * (dx + mid * s) / c
        const radius = (w + (b - t) * Math.abs(s)) / (2 * Math.abs(c))
        lo = Math.max(lo, center - radius)
        hi = Math.min(hi, center + radius)
      }
      if (Math.abs(s) > 1e-10) {
        const center = part.width / 2 + fx * (dy - mid * c) / s
        const radius = (h + (b - t) * Math.abs(c)) / (2 * Math.abs(s))
        lo = Math.max(lo, center - radius)
        hi = Math.min(hi, center + radius)
      }
      if (lo > hi) continue
    }
    const start = Math.max(Math.floor(-ox / sx), Math.ceil((lo - ox) / sx) - 1)
    const end = Math.min(Math.ceil((part.width - ox) / sx) - 1, Math.floor((hi - ox) / sx), start + sw - 1)
    const row = mod(j, sh) * sw
    for (let i = start; i <= end; i++) {
      if (alpha[row + mod(i, sw)] > 8) return true
    }
  }
  return false
}

function crop(image, sprite, tint, divisor) {
  const [x, y, w, h] = sprite.src
  const tile = canvas(Math.ceil(w / divisor), Math.ceil(h / divisor))
  const ctx = tile.getContext('2d', { willReadFrequently: true })
  if (divisor > 1) ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(image, x, y, w, h, 0, 0, tile.width, tile.height)
  const [r, g, b] = tint
  if (r !== 255 || g !== 255 || b !== 255) {
    const pixels = ctx.getImageData(0, 0, tile.width, tile.height)
    const data = pixels.data
    for (let i = 0; i < data.length; i += 4) {
      data[i] *= r / 255
      data[i + 1] *= g / 255
      data[i + 2] *= b / 255
    }
    ctx.putImageData(pixels, 0, 0)
  }
  return tile
}

export class Art {
  constructor(onLoad) {
    this.onLoad = onLoad
    this.images = new Map()
    this.pending = new Set()
    this.failed = new Set()
    this.tiles = new Map()
    this.geometry = new WeakMap()
    this.tilePixels = 0
    this.frame = 0
  }

  clear() {
    this.images.clear()
    this.failed.clear()
    this.pending.clear()
    this.tiles.clear()
    this.geometry = new WeakMap()
    this.tilePixels = 0
  }

  async ready() {
    while (this.pending.size) await Promise.all(this.pending)
  }

  beginFrame() {
    this.frame++
    for (const [key, entry] of this.images) {
      if (entry.image && this.frame - entry.frame > 16) this.images.delete(key)
    }
  }

  image(key, notify = true) {
    const previous = this.images.get(key)
    if (previous) {
      previous.frame = this.frame
      previous.notify ||= notify
      return previous.image
    }
    const entry = { frame: this.frame, notify }
    this.images.set(key, entry)
    const image = new Image()
    const { promise, resolve } = Promise.withResolvers()
    this.pending.add(promise)
    const finish = (loaded) => {
      this.pending.delete(promise)
      resolve()
      if (this.images.get(key) !== entry) return
      if (loaded) entry.image = image
      else this.failed.add(key)
      if (entry.notify && this.onLoad && !this.notifying) {
        this.notifying = true
        requestAnimationFrame(() => {
          this.notifying = false
          this.onLoad()
        })
      }
    }
    image.onload = () => finish(true)
    image.onerror = () => finish(false)
    image.src = key.startsWith('data:image/png;base64,') ? key : '/texture/' + encodeURIComponent(key)
  }

  tile(image, sprite, tint, density) {
    const divisor = density <= 0.125 ? 4 : density <= 0.25 ? 2 : 1
    const key = sprite.texture + ':' + sprite.src + ':' + tint.slice(0, 3) + ':' + divisor
    let tile = this.tiles.get(key)
    if (tile) {
      this.tiles.delete(key)
    } else {
      tile = { image: crop(image, sprite, tint, divisor) }
      this.tilePixels += tile.image.width * tile.image.height
      while (this.tilePixels > 32 * 1024 * 1024 && this.tiles.size) {
        const [first, old] = this.tiles.entries().next().value
        if (old.frame === this.frame && this.frame > 0) break
        this.tilePixels -= old.image.width * old.image.height
        this.tiles.delete(first)
      }
    }
    tile.frame = this.frame
    this.tiles.set(key, tile)
    return tile
  }

  drawPart(ctx, part, zoom = 1, time) {
    const { sprite, tint, angle, flipX, flipY, width, height } = part
    if (!(width > 0 && height > 0 && tint[3] > 0)) return
    const image = sprite && this.image(sprite.texture)
    if (sprite && !image && !this.failed.has(sprite.texture)) return
    ctx.save()
    ctx.globalAlpha *= Math.min(1, tint[3] / 255)
    if (part.label) {
      drawLabel(ctx, part, time)
      ctx.restore()
      return
    }
    ctx.translate(part.cx, part.cy)
    if (angle) ctx.rotate(angle)
    if (flipX || flipY) ctx.scale(flipX ? -1 : 1, flipY ? -1 : 1)
    ctx.translate(-width / 2, -height / 2)
    if (image && sprite.src[2] > 0 && sprite.src[3] > 0) {
      const [x, y, w, h] = sprite.src
      const [sx, sy, ox, oy] = part.tile || []
      const density = zoom * Math.max(sx ?? width / w, sy ?? height / h)
      const repeat = part.tile && (ox || oy || width > w * sx || height > h * sy)
      if (repeat && sx > 0 && sy > 0) {
        const tile = this.tile(image, sprite, tint, density)
        const tx = (sx * w) / tile.image.width,
          ty = (sy * h) / tile.image.height
        ctx.translate(ox, oy)
        ctx.scale(tx, ty)
        ctx.fillStyle = tile.pattern ??= ctx.createPattern(tile.image, 'repeat')
        ctx.fillRect(-ox / tx, -oy / ty, width / tx, height / ty)
      } else {
        const sw = sx ? width / sx : w,
          sh = sy ? height / sy : h
        if (tint[0] === 255 && tint[1] === 255 && tint[2] === 255) {
          ctx.drawImage(image, x, y, sw, sh, 0, 0, width, height)
        } else {
          const tile = this.tile(image, sprite, tint, density).image
          ctx.drawImage(tile, 0, 0, (sw * tile.width) / w, (sh * tile.height) / h, 0, 0, width, height)
        }
      }
    } else {
      missing(ctx, width, height)
    }
    ctx.restore()
  }

  draw(ctx, e, prefab) {
    for (const part of parts(e, prefab).sort(compare)) this.drawPart(ctx, part)
  }

  compose(entities, prefabs, contentsById, wiring, lights) {
    const list = []
    for (const entity of entities) {
      if (entity.kind !== 'Item' && entity.kind !== 'Structure') continue
      const prefab = prefabs[entity.key]
      for (const part of parts(entity, prefab, prefabs, contentsById, lights)) {
        if (!part.tint[3] || !(part.width > 0 && part.height > 0)) continue
        if (wiring) {
          if (part.wire) part.depth = 0.02
          else if (!entity.pins?.length) part.tint = [...part.tint.slice(0, 3), part.tint[3] * 0.15]
        }
        list.push(part)
      }
    }
    return list.sort(compare)
  }

  paint(ctx, list, wireScale, time, regions) {
    this.beginFrame()
    const { a, b, c, d, e, f } = ctx.getTransform()
    const aligned = a > 0 && d > 0 && !b && !c
    for (const part of list) {
      if (part.wire && part.height * (wireScale ?? a) < 1) continue
      if (
        aligned &&
        (part.right * a + e < 0 ||
          part.left * a + e > ctx.canvas.width ||
          part.bottom * d + f < 0 ||
          part.top * d + f > ctx.canvas.height)
      )
        continue
      this.drawPart(ctx, part, a, time)
      if (regions && part.period) {
        const left = Math.floor(part.left * a + e)
        const top = Math.floor(part.top * d + f)
        regions.push([left, top, Math.ceil(part.right * a + e) - left, Math.ceil(part.bottom * d + f) - top])
      }
    }
  }

  drawAll(ctx, entities, prefabs, contentsById) {
    this.paint(ctx, this.compose(entities, prefabs, contentsById))
  }

  icon(ctx, prefab, x, y, w, h, entity) {
    const sprite = prefab?.icon || prefab?.sprite
    if (!sprite || !(sprite.src[2] > 0 && sprite.src[3] > 0)) {
      ctx.save()
      ctx.translate(x, y)
      missing(ctx, w, h)
      ctx.restore()
      return
    }
    if (!prefab.icon && (prefab.door || prefab.turret || prefab.ladder || prefab.decorations || prefab.attachedSprite)) {
      const item = entity || { id: 0, kind: prefab.kind, rect: [0, 0, prefab.width, prefab.height] }
      const list = parts(item, prefab).sort(compare)
      const [left, top, width, height] = boundsOf(list, item.rect)
      const scale = Math.min(w / width, h / height)
      ctx.save()
      ctx.translate(x + w / 2, y + h / 2)
      ctx.scale(scale, scale)
      ctx.translate(-left - width / 2, top - height / 2)
      for (const part of list) this.drawPart(ctx, part, scale)
      ctx.restore()
      return
    }
    const ratio = Math.min(w / sprite.src[2], h / sprite.src[3])
    const tint = (prefab.icon ? prefab.iconColor : prefab.color) || WHITE
    this.drawPart(
      ctx,
      shape(
        sprite,
        x + w / 2,
        y + h / 2,
        sprite.src[2] * ratio,
        sprite.src[3] * ratio,
        0,
        sprite.flipX,
        sprite.flipY,
        tint,
        0,
        0,
        0
      )
    )
  }

  shapes(e, prefab) {
    const cached = this.geometry.get(e)
    if (cached && cached.prefab === prefab) return cached.shapes
    const shapes = parts(e, prefab, null, null, null)
    this.geometry.set(e, { prefab, shapes })
    return shapes
  }

  bounds(e, prefab) {
    return boundsOf(this.shapes(e, prefab), e.rect)
  }

  selectionFrame(e, prefab) {
    const list = this.shapes(e, prefab)
    if (list.length === 1) return list[0]
    const cached = this.geometry.get(e)
    if (cached.frame) return cached.frame
    // Enclose all layers in the body's axes, including off-center and independently rotated parts.
    const angle = rotationOf(e, prefab) * RAD
    let left = Infinity,
      right = -Infinity,
      top = Infinity,
      bottom = -Infinity
    for (const part of list) {
      if (!part.tint[3] || !part.width || !part.height) continue
      const [x, y] = rotate(part.cx, part.cy, -angle)
      const c = Math.abs(Math.cos(part.angle - angle))
      const s = Math.abs(Math.sin(part.angle - angle))
      const dx = (part.width * c + part.height * s) / 2
      const dy = (part.width * s + part.height * c) / 2
      left = Math.min(left, x - dx)
      right = Math.max(right, x + dx)
      top = Math.min(top, y - dy)
      bottom = Math.max(bottom, y + dy)
    }
    if (left === Infinity) return list[0]
    const [cx, cy] = rotate((left + right) / 2, (top + bottom) / 2, angle)
    cached.frame = { cx, cy, width: right - left, height: bottom - top, angle }
    return cached.frame
  }

  inBox(e, prefab, rect, crossing) {
    const [x, y, w, h] = rect
    let visible = false
    for (const part of this.shapes(e, prefab)) {
      if (!(part.tint[3] > 0 && part.width > 0 && part.height > 0)) continue
      visible = true
      if (!crossing) {
        if (part.left < x || part.right > x + w || part.top < -y || part.bottom > h - y) return false
        continue
      }
      if (part.right < x || part.left > x + w || part.bottom < -y || part.top > h - y) continue
      if (crossesPart(part, this.images, rect)) return true
    }
    return visible && !crossing
  }

  hit(e, prefab, x, y, tolerance = 0) {
    for (const part of this.shapes(e, prefab)) {
      if (
        x < part.left - tolerance ||
        x > part.right + tolerance ||
        -y < part.top - tolerance ||
        -y > part.bottom + tolerance ||
        !part.tint[3]
      )
        continue
      const [rx, ry] = rotate(x - part.cx, -y - part.cy, -part.angle)
      const u = part.width / 2 + (part.flipX ? -rx : rx)
      const v = part.height / 2 + (part.flipY ? -ry : ry)
      if (u < -tolerance || v < -tolerance || u > part.width + tolerance || v > part.height + tolerance)
        continue
      const s = part.sprite
      const image = s && this.images.get(s.texture)?.image
      if (part.wire || !image) return true
      const [ax, ay, sw, sh] = s.src
      const [sx, sy, ox, oy] = part.tile ?? [part.width / sw, part.height / sh, 0, 0]
      const tx = Math.floor(mod((Math.max(0, Math.min(u, part.width - 1e-6)) - ox) / sx, sw))
      const ty = Math.floor(mod((Math.max(0, Math.min(v, part.height - 1e-6)) - oy) / sy, sh))
      const ctx = (this.sample ??= canvas(1, 1).getContext('2d', { willReadFrequently: true }))
      ctx.clearRect(0, 0, 1, 1)
      ctx.drawImage(image, ax + tx, ay + ty, 1, 1, 0, 0, 1, 1)
      if (ctx.getImageData(0, 0, 1, 1).data[3] > 8) return true
    }
    return false
  }
}

import { color, shape } from './art.js'
import { shadowGeometry, lightPath } from './light-shadows.js'
import { flickerNoise } from './light-noise.js'

const black = [0, 0, 0, 0]
const radians = Math.PI / 180

function brightness(l, time) {
  if (l.blinkFrequency > 0 && (time * l.blinkFrequency) % 1 > 0.5) return 0
  let value = 1
  if (l.pulseFrequency > 0 && l.pulseAmount > 0)
    value *= 1 - ((Math.sin(2 * Math.PI * time * l.pulseFrequency) + 1) / 2) * l.pulseAmount
  if (l.flicker > 0 && l.flickerSpeed > 0)
    value *= 1 - flickerNoise((time * l.flickerSpeed) % 255) * l.flicker
  return value
}

function parts({ light: l, x, y, angle, fx, fy, size, tile, id }) {
  const {
    sprite,
    texture,
    color: tint,
    textureOffset: [dx, dy],
  } = l
  const item = { id, light: l, x, y, reach: 0 }
  if (sprite && (l.alpha ?? tint[3]) > 0) {
    const rgba = l.alpha != null ? [...tint.slice(0, 3), l.alpha * 255] : tint
    const a = l.rotation * radians
    const w = sprite.src[2],
      h = sprite.src[3]
    const origin = [
      sprite.origin[0] + (dx * Math.cos(a) - dy * Math.sin(a)) / w,
      sprite.origin[1] + (dy * Math.cos(a) + dx * Math.sin(a)) / h,
    ]
    const k = size * l.sourceScale
    const bulb = shape(
      sprite,
      x,
      y,
      tile ? tile[0] : w * k,
      tile ? tile[1] : h * k,
      angle,
      fx !== !!sprite.flipX,
      fy !== !!sprite.flipY,
      rgba,
      0,
      0,
      0,
      tile ? [0.5, 0.5] : origin
    )
    if (tile) bulb.tile = tile.slice(2)
    item.bulb = bulb
  }
  if (texture && tint[3] > 0 && l.range >= 1) {
    const [, , w, h] = texture.src
    const shadows = l.castShadows && !l.drawBehindSubs
    const [sx, sy] = shadows ? (texture.size ?? [1, 1]) : [1, h / w]
    const u = texture.origin[0] + dx / w,
      v = texture.origin[1] + dy / h
    const both = fx && fy
    const origin = shadows ? [both ? 1 - u : u, both ? v : 1 - v] : texture.origin
    const volume = shape(
      texture,
      x,
      y,
      l.range * 2 * sx,
      l.range * 2 * sy,
      angle,
      shadows && both,
      shadows && (fx || fy),
      tint,
      0,
      0,
      0,
      origin
    )
    item.volume = volume
    if (shadows) {
      item.reach = Math.hypot(
        volume.width * Math.max(origin[0], 1 - origin[0]),
        volume.height * Math.max(origin[1], 1 - origin[1])
      )
    }
  }
  return item
}

function surface(previous, w, h) {
  if (previous?.width === w && previous.height === h) return previous
  return new OffscreenCanvas(w, h)
}

function softVolume(g, path, part, view) {
  if (!view.art.image(part.sprite.texture)) return
  const { a: zoom, e: tx, f: ty } = g.getTransform()
  const x = Math.max(0, Math.floor(part.left * zoom + tx))
  const y = Math.max(0, Math.floor(part.top * zoom + ty))
  const w = Math.min(g.canvas.width, Math.ceil(part.right * zoom + tx)) - x
  const h = Math.min(g.canvas.height, Math.ceil(part.bottom * zoom + ty)) - y
  if (w <= 0 || h <= 0) return
  const map = view.lightMap
  map.mask = surface(map.mask, g.canvas.width, g.canvas.height)
  const mask = map.mask.getContext('2d')
  mask.save()
  mask.beginPath()
  mask.rect(x, y, w, h)
  mask.clip()
  mask.clearRect(x, y, w, h)
  mask.setTransform(zoom, 0, 0, -zoom, tx, ty)
  mask.lineJoin = 'round'
  mask.fill(path)
  const steps = Math.min(16, Math.ceil(25 * zoom))
  for (let i = steps; i > 0; i--) {
    mask.globalAlpha = 1 / i
    mask.lineWidth = ((i - 0.5) * 50) / steps
    mask.stroke(path)
  }
  mask.scale(1, -1)
  mask.globalCompositeOperation = 'source-in'
  view.art.drawPart(mask, part, zoom)
  mask.restore()
  g.save()
  g.setTransform(1, 0, 0, 1, 0, 0)
  g.drawImage(map.mask, x, y, w, h, x, y, w, h)
  g.restore()
}

function paintLights(g, group, sources, time, view) {
  const zoom = view.zoom * view.ratio
  g.globalCompositeOperation = 'lighter'
  for (const { light, volume, bulb, x, y, reach, id } of sources) {
    g.globalAlpha = brightness(light, time)
    if (!g.globalAlpha) continue
    if (volume) {
      const path = reach && lightPath(group.geometry, x, -y, reach, id)
      if (path) softVolume(g, path, volume, view)
      else view.art.drawPart(g, volume, zoom)
    }
    if (bulb) view.art.drawPart(g, bulb, zoom)
  }
  g.globalAlpha = 1
}

function hullAmbient(room) {
  const [r, g, b, a] = color(room.attrs.AmbientLight ?? room.attrs.ambientlight, black)
  return { rect: room.rect, fill: `rgb(${(r * a) / 255} ${(g * a) / 255} ${(b * a) / 255})` }
}

export class LightMap {
  rebuild(view, ships) {
    const signature = [view.mode, ...view.hidden].join('/')
    const preview = view.draftScene ?? view.transformed ?? view.preview
    if (this.scene !== view.scene || this.signature !== signature || this.preview !== preview) {
      this.scene = view.scene
      this.signature = signature
      this.preview = preview
      this.geometry = ships.map((ship) => shadowGeometry(ship.entities, view.prefabs, ship.byId))
    }
    this.animated = false
    this.dynamicBackground = false
    const [left, top, width, height] = view.rect
    this.groups = ships.map(({ pos, entities, lights }, index) => {
      const group = {
        pos,
        geometry: this.geometry[index],
        rooms: entities.filter((e) => e.kind === 'Hull').map(hullAmbient),
        background: [],
        foreground: [],
        changing: [],
      }
      const [dx, dy] = pos
      const visible = (part) =>
        part &&
        part.right + dx >= left &&
        part.left + dx <= left + width &&
        part.bottom - dy >= -top &&
        part.top - dy <= height - top
      for (const source of lights) {
        const l = source.light
        if ((l.range < 1 || !l.color[3]) && l.alpha == null) continue
        const item = parts(source)
        if (!visible(item.volume) && !visible(item.bulb)) continue
        const varies =
          l.blinkFrequency > 0 ||
          (l.pulseFrequency > 0 && l.pulseAmount > 0) ||
          (l.flicker > 0 && l.flickerSpeed > 0)
        this.animated ||= varies
        if (l.drawBehindSubs) {
          this.dynamicBackground ||= varies
          group.background.push(item)
        } else (varies ? group.changing : group.foreground).push(item)
      }
      return group
    })
    const { width: w, height: h } = view.canvas
    this.map = surface(this.map, w, h)
    this.fixed = this.animated && !this.dynamicBackground ? surface(this.fixed, w, h) : null
    this.refresh(view)
  }

  refresh(view) {
    if (!this.dynamicBackground) this.paintScene(view, this.fixed || this.map)
  }

  paintScene(view, target) {
    const g = target.getContext('2d')
    g.setTransform(1, 0, 0, 1, 0, 0)
    g.globalCompositeOperation = 'source-over'
    g.fillStyle = 'rgb(3 3 3)'
    g.fillRect(0, 0, target.width, target.height)
    for (const group of this.groups) {
      this.transform(g, group, view)
      paintLights(g, group, group.background, view.lightTime, view)
    }
    g.globalCompositeOperation = 'source-over'
    for (const group of this.groups) {
      this.transform(g, group, view)
      for (const {
        rect: [x, y, w, h],
        fill,
      } of group.rooms) {
        g.fillStyle = fill
        g.fillRect(x, -y, w, h)
      }
    }
    for (const group of this.groups) {
      this.transform(g, group, view)
      paintLights(g, group, group.foreground, view.lightTime, view)
    }
  }

  transform(g, group, view) {
    const [x, y] = view.screen(...group.pos)
    const s = view.zoom * view.ratio
    g.setTransform(s, 0, 0, s, x * view.ratio, y * view.ratio)
  }

  apply(view, output) {
    const g = this.map.getContext('2d')
    if (this.animated) {
      if (this.dynamicBackground) this.paintScene(view, this.map)
      else {
        g.setTransform(1, 0, 0, 1, 0, 0)
        g.globalCompositeOperation = 'source-over'
        g.drawImage(this.fixed, 0, 0)
      }
      for (const group of this.groups) {
        this.transform(g, group, view)
        paintLights(g, group, group.changing, view.lightTime, view)
      }
    }
    if (view.transparent) {
      const { width, height } = this.map
      for (let y = 0; y < height; y += 256) {
        const h = Math.min(height - y, 256)
        const rgb = output.getImageData(0, y, width, h)
        const light = g.getImageData(0, y, width, h).data
        const pixels = rgb.data
        for (let i = 0; i < pixels.length; i += 4) {
          if (!pixels[i + 3]) continue
          pixels[i] *= (2 * light[i]) / 255
          pixels[i + 1] *= (2 * light[i + 1]) / 255
          pixels[i + 2] *= (2 * light[i + 2]) / 255
        }
        output.putImageData(rgb, 0, y)
      }
      return
    }
    output.save()
    output.setTransform(1, 0, 0, 1, 0, 0)
    output.globalCompositeOperation = 'multiply'
    output.drawImage(this.map, 0, 0)
    output.globalCompositeOperation = 'lighter'
    output.drawImage(output.canvas, 0, 0)
    output.restore()
  }
}

import { flag, scaleOf } from './art.js'
import { center, rotate } from './math.js'

const rad = Math.PI / 180

export function wallBox(entity, prefab) {
  const { attrs, rect } = entity
  const [cx, cy] = center(rect)
  const scale = scaleOf(entity, prefab)
  const fx = prefab.canFlipX !== false && flag(attrs.flippedx ?? attrs.FlippedX)
  const fy = prefab.canFlipY !== false && flag(attrs.flippedy ?? attrs.FlippedY)
  const rotation = Number(attrs.Rotation ?? attrs.rotation ?? 0) * rad
  const [ox, oy] = rotate(...(prefab.bodyOffset ?? [0, 0]), -rotation)
  return {
    x: cx + ox * scale * (fx ? -1 : 1),
    y: cy + oy * scale * (fy ? -1 : 1),
    w: prefab.bodyWidth > 0 ? prefab.bodyWidth * scale : rect[2],
    h: prefab.bodyHeight > 0 ? prefab.bodyHeight * scale : rect[3],
    angle: (rotation + (prefab.bodyRotation ?? 0) * rad) * (fx !== fy ? 1 : -1),
    fx,
    fy,
  }
}

import { changeScene } from './client.js'
import { rotationOf } from './art.js'
import { angleAt, angleDelta } from './turret.js'

const rad = Math.PI / 180
const round = (v) => +v.toFixed(5)
export const degrees = (angle) => round(((angle % 360) + 360) % 360) % 360

export function moveTargets(view, ids) {
  const targets = new Set(ids.flatMap((id) => view.byId[id]?.doorIds ?? id))
  return [...targets].map((id) => view.byId[id]).filter(Boolean)
}

export function pivotOf(view, ids) {
  let l = Infinity,
    t = Infinity,
    r = -Infinity,
    b = -Infinity
  for (const e of moveTargets(view, ids)) {
    if (e.wire || e.parent) continue
    let [x, y, w, h] = e.rect
    x += w / 2
    y -= h / 2
    l = Math.min(l, x)
    r = Math.max(r, x)
    t = Math.min(t, y)
    b = Math.max(b, y)
  }
  return Number.isFinite(l) ? [(l + r) / 2, (t + b) / 2] : null
}

function drawConflicts(view, g) {
  const preview = view.transformed
  if (!preview?.overlaps.length) return
  g.save()
  g.lineWidth = 2
  g.strokeStyle = '#ff795b'
  g.fillStyle = '#ff43285c'
  for (const [a, b] of preview.overlaps) {
    const [x, y, w, h] = view.pixels(preview.byId[a].rect)
    const [u, v, s, t] = view.pixels(preview.byId[b].rect)
    const left = Math.max(x, u),
      top = Math.max(y, v)
    const rect = [left, top, Math.min(x + w, u + s) - left, Math.min(y + h, v + t) - top]
    g.fillRect(...rect)
    g.strokeRect(...rect)
  }
  const msg = preview.overlaps.length + ' 处新增舱室重叠'
  g.font = '600 13px "Microsoft YaHei UI",sans-serif'
  const width = g.measureText(msg).width + 24
  g.fillStyle = '#501608ef'
  g.fillRect((view.w - width) / 2, 30, width, 26)
  g.fillStyle = '#ffc4b7'
  g.textAlign = 'center'
  g.textBaseline = 'middle'
  g.fillText(msg, view.w / 2, 43)
  g.restore()
}

export function transformHandle(view, g) {
  drawConflicts(view, g)
  const { rotation, scale } = view.transform
  const ids = [...view.selection]
  const pivot = pivotOf(view, ids)
  if (!pivot) return null
  const origin = view.screen(...pivot)
  const [x, y] = origin
  if (x < 0 || y < 0 || x >= view.w || y >= view.h) return null
  const entity = ids.length === 1 ? view.byId[ids[0]] : null
  const single = rotation && ['Item', 'Structure'].includes(entity?.kind) ? entity : null
  const base = single ? degrees(rotationOf(single, view.prefabs[single.key])) : 0
  const absolute = single && !view.transform.relative
  const drag = view.transformDrag
  const angle = drag?.rotation ?? 0
  const factor = drag?.scale ?? 1
  const final = degrees(base + angle)
  const spaces = [view.w - x - 35, view.h - y - 82, x - 51, y - 51]
  const arm = spaces[0] >= 135 ? 0 : spaces.indexOf(Math.max(...spaces))
  const start = absolute ? base : arm * 90
  const a = (start + angle) * rad
  let length = drag?.handle?.length ?? Math.max(38, Math.min(135, spaces[arm]))
  if (absolute && !drag?.handle) {
    const dx = Math.cos(a)
    const dy = Math.sin(a)
    const horizontal = dx ? (dx < 0 ? spaces[2] : spaces[0]) / Math.abs(dx) : Infinity
    const vertical = dy ? (dy < 0 ? spaces[3] : spaces[1]) / Math.abs(dy) : Infinity
    length = Math.max(24, Math.min(135, horizontal, vertical))
  }
  const pt = [x + Math.cos(a) * length * factor, y + Math.sin(a) * length * factor]
  const mode = absolute ? '绝对旋转' : '相对旋转'
  const title = [rotation ? mode : '', scale ? '缩放' : ''].filter(Boolean).join('和')
  g.save()
  g.lineWidth = 1
  g.strokeStyle = '#ffc930be'
  g.setLineDash([3, 5])
  g.beginPath()
  g.arc(x, y, length, 0, Math.PI * 2)
  g.stroke()
  g.setLineDash([])
  g.beginPath()
  g.moveTo(x, y)
  g.lineTo(...pt)
  g.lineWidth = 4
  g.strokeStyle = '#07191b'
  g.stroke()
  g.lineWidth = 2
  g.strokeStyle = '#ffcb34'
  g.stroke()
  g.beginPath()
  g.arc(x, y, 5.5, 0, Math.PI * 2)
  g.fillStyle = '#07191b'
  g.fill()
  g.stroke()
  g.translate(...pt)
  g.fillStyle = drag || view.activeHandle === 'transform' ? '#76e8c6' : '#ffcb34'
  g.strokeStyle = '#07191b'
  g.lineWidth = 2
  g.fillRect(-8, -8, 16, 16)
  g.strokeRect(-8, -8, 16, 16)
  g.fillStyle = '#07191b'
  g.fillRect(-2, -2, 4, 4)
  const delta = (angle > 0 ? '+' : '') + round(angle) + '°'
  const turn = absolute ? `绝对 ${final}°` : `相对 ${delta}` + (single ? ` → ${final}°` : '')
  const text = [rotation ? turn : '', scale ? '×' + round(factor) : ''].filter(Boolean).join('   ')
  g.font = 'bold 12px Consolas, "Microsoft YaHei UI", monospace'
  g.textAlign = 'left'
  const width = Math.ceil(g.measureText(text).width) + 12
  const bx = Math.max(24 - pt[0], Math.min(view.w - pt[0] - width - 4, -width / 2))
  const by = pt[1] > 68 ? -34 : 15
  g.fillRect(bx, by, width, 20)
  g.textBaseline = 'middle'
  g.fillStyle = '#ffcb34'
  g.fillText(text, bx + 6, by + 10)
  g.restore()
  return { key: 'transform', origin, pt, cursor: 'grab', title, length, angle: 0, snapBase: absolute ? base : 0 }
}

export function adjustSelection(view, handle, point, ev) {
  const { origin, length } = handle
  const [x, y] = origin
  const dist = Math.hypot(point[0] - x, point[1] - y)
  if (dist >= 4) {
    const angle = angleAt(origin, point)
    handle.angle += angleDelta(handle.last, angle)
    handle.last = angle
  }
  const op = { op: 'transform', ids: [...view.selection] }
  if (view.transform.rotation) {
    const { snapBase, angle } = handle
    op.rotation = ev.shiftKey ? round(angle) : round(Math.round((snapBase + angle) / 5) * 5 - snapBase)
  }
  if (view.transform.scale) {
    const k = dist / length
    op.scale = Math.max(0.01, ev.shiftKey ? round(k) : Math.round(k * 10) / 10)
  }
  return op
}

export async function previewSelection(app, drag) {
  if (drag.loading) return
  drag.loading = true
  const { view } = app
  try {
    while (drag.next && view.transformDrag === drag) {
      const op = drag.next
      drag.next = null
      const scene = await changeScene(app.scene, [op])
      if (
        view.transformDrag !== drag ||
        app.scene.revision !== scene.revision ||
        app.scene.session !== scene.session
      )
        return
      const byId = Object.fromEntries(scene.entities.map((e) => [e.id, e]))
      view.transformed = {
        entities: scene.entities,
        byId,
        order: view.order.map((e) => byId[e.id]),
        overlaps: scene.result.newIssues.filter((i) => i.code === 'overlap').map((i) => i.ids),
      }
      app.previewChange()
    }
  } catch (err) {
    if (view.transformDrag === drag) {
      app.resetDrag()
      throw err
    }
  } finally {
    drag.loading = false
  }
}

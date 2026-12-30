import { call, guard } from './client.js'
import { angleAt, angleDelta } from './turret.js'

const rad = Math.PI / 180
const round = (v) => +v.toFixed(5)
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
  const pivot = pivotOf(view, [...view.selection])
  if (!pivot) return null
  const origin = view.screen(...pivot)
  const [x, y] = origin
  if (x < 0 || y < 0 || x >= view.w || y >= view.h) return null
  const spaces = [view.w - x - 35, view.h - y - 82, x - 51, y - 51]
  const arm = spaces[0] >= 135 ? 0 : spaces.indexOf(Math.max(...spaces))
  const length = Math.max(38, Math.min(135, spaces[arm]))
  const drag = view.transformDrag
  const angle = drag?.rotation ?? 0,
    factor = drag?.scale ?? 1
  const a = (arm * Math.PI) / 2 + angle * rad
  const pt = [x + Math.cos(a) * length * factor, y + Math.sin(a) * length * factor]
  const title = [rotation ? '旋转' : '', scale ? '缩放' : ''].filter(Boolean).join('和')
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
  const text = [rotation ? round(angle) + '°' : '', scale ? '×' + round(factor) : '']
    .filter(Boolean)
    .join('   ')
  g.font = 'bold 12px Consolas,monospace'
  const width = Math.ceil(g.measureText(text).width) + 12
  const bx = Math.max(24 - pt[0], Math.min(view.w - pt[0] - width - 4, -width / 2))
  const by = pt[1] > 68 ? -34 : 15
  g.fillRect(bx, by, width, 20)
  g.textBaseline = 'middle'
  g.fillStyle = '#ffcb34'
  g.fillText(text, bx + 6, by + 10)
  g.restore()
  return { key: 'transform', origin, pt, cursor: 'grab', title: title + '选区', length, angle: 0 }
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
  if (view.transform.rotation)
    op.rotation = ev.shiftKey ? round(handle.angle) : Math.round(handle.angle / 5) * 5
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
      const scene = await call('scene', { ...guard(app.scene), operations: [op] })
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
      view.dirty = true
      app.draw()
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

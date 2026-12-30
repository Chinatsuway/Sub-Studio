import { View, bounds } from './view.js'
import { propertyName } from './zh.js'

const yellow = '#ffcc00',
  cyan = '#74edff',
  ink = '#09171d'
const ui = 'Microsoft YaHei UI, sans-serif'
const itemIsSpatial = (target) => target?.kind === 'Hull' || target?.kind === 'Gap'
function line(g, points, color, thick) {
  if (!points?.length) return
  g.beginPath()
  for (const [x, y] of points) g.lineTo(x, y)
  g.strokeStyle = color
  g.lineWidth = thick
  g.lineJoin = 'round'
  g.stroke()
}

function routes(report, view) {
  const edges = new Map(),
    labels = new Set()
  for (const item of report.items || []) {
    const owner = view.host(view.byId[item.id])
    labels.add(owner.id)
    if (report.items.length > 4) continue
    const route = item.powerRoutes?.[0]
    for (const n of route?.devices || []) labels.add(n)
    for (const n of route?.wires || []) edges.set(n, yellow)
    for (const link of item.connections || []) {
      if (link.peer) labels.add(link.peer.id)
      edges.set(link.wire, link.kind === 'power' ? yellow : cyan)
    }
    for (const ep of item.endpoints || []) labels.add(ep.id)
    if (item.kind === 'Wire') edges.set(item.id, item.endpoints?.some((t) => t.power) ? yellow : cyan)
  }
  return { edges, labels: [...labels].filter((n) => view.byId[n]) }
}

async function panel(g, scene, catalog, art, report, x, y, w, h, detail = false) {
  const view = new View(document.createElement('canvas'), art)
  view.bind(scene, catalog)
  view.resize(w, h)
  const { edges, labels } = routes(report, view)
  const selected = report.items || []
  const area = report.rooms?.length === 1 ? report.rooms[0] : null
  const target = selected[0]
  const mapped = target && view.host(view.byId[target.id])
  const inventory = mapped && mapped.id !== target.id
  const layout = !selected.length
  view.mode = layout || itemIsSpatial(target) ? 'rooms' : target?.kind === 'WayPoint' ? 'paths' : 'agent'
  view.annotateIds = layout ? report.rooms.map((r) => r.id) : detail ? [mapped.id] : labels
  for (const id of view.annotateIds) {
    const target = view.byId[id]
    if (target?.layer) view.hidden.delete(target.layer)
  }
  view.rulers = detail
  view.fit(scene.bounds, 0.04, 6)
  if (layout && area) view.fit(area.rect, 0.12, 4)
  if (detail) {
    const frame =
      area && !inventory && area.rect[2] < Math.max(1000, mapped.rect[2] * 8) ? area.rect : mapped.rect
    view.fit([frame[0] - 35, frame[1] + 35, frame[2] + 70, frame[3] + 70], 0.07, 4)
  } else if (selected.length && labels.length) {
    const boxes = labels.map((id) => view.byId[id].rect)
    for (const id of edges.keys()) if (view.byId[id]) boxes.push(view.byId[id].rect)
    if (area) boxes.push(area.rect)
    const box = bounds(boxes)
    if (box[2] < scene.bounds[2] * 0.35 && box[3] < scene.bounds[3] * 0.5) view.fit(scene.bounds, 0.06)
    else view.fit(box, 0.1, 2)
  }
  if (!layout) {
    const draw = view.overlays.bind(view)
    view.overlays = (ctx) => {
      draw(ctx)
      ctx.save()
      if (area) {
        ctx.strokeStyle = cyan
        ctx.lineWidth = 1.5
        ctx.setLineDash([6, 4])
        ctx.strokeRect(...view.pixels(area.rect))
        ctx.setLineDash([])
      }
      if (!detail) {
        for (const [wid, color] of edges) {
          const nodes = view.byId[wid]?.nodes
          if (!nodes?.length) continue
          const path = nodes.map((p) => view.screen(...p))
          line(ctx, path, ink, 6)
          line(ctx, path, color, 3)
          for (const pt of [path[0], path.at(-1)]) {
            ctx.fillStyle = color
            ctx.beginPath()
            ctx.arc(...pt, 4.5, 0, Math.PI * 2)
            ctx.fill()
          }
        }
      }
      for (const item of selected) {
        const e = view.host(view.byId[item.id])
        const r = view.pixels(e.rect)
        ctx.lineWidth = 2
        ctx.strokeStyle = yellow
        ctx.strokeRect(...r)
      }
      ctx.restore()
    }
  }
  await view.finish()
  g.drawImage(view.canvas, x, y)
  return {
    x,
    y,
    w,
    h,
    rect: view.rect,
    zoom: view.zoom,
    labels: view.labels.map((l) => ({ ...l, x: l.x + x, y: l.y + y, point: [l.point[0] + x, l.point[1] + y] })),
  }
}

function stripe(g, x, y, w, h, color) {
  g.fillStyle = color
  g.fillRect(x, y, w, h)
}
function put(g, str, x, y, font, width, color = ink) {
  g.fillStyle = color
  g.font = font
  g.fillText(String(str), x, y, width)
}
export async function surveyImage(scene, catalog, report, art) {
  const canvas = document.createElement('canvas'),
    g = canvas.getContext('2d')
  const w = (canvas.width = 1536),
    h = (canvas.height = 948)
  const panels = []
  const single = report.items?.length === 1
  const item = single ? report.items[0] : null
  stripe(g, 0, 0, w, h, 'white')
  put(
    g,
    `${report.display || report.name}   /   ${itemIsSpatial(item) ? '舱室与通道' : item ? '设备与连接' : report.items?.length ? '对象定位' : '舱室与通道'}`,
    24,
    36,
    `bold 22px ${ui}`,
    600
  )
  put(
    g,
    'R' + report.revision + '   /   ' + (report.scope < 0 ? '主图' : '关联艇 ' + report.scope),
    630,
    35,
    `16px ${ui}`,
    320
  )
  if (single && item.connections?.length) {
    stripe(g, 1018, 20, 23, 15, yellow)
    put(g, '供电路径', 1051, 34, `bold 16px ${ui}`, 150)
    stripe(g, 1186, 20, 23, 15, cyan)
    put(g, '信号接线', 1219, 34, `bold 16px ${ui}`, 150)
  }
  for (let n = 0; n < 10; n++) stripe(g, 1376 + n * 14, 15, 7, 26, ink)
  panels.push(await panel(g, scene, catalog, art, report, 0, 54, w, single ? 483 : h - 54))
  if (single) {
    stripe(g, 0, 537, w, 3, ink)
    panels.push(await panel(g, scene, catalog, art, report, 0, 540, 758, 408, true))
    stripe(g, 758, 540, 3, 408, ink)
    stripe(g, 784, 563, 8, 32, yellow)
    put(g, `#${item.id}  ${item.name}`, 805, 588, `bold 24px ${ui}`, 415)
    put(g, item.room ? `${item.roomName}  #${item.room}` : item.kind, 1240, 587, `bold 17px ${ui}`, 267)
    const location = item.hostRect || item.rect
    put(
      g,
      `${item.identifier || item.kind}   ${item.hostRect ? '容器位置 ' : ''}X ${location[0]}   Y ${location[1]}   ${location[2]} × ${location[3]} px`,
      785,
      626,
      '17px Consolas,monospace',
      710
    )
    const params = item.settings
      ?.filter((c) => c.component !== 'LightComponent' || item.settings.length === 1)
      .flatMap((c) =>
        Object.entries(c.attrs).map(
          ([k, v]) =>
            propertyName(k, c.component) +
            ' ' +
            (/^(true|false)$/i.test(v) ? (v.toLowerCase() === 'true' ? '开' : '关') : v)
        )
      )
      .slice(0, 5)
    let context = params?.join('    ') || item.systems?.join('  /  ') || ''
    if (item.inside)
      context = '位于 ' + item.inside.map((c) => `#${c.id} ${c.name} 第 ${c.slot + 1} 格`).join('  /  ')
    if (item.kind === 'Hull')
      context = `舱内物品 ${item.items.length} 件     相邻通道 ${item.passages.length} 处`
    put(g, context, 785, 657, `15px ${ui}`, 717)
    stripe(g, 785, 674, 721, 2, ink)
    const connections = item.connections || []
    const rows = connections.map((c) => {
      const arrow = c.direction === c.peer?.direction ? '↔' : c.direction === 'input' ? '←' : '→'
      return [
        c.kind === 'power' ? yellow : cyan,
        `#${c.wire}    ${c.pin}   ${arrow}   ${c.peer ? '#' + c.peer.id + ' ' + c.peer.name + '  ' + c.peer.pin : '未连接'}`,
      ]
    })
    if (item.kind === 'Hull')
      for (const p of item.passages)
        rows.push([
          cyan,
          `间隙 #${p.gap}    ${p.room ? '连接舱室 #' + p.room : '通往舱外'}   ${p.doors.length ? '门 #' + p.doors.join('、#') : ''}`,
        ])
    if (item.kind === 'Wire')
      for (const p of item.endpoints) rows.push([p.power ? yellow : cyan, `#${p.id} ${p.pin}`])
    if (!rows.length)
      for (const c of item.inventory || [])
        rows.push([cyan, `容器 ${c.index + 1}   ${c.used} / ${c.capacity} 格已使用`])
    if (!rows.length) rows.push([ink, '中心坐标    ' + item.center.join(', ')])
    rows.slice(0, 5).forEach(([color, caption], i) => {
      stripe(g, 785, 695 + 36 * i, 10, 18, color)
      put(g, caption, 807, 710 + i * 36, `16px ${ui}`, 691)
    })
    const route = item.powerRoutes?.[0]
    if (rows.length <= 3 && item.powerRoutes?.length > 1) {
      put(
        g,
        '其他候选电源   ' +
          item.powerRoutes
            .slice(1, 5)
            .map((p) => '#' + p.source.id + ' ' + p.source.name)
            .join('    '),
        785,
        826,
        `15px ${ui}`,
        717
      )
    }
    const flags = [
      item.hiddenInGame ? '游戏中隐藏' : '',
      item.layerHiddenByDefault ? '默认隐藏层 ' + item.layer : '',
      item.disabled ? '已禁用' : '',
    ].filter(Boolean)
    if (rows.length <= 4 && (flags.length || report.roomCandidates)) {
      const info = flags.length
        ? flags.join('  /  ')
        : report.roomCandidates
            .slice()
            .sort((a, b) => a.rect[0] - b.rect[0])
            .map((r) => r.name + ' #' + r.ids.join(',') + '  X ' + r.rect[0])
            .join('     ')
      put(g, info, 785, 866, `15px ${ui}`, 717)
    }
    const footer = route
      ? `${route.source.name}布线路径   #${route.devices.join('  →  #')}`
      : rows.length > 5
        ? `共 ${rows.length} 条，完整信息见结构化结果`
        : 'X 向右，Y 向上  /  像素坐标'
    stripe(g, 761, 895, 775, 53, ink)
    put(g, footer, 785, 928, `bold 16px ${ui}`, 715, '#fff')
  }
  return {
    width: w,
    height: h,
    panels,
    failed: [...art.failed],
    revision: scene.revision,
    png: canvas.toDataURL().split(',')[1],
  }
}

import { BoxGraph } from './box-graph.js'
import { call } from './client.js'
import { controlEvents, field } from './controls.js'
import { clamp } from './math.js'
import { helpFor } from './property-hints.js'
import { esc, icon, popup } from './ui.js'
import { wireChoices } from './wire-palette.js'

function button(action, glyph, name, text = '') {
  return `<button data-box-action="${action}" aria-label="${name}" title="${name}">${icon(glyph, 16)}${text}</button>`
}

function palette(catalog, graph, local) {
  const { box } = graph
  const placed = graph.nodes.filter((n) => !n.bank).sort((a, b) => a.y - b.y || a.x - b.x)
  const current = box.circuit.locked || (placed.length > 0 && !local.adding)
  const parts = current ? placed.map((n) => n.item) : Object.values(catalog.prefabs)
    .filter((p) => p.kind === 'Item' && p.tags.split(',').includes('circuitboxcomponent'))
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))
  const tabs = box.circuit.locked ? '盒内元件' : `<button data-box-action="existing" aria-pressed="${current}" ${placed.length ? '' : 'disabled'}>盒内</button>
    <button data-box-action="adding" aria-pressed="${!current}">${icon('plus', 14)}添加</button>`
  return `<header>${tabs}<output>${placed.length} / ${box.containers[0]?.capacity ?? 0}</output></header>
    <label class="box-search">${icon('search', 15)}<input type="search" aria-label="搜索元件" placeholder="搜索元件" value="${esc(local.query)}"></label>
    <div class="box-parts scroll">
      ${parts.map((p) => `<button ${current ? `data-locate="${p.id}"` : `data-part="${esc(p.key)}" draggable="true"`} title="${esc(p.name)}">
        <canvas data-pic="${esc(p.key)}"></canvas><span>${esc(p.name)}</span></button>`).join('')}
    </div>`
}

function inspectorTitle(title) {
  return `<header>${button('back', 'chevron-right', '返回元件列表')}<span class="truncate">${esc(title)}</span></header>`
}

function properties(item) {
  const ignore = /^(pickingtime|canbepicked|lockguiframeposition|guiframeoffset|allowingameediting|msg|contained|disconnectedwires|nodes)$/i
  const rows = item.components
    .filter((c) => !/^(holdable|connectionpanel|itemcontainer|wire)$/i.test(c.name))
    .flatMap((c) => Object.entries(c.attrs)
      .filter(([k]) => !ignore.test(k))
      .map(([k, v]) => field(k, c.loaded?.[k] ?? v, item, c.name, c.index)))
  return rows.join('')
}

function noteFields(n) {
  return `<label ${helpFor('Header', 'CircuitBox')}>标题<input maxlength="255" data-note="header" value="${esc(n.header)}"></label>
    <label ${helpFor('Body', 'CircuitBox')}>正文<textarea maxlength="255" rows="4" data-note="body">${esc(n.body)}</textarea></label>
    <label ${helpFor('Color', 'CircuitBox')}>颜色<input type="color" data-note="color" value="${esc(n.color)}"></label>
    <div class="box-size"><label ${helpFor('Width', 'CircuitBox')}>宽度<input data-size="0" type="number" min="128" step="any" value="${n.w}"></label>
    <label ${helpFor('Height', 'CircuitBox')}>高度<input data-size="1" type="number" min="8" step="any" value="${n.h}"></label></div>`
}

function bankFields(n) {
  return n.pins.map((p) => {
    const raw = p.node.item.pins.find((v) => v.name === p.name)
    const title = p.name.replace(/^signal_(?:in|out)(\d+)$/, '信号 $1')
    return `<label ${helpFor('PortLabel', 'CircuitBox')}>${esc(title)}<input maxlength="32" data-rename="${esc(p.name)}" placeholder="${esc(title)}" value="${esc(raw.customLabel)}"></label>`
  }).join('')
}

export function mountCircuit(unit, app, box) {
  const { catalog, view } = app
  const { locked } = box.circuit
  const local = (unit.local.board ??= {
    query: '', wire: app.wireColor || 'wire', scroll: 0, fit: true, adding: !box.circuit.components.length,
  })
  const choices = locked ? [] : wireChoices(catalog)
  if (!locked && !choices.some((w) => w.key === local.wire)) local.wire = choices[0]?.key
  const editor = document.createElement('div')
  editor.className = 'box-editor'
  editor.innerHTML = `<aside></aside><div class="box-main">
    <div class="box-tools">
      ${button('parts', 'cpu', '元件列表')}
      <div class="box-wires scroll" role="toolbar" aria-label="盒内电线">
        ${choices.map((p) => `<button data-spool="${esc(p.key)}" aria-pressed="${p.key === local.wire}" title="${esc(p.name)}" aria-label="${esc(p.name)}" style="--wire:rgb(${p.color.slice(0, 3).join(',')})"><canvas data-pic="${esc(p.key)}"></canvas></button>`).join('')}
      </div>
      ${locked ? '' : button('label', 'pencil', '添加标签', '标签')}
      ${button('lock', locked ? 'lock' : 'lock-open', locked ? '解锁电路盒' : '锁定电路盒', locked ? '解锁' : '')}
    </div>
    <div class="box-viewport">
      <canvas tabindex="0" aria-label="内部电路"></canvas>
      <div class="box-zoom">${button('out', 'minus', '缩小')}<output></output>${button('in', 'plus', '放大')+button('fit', 'focus', '显示全部')}</div>
    </div>
  </div>`
  unit.append(editor)
  const find = (selector) => editor.querySelector(selector)
  const shelf = find('aside'), canvas = find('.box-viewport canvas')
  const graph = new BoxGraph(canvas, box, view.byId, catalog, view.art)
  const state = { wire: local.wire }
  const camera = (local.camera ??= {})
  const stamp = app.scene
  let drag, placing, frame = 0
  const paint = () => {
    if (frame) return
    frame = requestAnimationFrame(() => {
      frame = 0
      if (!canvas.isConnected || !camera.width) return
      graph.paint(camera, state)
      if (view.art.pending.size) view.art.ready().then(paint)
      if (placing && state.cursor) {
        const { x, y } = state.cursor
        view.art.icon(graph.g, catalog.prefabs[placing], x - 26, y - 26, 52, 52)
      }
      find('.box-zoom output').textContent = Math.round(camera.zoom * 100) + '%'
    })
  }
  const fit = () => Object.assign(camera, graph.fit(camera.width, camera.height))
  function resize() {
    const { clientWidth: width, clientHeight: height } = canvas
    if (!width || !height) return
    const ratio = Math.min(devicePixelRatio, 2)
    canvas.width = Math.round(width * ratio)
    canvas.height = Math.round(height * ratio)
    Object.assign(camera, { width, height, ratio })
    if (!camera.zoom || local.fit) fit()
    paint()
  }
  const observer = new ResizeObserver(resize)
  observer.observe(canvas)
  unit.dispose = () => {
    observer.disconnect()
    cancelAnimationFrame(frame)
  }
  editor.classList.toggle('collapsed', local.collapsed ?? unit.clientWidth < 680)
  const enableShelf = (show) => {
    local.collapsed = !show
    editor.classList.toggle('collapsed', !show)
  }
  function parts() {
    shelf.innerHTML = palette(catalog, graph, local)
    const list = find('.box-parts')
    const search = shelf.querySelector('input')
    search.oninput = () => {
      local.query = search.value
      const q = search.value.trim().toLowerCase()
      for (const el of list.children)
        el.hidden = ![el.firstElementChild.dataset.pic, el.textContent].join(' ').toLowerCase().includes(q)
      app.requestIcons()
    }
    search.oninput()
    list.scrollTop = local.scroll
    list.onscroll = () => {
      local.scroll = list.scrollTop
      app.requestIcons()
    }
    list.onpointerover = (ev) => {
      const key = ev.target.closest('[data-locate]')?.dataset.locate
      if (!key) return
      state.hover = graph.nodes.find((n) => n.id === +key)
      paint()
    }
    list.onpointerleave = () => {
      state.hover = null
      paint()
    }
  }
  function show(target) {
    if (local.selected !== target?.key) local.fieldScroll = 0
    state.hover = null
    state.selected = target
    local.selected = target?.key
    placing = state.armed = null
    paint()
    if (!target) return parts()
    enableShelf(true)
    const wire = target.type === 'wire'
    const title = wire ? catalog.prefabs[target.prefab]?.name || '电线'
      : target.type === 'note' ? '标签' : target.bank ? target.title : target.item.name
    const editable = !locked && !target.bank
    shelf.innerHTML = inspectorTitle(title) +
      `<fieldset class="box-fields scroll" ${locked ? 'disabled' : ''}></fieldset>` +
      (editable ? button('remove', wire ? 'unlink' : 'trash-2', wire ? '断开电线' : '删除', wire ? '断开电线' : '删除') : '')
    const fields = find('fieldset')
    fields.onscroll = () => { local.fieldScroll = fields.scrollTop }
    if (wire) {
      fields.innerHTML = [target.a, target.b].map((p) =>
        `<button data-locate="${p.node.key}"><b>${esc(p.node.title)}</b><span>${esc(p.label)}</span></button>`
      ).join(icon('chevron-down', 16))
      fields.disabled = false
    } else if (target.type === 'note') fields.innerHTML = noteFields(target)
    else if (target.bank) fields.innerHTML = bankFields(target)
    else app.run(async () => {
      const { items, revision } = await call('inspect', { id: target.id })
      if (!fields.isConnected || revision !== stamp.revision) return
      fields.innerHTML = properties(items[0])
      fields.scrollTop = local.fieldScroll || 0
    })
    fields.scrollTop = local.fieldScroll || 0
  }
  function cancel() {
    state.armed = placing = null
    canvas.style.cursor = 'grab'
    paint()
  }
  function commit(op, label, selectAfter) {
    if (app.busy || !editor.isConnected) return
    cancel()
    return app.run(async () => {
      const operations = [op.op === 'set' ? op : { op: 'circuit', id: box.id, ...op }]
      let result
      try {
        result = await app.edit(operations, label, { expected: stamp })
      } catch (error) {
        if (editor.isConnected) show(state.selected)
        throw error
      }
      if (selectAfter) {
        const live = document.querySelector(`[data-device-id="${box.id}"] .box-editor`)
        live?.selectBoxNode?.(selectAfter(result.result))
      }
    })
  }
  const nodes = [...graph.nodes, ...graph.notes, ...graph.wires]
  editor.selectBoxNode = (key) => show(nodes.find((n) => n.key === key))
  function remove(n) {
    if (!n || locked || n.bank) return
    if (n.type === 'wire') return commit({ action: 'disconnect', local: n.local }, '断开盒内电线')
    if (n.type === 'note') return commit({ action: 'remove_label', local: n.id }, '删除电路标签')
    return commit({ action: 'remove', component: n.id }, '删除 ' + n.item.name)
  }
  const position = ({ x, y }) => [Math.round(x), Math.round(-y)]
  const add = (key, pt) => commit(
    { action: 'add', identifier: key, position: position(pt) }, '放入 ' + catalog.prefabs[key].name,
    (result) => result.created[0]
  )
  const label = (pt) => commit({ action: 'label', position: position(pt), header: '标签' }, '添加电路标签', () => {
    const added = view.byId[box.id].circuit.notes.find((n) => !graph.notes.some((old) => old.id === n.id))
    return 'label:' + added.id
  })
  const locate = (n) => {
    Object.assign(camera, { x: n.x, y: n.y, zoom: Math.max(camera.zoom, 0.9) })
    local.fit = false
    show(n)
  }
  function zoom(factor, pt = camera) {
    const before = camera.zoom
    const next = clamp(before * factor, 0.06, 2.5)
    camera.x += (pt.x - camera.x) * (1 - before / next)
    camera.y += (pt.y - camera.y) * (1 - before / next)
    camera.zoom = next
    local.fit = false
    paint()
  }
  const point = (ev) => {
    const r = canvas.getBoundingClientRect()
    return {
      x: camera.x + (ev.clientX - r.left - r.width / 2) / camera.zoom,
      y: camera.y + (ev.clientY - r.top - r.height / 2) / camera.zoom,
    }
  }
  function pick(pt) {
    return graph.pick(pt.x, pt.y, camera.zoom)
  }
  function wire(p) {
    if (!state.armed || p === state.armed) {
      state.armed = state.armed ? null : p
      paint()
      return
    }
    const address = (end) => [end.node.id, end.name]
    return commit({ action: 'connect', from: address(state.armed), to: address(p), wire: local.wire }, '连接盒内电线')
  }
  function buttonAction(b) {
    const d = b.dataset
    if (d.part) {
      if (locked) return
      cancel()
      placing = d.part
      canvas.focus({ preventScroll: true })
      if (unit.clientWidth < 680) enableShelf(false)
    } else if (d.spool) {
      local.wire = state.wire = d.spool
      for (const reel of find('.box-wires').children) reel.setAttribute('aria-pressed', String(reel === b))
      paint()
    } else if (d.locate) locate(graph.nodes.find((n) => String(n.key) === d.locate))
    else if (d.boxAction) {
      switch (d.boxAction) {
        case 'existing':
        case 'adding':
          local.adding = d.boxAction === 'adding'
          local.query = ''
          local.scroll = 0
          return show(null)
        case 'back': return show(null)
        case 'parts':
          if (!state.selected) enableShelf(editor.classList.contains('collapsed'))
          else enableShelf(true)
          return show(null)
        case 'remove': return remove(state.selected)
        case 'label': return label(camera)
        case 'lock':
          return commit({ op: 'set', id: box.id, component: 'CircuitBox', attrs: { Locked: !locked } },
            locked ? '解锁电路盒' : '锁定电路盒')
        case 'fit':
          local.fit = true
          fit()
          return paint()
        case 'in': return zoom(1.25)
        case 'out': return zoom(0.8)
      }
    }
  }
  controlEvents(shelf)
  editor.addEventListener('click', (ev) => {
    const b = ev.target.closest('button')
    if (b && !b.disabled) buttonAction(b)
  })
  shelf.addEventListener('change', (ev) => {
    const input = ev.target
    const d = input.dataset, n = state.selected
    if (!n || locked || !input.isConnected) return
    if (d.rename) return commit({ action: 'rename', pin: d.rename, value: input.value }, '修改端口名称')
    if (d.note) return commit({ action: 'label', local: n.id, [d.note]: input.value }, '编辑电路标签')
    if (d.size != null) return commit({
      action: 'label', local: n.id, size: [...shelf.querySelectorAll('[data-size]')].map((i) => i.valueAsNumber),
    }, '调整标签尺寸')
    if (!d.field) return
    if (input.type === 'number' && input.value === '') {
      input.value = input.defaultValue
      return
    }
    const value = d.axis != null
      ? [...input.closest('.numeric-vector').querySelectorAll('input')].map((i) => i.value).join(',')
      : input.type === 'checkbox' ? input.checked : input.value
    commit({ op: 'set', id: n.id, component: d.component, index: +d.index, attrs: { [d.field]: value } }, '修改 ' + n.item.name)
  })
  shelf.addEventListener('dragstart', (ev) => {
    const b = ev.target.closest('[data-part]')
    if (!b || locked) return ev.preventDefault()
    ev.dataTransfer.setData('application/x-substudio', b.dataset.part)
    ev.dataTransfer.effectAllowed = 'copy'
  })
  canvas.ondragover = (ev) => {
    if (!locked && ev.dataTransfer.types.includes('application/x-substudio')) {
      ev.preventDefault()
      ev.dataTransfer.dropEffect = 'copy'
    }
  }
  canvas.ondrop = (ev) => {
    const key = ev.dataTransfer.getData('application/x-substudio')
    if (!key || locked || !catalog.prefabs[key]) return
    ev.preventDefault()
    ev.stopPropagation()
    add(key, point(ev))
  }
  canvas.onwheel = (ev) => {
    ev.preventDefault()
    zoom(Math.exp(-ev.deltaY * 0.0015), point(ev))
  }
  canvas.onpointerdown = (ev) => {
    if (app.busy || ev.button > 1) return
    ev.preventDefault()
    canvas.focus({ preventScroll: true })
    const pt = point(ev), hit = pick(pt)
    if (ev.button === 0) {
      if (placing) return add(placing, pt)
      if (!locked && hit?.type === 'pin') {
        state.cursor = pt
        if (state.armed) return wire(hit)
        wire(hit)
        drag = { port: hit }
      } else if (state.armed) return cancel()
      else if (hit) {
        const n = hit.node || hit
        if (locked || n.type === 'wire') return show(n)
        drag = { n, x: n.x, y: n.y }
      }
    }
    drag ??= { x: camera.x, y: camera.y }
    drag.u = ev.clientX
    drag.v = ev.clientY
    canvas.setPointerCapture(ev.pointerId)
  }
  canvas.onpointermove = (ev) => {
    const pt = point(ev)
    state.cursor = pt
    const found = pick(pt)
    state.hover = found
    canvas.title = found?.type === 'pin' ? found.label : found?.item?.name || ''
    canvas.style.cursor = placing || state.armed ? 'crosshair' : found?.type === 'wire' || found?.type === 'pin'
      ? 'pointer' : drag ? 'grabbing' : 'grab'
    if (drag && !drag.port) {
      const dx = ev.clientX - drag.u, dy = ev.clientY - drag.v
      if (drag.moved || Math.hypot(dx, dy) > 3) {
        drag.moved = true
        if (drag.n) {
          local.fit = false
          drag.n.x = clamp(drag.x + dx / camera.zoom, -4096, 4096)
          drag.n.y = clamp(drag.y + dy / camera.zoom, -4096, 4096)
          graph.update()
        } else {
          local.fit = false
          camera.x = drag.x - dx / camera.zoom
          camera.y = drag.y - dy / camera.zoom
        }
      }
    }
    paint()
  }
  canvas.onpointerup = (ev) => {
    if (!drag) return
    const { port, n, moved } = drag
    drag = null
    if (port) {
      const hit = pick(point(ev))
      if (hit?.type === 'pin' && hit !== port) return wire(hit)
      if (hit !== port) cancel()
    } else if (!moved) show(n)
    else if (n) {
      const op = n.type === 'note' ? { action: 'label', local: n.id } : { action: 'move', component: n.key }
      commit({ ...op, position: position(n) }, '移动电路节点')
    }
  }
  function abort() {
    if (drag?.n) {
      Object.assign(drag.n, { x: drag.x, y: drag.y })
      graph.update()
    }
    drag = null
    cancel()
  }
  canvas.onpointercancel = abort
  canvas.ondblclick = (ev) => {
    const n = pick(point(ev))
    if (n?.type === 'node' || n?.type === 'note') locate(n)
  }
  canvas.onpointerleave = () => {
    state.hover = state.cursor = null
    paint()
  }
  canvas.oncontextmenu = (ev) => {
    ev.preventDefault()
    ev.stopPropagation()
    if (drag || state.armed || placing) return abort()
    const pt = point(ev), hit = pick(pt), n = hit?.node || hit
    const rows = []
    if (n) {
      if (n.type !== 'wire') rows.push(['inspect', 'sliders-horizontal', n.bank ? '端口名称' : n.type === 'note' ? '编辑标签' : '元件参数'])
      if (!locked && !n.bank)
        rows.push(['remove', n.type === 'wire' ? 'unlink' : 'trash-2', n.type === 'wire' ? '断开电线' : '删除'])
      if (n.type === 'wire') rows.push(['from', 'focus', '定位起点'], ['to', 'focus', '定位终点'])
    } else {
      if (!locked) rows.push(['note', 'pencil', '添加标签'])
      rows.push(['fit', 'focus', '显示全部'])
    }
    popup(null, rows, {
      x: ev.clientX, y: ev.clientY, title: n?.title || n?.item?.name,
      command: (cmd) => {
        if (cmd === 'remove') return remove(n)
        if (cmd === 'note') return label(pt)
        if (cmd === 'from' || cmd === 'to') return locate(cmd === 'from' ? n.a.node : n.b.node)
        if (cmd === 'fit') return find('[data-box-action="fit"]').click()
        show(n)
        if (hit?.type === 'pin' && n.bank) {
          const input = [...shelf.querySelectorAll('[data-rename]')].find((i) => i.dataset.rename === hit.name)
          input?.select()
        }
      },
    })
  }
  editor.shortcut = (ev) => {
    const key = ev.key.toLowerCase()
    if (ev.metaKey || ev.ctrlKey) return !!state.selected && ['x', 'v', 'c', 'd', 'a'].includes(key)
    if (key === 'delete' || key === 'backspace') {
      if (!ev.repeat) remove(state.selected)
    } else if (key === 'escape' && (drag || placing || state.armed)) abort()
    else if (key === 'escape' && state.selected) show(null)
    else if (key === 'home') find('[data-box-action="fit"]').click()
    else if (['a', 's', 'w', 'd', 'arrowleft', 'arrowright', 'arrowup', 'arrowdown'].includes(key)) {
      const delta = (ev.shiftKey ? 100 : 40) / camera.zoom
      local.fit = false
      if (key === 'w' || key === 'arrowup') camera.y -= delta
      if (key === 's' || key === 'arrowdown') camera.y += delta
      if (key === 'a' || key === 'arrowleft') camera.x -= delta
      if (key === 'd' || key === 'arrowright') camera.x += delta
      paint()
    } else return false
    return true
  }
  editor.selectBoxNode(local.selected)
  resize()
  Promise.all([view.art.ready(), ...graph.images.map((image) => image.decode().catch(() => null))]).then(paint)
}

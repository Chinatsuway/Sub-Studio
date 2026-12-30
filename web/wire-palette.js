import { $, esc, icon, tipEvent } from './ui.js'
import { wireColor } from './routing.js'

const standard = ['wire', 'blackwire', 'greenwire', 'redwire', 'brownwire', 'bluewire', 'orangewire']

export function wireChoices(catalog) {
  const rank = (p) => {
    const index = standard.indexOf(p.key)
    return index < 0 ? standard.length : index
  }
  return Object.values(catalog.prefabs)
    .filter((p) => p.wire && p.tags.split(',').includes('wire') && p.name && !p.hidden)
    .sort((a, b) => rank(a) - rank(b))
}

function createPalette(app) {
  const panel = document.createElement('div')
  panel.id = 'wire-palette'
  panel.setAttribute('role', 'toolbar')
  panel.setAttribute('aria-label', '线缆')
  panel.setAttribute('aria-orientation', 'vertical')
  panel.innerHTML = `<button data-wire-key="" aria-label="自动配色">${icon('palette', 15)}自动</button>
    <div class="wire-reels"></div>`
  const list = panel.lastElementChild
  list.onscroll = () => {
    tipEvent()
    app.requestIcons()
  }
  panel.onclick = (ev) => {
    const option = ev.target.closest('[data-wire-key]')
    if (!option || option.disabled) return
    const key = option.dataset.wireKey
    app.chooseWire(key === app.wireColor ? '' : key)
  }
  panel.onkeydown = (ev) => {
    if (ev.key === ' ') return ev.stopPropagation()
    if (!['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(ev.key)) return
    ev.stopPropagation()
    ev.preventDefault()
    const options = [...panel.querySelectorAll('button')]
    const index = options.indexOf(ev.target)
    const next = { Home: 0, End: -1, ArrowUp: index - 1, ArrowDown: (index + 1) % options.length }
    options.at(next[ev.key]).focus()
  }
  panel.onpointerover = (ev) => {
    const option = ev.target.closest('[data-wire-key]')
    if (!option || ev.buttons || option.contains(ev.relatedTarget)) return
    const p = app.catalog.prefabs[option.dataset.wireKey]
    tipEvent(
      option,
      p ? `<strong>${esc(p.name)}</strong><code>${esc(p.key)}</code>${esc(p.package)}` : '自动配色'
    )
  }
  panel.onpointerout = (ev) => {
    const option = ev.target.closest('[data-wire-key]')
    if (option && !option.contains(ev.relatedTarget)) tipEvent()
  }
  list.ondragstart = (ev) => {
    const reel = ev.target.closest('[data-wire-key]')
    if (!reel || reel.disabled) return ev.preventDefault()
    tipEvent()
    ev.dataTransfer.setData('application/x-substudio-wire', reel.dataset.wireKey)
    ev.dataTransfer.effectAllowed = 'copy'
    const image = reel.firstElementChild
    ev.dataTransfer.setDragImage(image, image.clientWidth / 2, image.clientHeight / 2)
  }
  $('#stage').append(panel)
  return panel
}

export function updateWirePalette(app) {
  let panel = $('#wire-palette')
  if (
    app.view.analysis?.wires ||
    app.draft ||
    app.view.mode === 'clean' ||
    (app.view.mode !== 'wires' && app.toolName !== 'wire')
  ) {
    if (panel && !panel.hidden) {
      panel.hidden = true
      tipEvent()
    }
    return
  }
  if (!panel) panel = createPalette(app)
  const refresh = panel.catalog !== app.catalog
  if (refresh) {
    panel.catalog = app.catalog
    panel.lastElementChild.innerHTML = wireChoices(app.catalog)
      .map(
        (p, index) => `<button data-wire-key="${esc(p.key)}" aria-label="${esc(p.name)}"
        style="--reel-order:${Math.min(index, 9)};--wire-color:${wireColor(app, p.key)}">
        <canvas data-pic="${esc(p.key)}"></canvas></button>`
      )
      .join('')
  }
  const reveal = panel.hidden || refresh
  panel.hidden = false
  const locked = !!app.connecting?.rewire
  const key = app.connecting?.wire || app.wireColor || ''
  const selected = panel.querySelector('[aria-pressed="true"]')
  for (const option of panel.querySelectorAll('button')) {
    const active = option.dataset.wireKey === key
    option.disabled = locked
    option.draggable = !locked && !!option.dataset.wireKey
    option.setAttribute('aria-pressed', String(active))
    option.tabIndex = active ? 0 : -1
    if (active && key && (reveal || selected !== option)) option.scrollIntoView({ block: 'nearest' })
  }
  panel.firstElementChild.classList.toggle('auto', !locked && !app.wireColor)
  if (reveal) app.requestIcons()
}

import { esc } from './ui.js'
import { componentHelp, propertyHelp } from './zh.js'
import { clamp } from './math.js'

export function helpFor(key, owner) {
  if (!propertyHelp(key, owner)) return ''
  return `data-help-key="${esc(key)}" data-help-owner="${esc(owner)}"`
}

const selector = '[data-help-key], [data-help-component]'
const delay = 1000
export function installPropertyHints() {
  const tip = document.createElement('div')
  tip.id = 'property-help'
  tip.popover = 'manual'
  tip.setAttribute('role', 'tooltip')
  let row,
    timer,
    keyboard = false,
    described
  const watch = new MutationObserver(() => {
    if (row && !row.isConnected) clear()
  })
  function clear() {
    clearTimeout(timer)
    watch.disconnect()
    if (tip.matches(':popover-open')) tip.hidePopover()
    if (described) described.removeAttribute('aria-describedby')
    if (row) row.classList.remove('explained')
    row = described = null
  }
  function place() {
    const rect = row.getBoundingClientRect()
    const { width, height } = tip.getBoundingClientRect()
    const gap = 12
    let x = rect.left - width - gap
    let y = rect.top + (rect.height - height) / 2
    if (x < gap) {
      if (rect.right + gap * 2 + width <= innerWidth) x = rect.right + gap
      else {
        x = clamp(rect.left, gap, innerWidth - width - gap)
        y = rect.bottom + gap * 2 + height <= innerHeight ? rect.bottom + gap : rect.top - height - gap
      }
    }
    tip.style.left = x + 'px'
    tip.style.top = clamp(y, gap, innerHeight - height - gap) + 'px'
  }
  function show(anchor, fromKey) {
    if (
      !anchor.isConnected ||
      !anchor.getClientRects().length ||
      document.hidden ||
      !(fromKey ? anchor.matches(':focus-within') : anchor.matches(':hover'))
    )
      return clear()
    const { helpKey: key, helpOwner: owner, helpComponent: group } = anchor.dataset
    const explanation = group ? componentHelp(group) : propertyHelp(key, owner)
    if (!explanation) return clear()
    tip.textContent = explanation
    if (document.documentElement.hasAttribute('data-agent') && key !== 'Palette') {
      const source = document.createElement('code')
      source.textContent = group || (owner ? owner + '.' + key : key)
      tip.append(source)
    }
    const host = anchor.closest('dialog[open]') || document.body
    if (tip.parentElement !== host) host.append(tip)
    tip.showPopover()
    place()
    anchor.classList.add('explained')
    described = fromKey ? document.activeElement : anchor
    described.setAttribute('aria-describedby', tip.id)
    watch.observe(anchor.closest('dialog,#right-content') || host, { subtree: true, childList: true })
  }
  function begin(anchor, fromKey = false) {
    if (!anchor || row === anchor) return
    clear()
    row = anchor
    timer = setTimeout(() => show(anchor, fromKey), delay)
  }
  document.addEventListener('pointerover', (ev) => {
    if (ev.pointerType === 'touch' || ev.buttons) return
    begin(ev.target.closest(selector))
  })
  document.addEventListener('pointerout', (ev) => {
    if (row && row.contains(ev.target) && !row.contains(ev.relatedTarget)) clear()
  })
  document.addEventListener(
    'keydown',
    (ev) => {
      keyboard = ev.key === 'Tab'
      clear()
    },
    true
  )
  document.addEventListener('focusin', (ev) => {
    if (keyboard) begin(ev.target.closest(selector), true)
    keyboard = false
  })
  document.addEventListener('focusout', clear)
  document.addEventListener(
    'scroll',
    (ev) => {
      const anchor = ev.target.querySelector?.('[data-help-key]:hover,[data-help-component]:hover')
      clear()
      if (anchor && !anchor.matches(':focus-within')) begin(anchor)
    },
    { capture: true, passive: true }
  )
  for (const event of [
    'pointerdown',
    'pointercancel',
    'wheel',
    'dragstart',
    'input',
    'close',
    'visibilitychange',
  ])
    document.addEventListener(event, clear, { capture: true, passive: true })
  window.addEventListener('resize', clear)
  window.addEventListener('blur', clear)
}

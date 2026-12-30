let atlas = {},
  prefabs = {}
const images = new Map()
const cssName = (key) => key.toLowerCase().replace(/[^a-z0-9_-]+/g, '-')

export function componentAttrs(item, kind) {
  const part = item.components.find((c) => c.name.toLowerCase() === kind)
  if (!part) return {}
  return Object.fromEntries(
    [part.defaults, part.attrs, part.loaded]
      .flatMap((values) => Object.entries(values || {}))
      .map(([key, value]) => [key.toLowerCase(), value])
  )
}

export function gameSprite(name, state = 'none') {
  const styles = atlas[name.toLowerCase()]
  return (styles?.[state.toLowerCase()] ?? styles?.none)?.[0] ?? null
}
export function itemSprite(e, name, index = 0) {
  return prefabs[e?.key]?.hud?.[name.toLowerCase()]?.[index] ?? null
}
export function spriteImage(sprite) {
  if (!sprite) return null
  if (!images.has(sprite.url)) {
    const image = new Image()
    image.src = sprite.url
    images.set(sprite.url, image)
  }
  return images.get(sprite.url)
}

export function loadGameUI(catalog) {
  atlas = catalog.guiStyles || {}
  prefabs = catalog.prefabs
  images.clear()
  const css = []
  for (const [key, states] of Object.entries(atlas)) {
    for (const [state, layers] of Object.entries(states)) {
      for (const [i, s] of layers.entries()) {
        const name =
          '--bt-' + cssName(key) + (state === 'none' ? '' : '-' + cssName(state)) + (i ? '-' + i : '')
        css.push(`${name}:url("${s.url}")`)
        if (s.slice.some(Boolean)) css.push(`${name}-slice:${s.slice.join(' ')}`)
      }
    }
  }
  const fonts = {
    regular: 'Barotrauma',
    chinese: 'Barotrauma CJK',
    digital: 'Barotrauma Digital',
    heading: 'Barotrauma Heading',
  }
  const faces = Object.entries(catalog.guiFonts || {})
    .filter(([name]) => fonts[name])
    .map(
      ([key, url]) =>
        `@font-face{font-family:"${fonts[key]}";src:url("${url}");font-style:normal;font-display:swap}`
    )
  const style = document.getElementById('installed-gui') || document.createElement('style')
  style.id = 'installed-gui'
  style.textContent = faces.join('') + `:root{${css.join(';')}}`
  if (!style.isConnected) document.head.append(style)
  document.documentElement.classList.toggle('game-hud', !!gameSprite('ItemUI'))
}

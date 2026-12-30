;(() => {
  const key = 'substudio.theme'
  const root = document.documentElement
  if (new URLSearchParams(location.search).get('agent') === '1') root.dataset.agent = 'true'
  const scheme = document.querySelector('meta[name="color-scheme"]')
  let button

  function apply(theme) {
    const dark = theme === 'dark'
    root.dataset.theme = scheme.content = dark ? 'dark' : 'light'
    if (!button) return
    window.chrome?.webview?.postMessage(dark ? 'theme-dark' : 'theme-light')
    const label = dark ? '浅色模式' : '深色模式'
    button.querySelector('use').setAttribute('href', dark ? '/icons.svg#sun' : '/icons.svg#moon')
    button.querySelector('span').textContent = label
    button.title = '切换到' + label
    button.setAttribute('aria-label', button.title)
  }

  apply(localStorage.getItem(key))
  document.addEventListener('DOMContentLoaded', () => {
    button = document.getElementById('theme-toggle')
    apply(root.dataset.theme)
    button.addEventListener('click', () => {
      const next = root.dataset.theme === 'dark' ? 'light' : 'dark'
      const update = () => {
        apply(next)
        localStorage.setItem(key, next)
      }
      if (
        !root.dataset.agent &&
        document.startViewTransition &&
        !matchMedia('(prefers-reduced-motion: reduce)').matches
      ) {
        document.startViewTransition(update)
      } else update()
    })
  })
  window.addEventListener('storage', (event) => {
    if (event.key === key || event.key === null) apply(event.newValue)
  })
})()

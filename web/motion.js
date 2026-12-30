import { clamp, easeOutQuart, norm, smootherStep } from './math.js'
import { $ } from './ui.js'

const dark = () => document.documentElement.dataset.theme === 'dark'
const dissolve = (t, a, b) => smootherStep(norm(t, a, b))

const cycle = (time) => ((time % 26) + 26) % 26
const assembled = (t) => dissolve(t, 4.6, 9.15) - dissolve(t, 20.9, 25.1)
function scanAt(time) {
  const t = cycle(time)
  const full = assembled(t)
  return (-1.44 + 0.17 * Math.sin((4 * Math.PI * t) / 26)) * (1 - full) - 8.25 * full
}

function cover(time, aspect) {
  const t = cycle(time)
  const full = assembled(t)
  const exploded = dissolve(t, 11.2, 15.8) - dissolve(t, 17.1, 21.48)
  const drift = (2 * Math.PI * t) / 26
  const focusShift = Math.sin(Math.PI * exploded)
  const cut = scanAt(time)
  const distance = 14.5 + exploded * 5.25 - 0.45 * focusShift
  return {
    yaw: 0.644 + 0.068 * Math.sin(drift) - full * 0.166 - exploded * 0.242,
    pitch: 0.338 + Math.sin(drift * 2) * 0.031 - 0.026 * exploded,
    roll: 0.219 + 0.036 * Math.sin(drift) - 0.141 * full - 0.108 * exploded,
    distance,
    focus: distance - 0.78,
    span: Math.max(11.43 + full * 0.87 + 6.56 * exploded, aspect * (6.3 + exploded * 0.78)),
    ox: -0.007 - full * 0.018 + exploded * 0.012,
    oy: -0.022 + 0.012 * Math.sin(drift * 3),
    blur: 9.3 - 7.8 * full + 6 * focusShift,
    phase: time * 0.243,
    time,
    scanAt,
    spin: time * 0.67,
    cut,
    offset: cut + 1.39,
    spread: exploded,
    cloud: 1.055 * (1 - full),
    pages: 1 - full,
    trace: 1 - full,
  }
}

export function installMotion() {
  const loading = $('#loading'),
    studio = $('#studio')
  const stage = $('#boot-stage'),
    film = $('#boot-film'),
    title = $('#boot-title')
  const surface = $('#dock-surface'),
    modal = $('#modal')
  const ctx = film.getContext('2d'),
    phosphor = document.createElement('canvas')
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  let playing = true,
    ready = false,
    documentOpen = null,
    dock = null,
    pending,
    still = null,
    canvas
  let frame = 0,
    deadline = 0,
    exiting = false,
    resizePending = true,
    last = 0,
    elapsed = 0
  let width = 0,
    height = 0
  function position(host) {
    if (canvas && canvas.parentElement !== host) {
      host.append(canvas)
      resizePending = true
    }
    if (still && still.parentElement !== host) host.append(still)
    if (!resizePending) return
    width = host.clientWidth
    height = host.clientHeight
    if (width < 1 || height < 1) return
    dock?.size(width, height)
    if (host === stage) {
      const ratio = Math.min(devicePixelRatio, 2560 / width)
      film.width = phosphor.width = Math.round(width * ratio)
      film.height = phosphor.height = Math.round(height * ratio)
    }
    resizePending = false
  }

  function release() {
    last = elapsed = 0
    dock?.dispose()
    canvas?.remove()
    still?.remove()
    canvas = dock = still = null
    resizePending = true
    cancelAnimationFrame(frame)
    frame = 0
  }

  async function create() {
    if (dock || still) return
    if (pending) return pending
    pending = (async () => {
      try {
        const { createDock } = await import('./dock.js')
        if (!playing && documentOpen) return
        canvas = document.createElement('canvas')
        canvas.setAttribute('aria-hidden', 'true')
        if (
          !canvas
            .getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'high-performance' })
            ?.getExtension('EXT_color_buffer_float')
        )
          throw Error('当前设备不支持三维光照')
        dock = createDock(canvas)
        resizePending = true
        position(playing ? stage : surface)
        if (playing) {
          dock.draw({ ...cover(0, width / height), dark: dark() })
          await dock.present()
        }
      } catch (error) {
        console.warn('无法启用实时三维渲染，改用本地模型渲染图。', error)
        canvas?.remove()
        canvas = dock = null
        still = new Image()
        still.className = 'dock-still'
        still.alt = '木卫二联盟潜艇'
        still.src = 'dugong-section.webp'
      } finally {
        pending = null
      }
    })()
    return pending
  }

  function homeFrame(now) {
    frame = 0
    if (playing || documentOpen || !ready || document.hidden || modal.open) return
    if (!dock && !still) {
      create().then(request)
      return
    }
    position(surface)
    if (still || !width || !height) return
    if (last && now - last < 1000 / 64 && !reduced.matches) {
      request()
      return
    }
    const dt = clamp((now - (last || now)) / 1000, 0, 0.064)
    last = now
    elapsed = reduced.matches ? 0 : elapsed + dt
    dock.draw({ ...cover(elapsed, width / height), dark: dark() })
    if (!reduced.matches) request()
  }
  function request() {
    if (frame || playing || documentOpen || !ready || document.hidden || modal.open) return
    frame = requestAnimationFrame(homeFrame)
  }
  function enterHome() {
    if (reduced.matches) return
    studio.classList.add('home-enter')
    setTimeout(() => studio.classList.remove('home-enter'), 1450)
  }
  function reveal(animate = false) {
    if (playing || !ready || exiting || loading.hidden) return
    exiting = true
    const done = () => {
      loading.hidden = true
      loading.className = ''
      studio.inert = false
      exiting = false
      phosphor.width = phosphor.height = film.width = film.height = 1
      if (documentOpen) {
        release()
        $('#board').focus({ preventScroll: true })
      } else {
        resizePending = true
        request()
      }
    }
    if (!animate || reduced.matches || document.hidden) {
      done()
      return
    }
    loading.classList.add('departure')
    setTimeout(() => {
      if (!documentOpen) {
        enterHome()
        position(surface)
        request()
      }
    }, 230)
    setTimeout(done, 695)
  }
  function stop(animate = false) {
    cancelAnimationFrame(frame)
    frame = 0
    clearTimeout(deadline)
    playing = false
    loading.classList.remove('preparing')
    if (!ready) {
      loading.classList.remove('playing', 'reveal')
      return
    }
    reveal(animate)
  }

  async function run() {
    studio.inert = true
    loading.focus({ preventScroll: true })
    if (reduced.matches) {
      loading.className = ''
      deadline = setTimeout(() => stop(), 750)
      return
    }
    const [{ drawSequence, runningTime }] = await Promise.all([import('./reel.js'), create()])
    if (!playing) return
    loading.classList.remove('preparing')
    const start = performance.now()
    let prev = -1
    function tick(now) {
      if (!playing) return
      if (prev >= 0 && now - prev < 11) {
        frame = requestAnimationFrame(tick)
        return
      }
      prev = now
      const sec = clamp((now - start) / 1000, 0, runningTime)
      position(stage)
      const w = 1440,
        h = (film.height / film.width) * w
      ctx.setTransform(film.width / w, 0, 0, film.width / w, 0, 0)
      const night = dark()
      const params = drawSequence(ctx, w, h, sec, night, phosphor)
      loading.classList.toggle('reveal', !!params)
      loading.style.setProperty('--raster', String(0.036 + 0.964 * (1 - norm(sec, 1.35, 1.81))))
      title.style.setProperty('--reveal', String(easeOutQuart(norm(sec, 5.59, 6.025))))
      title.style.setProperty('--scale', String(1 + 0.126 * (1 - easeOutQuart(norm(sec, 5.62, 6.7)))))
      if (params && dock) {
        const vertical = Math.max(1, width / height / 2.34)
        dock.draw({ ...params, dark: night, span: params.span * vertical })
      }
      if (sec >= runningTime) stop(true)
      else frame = requestAnimationFrame(tick)
    }
    tick(start)
    deadline = setTimeout(() => stop(), runningTime * 1000 + 900)
  }
  window.addEventListener(
    'keydown',
    (ev) => {
      if (!playing && !exiting) return
      if (ev.key === 'Escape' && playing) stop()
      ev.preventDefault()
      ev.stopImmediatePropagation()
    },
    true
  )
  const resized = () => {
    resizePending = true
    request()
  }
  new ResizeObserver(resized).observe(surface)
  new MutationObserver(request).observe(modal, { attributes: true, attributeFilter: ['open'] })
  new MutationObserver(request).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-theme'],
  })
  window.addEventListener('resize', resized)
  document.addEventListener('visibilitychange', request)
  reduced.addEventListener('change', () => {
    if (reduced.matches && playing) stop()
    else request()
  })
  run().catch((error) => {
    console.error('开场动画未能载入', error)
    stop()
  })

  return {
    transition(toEditor) {
      if (playing || reduced.matches || !ready) return
      if (toEditor) {
        const stage = $('#stage')
        const scan = document.createElement('div')
        scan.className = 'stage-scan'
        stage.querySelector('.stage-scan')?.remove()
        stage.append(scan)
        scan.addEventListener('animationend', () => scan.remove(), { once: true })
        for (const [idx, pane] of [$('#left-content'), $('#right-content')].entries()) {
          pane.animate(
            [
              { opacity: 0.35, clipPath: 'inset(0 0 45%)' },
              { opacity: 1, clipPath: 'inset(0)' },
            ],
            { duration: 460, delay: idx * 82, easing: 'cubic-bezier(.15,.85,.3,1)' }
          )
        }
      } else enterHome()
    },
    opened(value) {
      if (value === documentOpen) return
      documentOpen = value
      if (playing) return
      if (value) release()
      else {
        resizePending = true
        request()
      }
    },
    ready() {
      ready = true
      if (!playing) reveal()
    },
    failed() {
      ready = false
      stop()
      loading.classList.add('load-error')
    },
  }
}

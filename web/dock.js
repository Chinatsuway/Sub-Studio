import { sectionField } from './section-field.js'
import * as T from './vendor/three.module.min.js'
import { optics } from './optics.js'
import { buildDugong } from './submersible.js'
import { clamp } from './math.js'

const pi = Math.PI

function studioEnvironment(renderer) {
  const w = 512,
    h = 256
  const data = new Float32Array(w * h * 4)
  for (let j = 0; j < h; j++) {
    const y = j / h
    for (let i = 0; i < w; i++) {
      const x = i / w
      const softbox = (cx, cy, sx, sy, strength) =>
        strength / (1 + Math.pow(Math.abs(x - cx) / sx, 16) + Math.pow(Math.abs(y - cy) / sy, 18))
      let l = 0.16 + 0.47 * Math.max(0, Math.sin((y - 0.48) * pi))
      l += softbox(0.165, 0.745, 0.135, 0.064, 4.1)
      l += softbox(0.878, 0.573, 0.07, 0.018, 3.7)
      l += softbox(0.566, 0.776, 0.12, 0.121, 3.4)
      l += softbox(0.339, 0.46, 0.081, 0.011, 1.35)
      l += softbox(0.614, 0.274, 0.24, 0.024, 0.75)
      const k = (i + j * w) * 4
      data[k] = l * 0.982
      data[k + 1] = l
      data[k + 2] = l * 1.053
      data[k + 3] = 1
    }
  }
  const img = new T.DataTexture(data, w, h, T.RGBAFormat, T.FloatType)
  img.mapping = T.EquirectangularReflectionMapping
  img.needsUpdate = true
  const filter = new T.PMREMGenerator(renderer)
  const env = filter.fromEquirectangular(img)
  img.dispose()
  filter.dispose()
  return env
}

function keyLight(scene) {
  const key = new T.DirectionalLight(0xfff9f3, 2.5)
  key.position.set(-3, 7, 4)
  key.castShadow = true
  key.shadow.mapSize.set(2048, 1536)
  Object.assign(key.shadow.camera, { left: -7.9, right: 7.9, top: 4.7, bottom: -4.7, near: 0.1, far: 22 })
  key.shadow.camera.updateProjectionMatrix()
  key.shadow.bias = -0.00018
  key.shadow.normalBias = 0.012
  key.shadow.radius = 2.1
  const rim = new T.DirectionalLight(0xd0e0ff, 2.2)
  rim.position.set(2, 4, -5)
  const fill = new T.DirectionalLight(0xf1f3ff, 0.78)
  fill.position.set(4, -1, 1)
  scene.add(key, rim, fill)
  return { key, rim, fill }
}

export function createDock(canvas) {
  const renderer = new T.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    powerPreference: 'high-performance',
  })
  renderer.localClippingEnabled = true
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.shadowMap.autoUpdate = false
  const scene = new T.Scene()
  const post = optics(renderer)
  const camera = new T.PerspectiveCamera(30, 1, 0.5, 95)
  const target = new T.Vector3(0, 0.11, 0)
  const env = studioEnvironment(renderer)
  scene.environment = env.texture
  const { key, rim, fill } = keyLight(scene)
  const sub = buildDugong()
  scene.add(sub.root)
  const field = sectionField(scene, sub.root)
  let width = 1,
    height = 1,
    lastSpread = -1,
    prevDark,
    lastCut
  function size(w, h) {
    width = Math.max(Math.round(w), 1)
    height = Math.max(Math.round(h), 1)
    const dpr = clamp(Math.min(devicePixelRatio * 1.24, 2560 / width, 1590 / height), 0.75, 2)
    renderer.setPixelRatio(dpr)
    renderer.setSize(width, height, false)
    post.resize()
    camera.aspect = width / height
  }

  function draw({
    dark = false,
    yaw = 0.665,
    pitch = 0.36,
    roll = 0.16,
    spread = 0,
    spin = 0,
    span = 11.8 + 5.7 * spread,
    distance = 15 + 4.3 * spread,
    ox = -0.035,
    oy = -0.03,
    focus = distance,
    blur = 6,
    showSub = true,
    cut = -10,
    phase = 0,
    time = 0,
    scanAt,
    cloud = 0,
    pages = 0,
    section = true,
    offset = 0,
    fan = 0,
    trace = 0,
  } = {}) {
    if (prevDark !== dark) {
      scene.environmentIntensity = dark ? 0.52 : 0.83
      key.intensity = dark ? 1.81 : 2.5
      rim.intensity = dark ? 2.9 : 2.3
      fill.intensity = dark ? 0.29 : 0.78
      renderer.toneMappingExposure = dark ? 0.92 : 1.09
      prevDark = dark
    }
    const aspect = width / height
    camera.fov = (2 * Math.atan(span / (aspect * distance * 2)) * 180) / pi
    const radius = distance * Math.cos(pitch)
    camera.position.set(radius * Math.sin(yaw), distance * Math.sin(pitch), radius * Math.cos(yaw)).add(target)
    camera.lookAt(target)
    camera.rotateZ(roll)
    camera.setViewOffset(width, height, -ox * width, -oy * height, width, height)
    camera.updateProjectionMatrix()
    field({ dark, phase, showSub, cut, cloud, pages, section, offset, fan, trace, time, scanAt })
    sub.spread(spread, spin)
    if (spread !== lastSpread || lastCut !== cut) {
      lastCut = cut
      renderer.shadowMap.needsUpdate = true
      lastSpread = spread
    }
    post.draw(scene, camera, { focus, blur })
  }
  function dispose() {
    const geometries = new Set(),
      materials = new Set()
    scene.traverse((o) => {
      if (o.geometry) geometries.add(o.geometry)
      if (o.material) materials.add(o.material)
    })
    for (const g of geometries) g.dispose()
    for (const m of materials) {
      m.map?.dispose()
      m.dispose()
    }
    post.dispose()
    key.shadow.dispose()
    env.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
  }
  async function present() {
    const gl = renderer.getContext()
    const fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0)
    gl.flush()
    while (!gl.isContextLost() && gl.clientWaitSync(fence, 0, 0) === gl.TIMEOUT_EXPIRED)
      await new Promise((resolve) => setTimeout(resolve, 12))
    gl.deleteSync(fence)
  }
  return { size, draw, dispose, present }
}

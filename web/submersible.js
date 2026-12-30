import * as T from './vendor/three.module.min.js'
import { mergeGeometries } from './vendor/merge-geometries.js'
import { smoothStep } from './math.js'

const pi = Math.PI,
  tau = pi * 2
const metal = (color, metalness = 0.45, roughness = 0.36, other = {}) =>
  new T.MeshStandardMaterial({ color, metalness, roughness, ...other })

function nameplate() {
  const c = document.createElement('canvas')
  c.width = 2048
  c.height = 320
  const g = c.getContext('2d')
  g.fillStyle = '#f6f6f6'
  g.fillRect(0, 0, c.width, c.height)
  g.fillStyle = '#11151d'
  g.font = 'bold 340px Bahnschrift, "Segoe UI", Arial, sans-serif'
  g.letterSpacing = '9px'
  const name = 'COALITION'
  const bounds = g.measureText(name)
  g.translate(56, 31)
  g.scale(
    (c.width - 112) / (bounds.actualBoundingBoxLeft + bounds.actualBoundingBoxRight),
    (c.height - 62) / (bounds.actualBoundingBoxAscent + bounds.actualBoundingBoxDescent)
  )
  g.fillText(name, bounds.actualBoundingBoxLeft, bounds.actualBoundingBoxAscent)
  const map = new T.CanvasTexture(c)
  map.anisotropy = 8
  map.colorSpace = T.SRGBColorSpace
  return metal('#ffffff', 0.24, 0.41, { map })
}

function manufacture(g) {
  const groups = new Map()
  for (const obj of g.children) {
    if (!obj.isMesh) continue
    obj.updateMatrix()
    let list = groups.get(obj.material)
    if (!list) {
      list = []
      groups.set(obj.material, list)
    }
    list.push(obj)
  }
  for (const [material, objects] of groups) {
    if (objects.length < 2) continue
    const parts = objects.map((o) => {
      const geo = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry
      geo.applyMatrix4(o.matrix)
      g.remove(o)
      return geo
    })
    const merged = mergeGeometries(parts)
    const m = new T.Mesh(merged, material)
    g.add(m)
    for (const geometry of parts) geometry.dispose()
  }
}
function mesh(g, geometry, mat, x = 0, y = 0, z = 0) {
  const obj = new T.Mesh(geometry, mat)
  obj.position.set(x, y, z)
  g.add(obj)
  return obj
}
function box(g, x, y, z, w, h, d, mat) {
  return mesh(g, new T.BoxGeometry(w, h, d), mat, x, y, z)
}
function shaft(g, x, y, z, r, len, mat, axis = 'x', sides = 32, second = r) {
  const obj = mesh(g, new T.CylinderGeometry(second, r, len, sides), mat, x, y, z)
  if (axis === 'x') obj.rotation.z = -pi / 2
  else if (axis === 'z') obj.rotation.x = pi / 2
  return obj
}
function hull(g, profile, material) {
  const points = profile.map(([x, r]) => new T.Vector2(r, x))
  return mesh(g, new T.LatheGeometry(points, 80), material).rotateZ(-pi / 2)
}
function band(g, x, len, r, mat) {
  const b = Math.min(0.019, len * 0.27)
  return hull(
    g,
    [
      [x - len / 2, r - b],
      [x - len / 2 + b, r],
      [x + len / 2 - b, r],
      [x + len / 2, r - b],
    ],
    mat
  )
}
function hoop(g, x, r, t, mat) {
  return mesh(g, new T.TorusGeometry(r, t, 8, 76), mat, x).rotateY(pi / 2)
}
function panel(g, x0, x1, r0, r1, a0, a1, mat) {
  const geo = new T.BufferGeometry(),
    p = [],
    uv = [],
    indices = []
  const count = Math.max(3, Math.ceil((a1 - a0) * 20))
  for (let i = 0; i <= count; i++) {
    const t = i / count,
      a = a0 + t * (a1 - a0)
    const c = Math.cos(a),
      s = Math.sin(a)
    p.push(x0, s * r0, c * r0, x1, s * r1, c * r1)
    uv.push(0, t, 1, t)
    const v = i * 2
    if (i < count) indices.push(v, v + 1, v + 2, v + 2, v + 1, v + 3)
  }
  geo.setAttribute('position', new T.Float32BufferAttribute(p, 3))
  geo.setAttribute('uv', new T.Float32BufferAttribute(uv, 2))
  geo.setIndex(indices)
  geo.computeVertexNormals()
  return mesh(g, geo, mat)
}
function flat(g, outline, z, depth, bevel, mat) {
  const shape = new T.Shape(outline.map(([x, y]) => new T.Vector2(x, y)))
  const geo = new T.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: !!bevel,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments: 3,
    curveSegments: 4,
  })
  return mesh(g, geo, mat, 0, 0, z - depth / 2)
}
function bar(g, from, to, thickness, mat, n = 8) {
  const a = new T.Vector3(...from),
    b = new T.Vector3(...to)
  const length = a.distanceTo(b)
  const obj = mesh(g, new T.CylinderGeometry(thickness, thickness, length, n), mat)
  obj.position.copy(a).lerp(b, 0.5)
  obj.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), b.sub(a).normalize())
  return obj
}
function radialBox(g, x, r, angle, w, h, d, mat) {
  const o = box(g, x, r * Math.sin(angle), r * Math.cos(angle), w, h, d, mat)
  o.rotation.x = -angle
  return o
}
function sideDisk(g, x, y, z, r, depth, mat, segments = 32) {
  return shaft(g, x, y, z, r, depth, mat, 'z', segments)
}

export function buildDugong() {
  const root = new T.Group()
  const ivory = metal('#d5d7db', 0.24, 0.5),
    white = metal('#f6f6f6', 0.24, 0.41)
  const aluminum = metal('#bbc1c8', 0.78, 0.31),
    mid = metal('#a9adb4', 0.77, 0.27)
  const trim = metal('#505762', 0.75, 0.29),
    rubber = metal('#20242a', 0.4, 0.52)
  const black = metal('#11151d', 0.55, 0.29),
    glass = metal('#0b1720', 0.52, 0.13)
  const scarlet = metal('#9f0310', 0.18, 0.38),
    enamel = metal('#af0c19', 0.26, 0.41)
  const lens = metal('#e30817', 0.27, 0.19, { emissive: 0x9c0317, emissiveIntensity: 0.65 })
  const shine = metal('#fefbfa', 0.1, 0.18, { emissive: 0xfafaff, emissiveIntensity: 0.72 })
  const insignia = nameplate()
  const sections = []
  function part(name, dx, dy = 0, dz = 0, roll = 0, delay = 0) {
    const g = new T.Group()
    g.name = name
    root.add(g)
    sections.push({ g, dx, dy, dz, roll, delay })
    return g
  }
  const frames = part('Spine', 0)
  const tail = part('Tail', -2.52, 0, 0, 0.25, 0.09)
  const motor = part('Drive', -1.88, 0, 0, -0.15, 0.06)
  const aft = part('Aft', -1.05, 0, 0, 0.09, 0.12)
  const middle = part('Midship', 0)
  const front = part('Fore', 0.96, 0, 0, -0.12, 0.2)
  const sonar = part('Sonar', 1.84, 0, 0, 0.36, 0.04)
  const bow = part('Bow', 2.53, 0, 0, -0.15, 0.13)
  const sail = part('Airlock', -0.12, 0.85, 0, 0, 0.15)
  const dorsal = part('Dorsal mount', -1.06, 0.48, 0, 0, 0.05)
  const ventral = part('Ventral mount', 0, -0.53, 0, 0, 0.17)
  const rotor = part('Rotor', -2.54, 0, 0, 0, 0.1)

  shaft(frames, 0, 0, 0, 0.37, 8.8, rubber)
  for (const side of [-1, 1]) {
    for (let i = 0; i < 9; i++) {
      const x = side * (1.13 + i * 0.38)
      band(frames, x, 0.15, 0.41, i % 4 === 1 ? scarlet : aluminum)
      hoop(frames, x, 0.421, 0.019, trim)
    }
    for (let i = 0; i < 8; i++) {
      const a = (i * tau) / 8 + pi / 8
      shaft(
        frames,
        side * 2.62,
        0.48 * Math.sin(a),
        0.48 * Math.cos(a),
        0.03,
        3.68,
        i % 3 === 0 ? scarlet : mid,
        'x',
        10
      )
    }
  }

  function bulkhead(g, x, r, side) {
    shaft(g, x, 0, 0, r * 0.963, 0.031, trim)
    shaft(g, x + 0.014 * side, 0, 0, r * 0.87, 0.023, aluminum)
    shaft(g, x + 0.027 * side, 0, 0, r * 0.72, 0.028, rubber)
    shaft(g, x + 0.043 * side, 0, 0, r * 0.48, 0.036, mid)
    hoop(g, x + 0.066 * side, r * 0.5, 0.017, scarlet)
    for (let j = 0; j < 18; j++) {
      const a = (j * tau) / 18
      radialBox(g, x + 0.036 * side, r * 0.785, a, 0.047, r * 0.089, r * 0.183, ivory)
      radialBox(g, x + 0.057 * side, r * 0.603, a, 0.025, r * 0.054, r * 0.168, trim)
    }
  }
  function seam(g, x, r, n = 24) {
    band(g, x, 0.044, r + 0.001, trim)
    hoop(g, x + 0.025, r, 0.008, white)
    for (let n1 = 0; n1 < n; n1++) radialBox(g, x, r + 0.004, (n1 * tau) / n, 0.022, 0.019, 0.012, aluminum)
  }
  function skin(g, lo, hi, r, rows) {
    shaft(g, (lo + hi) / 2, 0, 0, r - 0.017, hi - lo, trim, 'x', 72)
    for (let i = 0; i < rows; i++) {
      const x = lo + ((hi - lo) * i) / rows
      const w = (hi - lo) / rows
      for (let j = 0; j < 8; j++) {
        const a = ((j - 0.5) * pi) / 4
        const mat = j === 0 || j === 4 ? white : (i + j) % 6 === 1 ? ivory : white
        panel(g, x + 0.005, x + w - 0.005, r, r, a + 0.004, a + pi / 4 - 0.004, mat)
      }
      for (const side of [0, pi]) {
        for (const dy of [-0.32, 0.32]) {
          for (let k = 0; k < 5; k++) {
            radialBox(g, x + 0.07 + (k * (w - 0.14)) / 4, r, side + dy, 0.014, 0.014, 0.01, mid)
          }
        }
      }
    }
    bulkhead(g, lo, r, -1)
    bulkhead(g, hi, r, 1)
  }
  skin(middle, -1.36, 1.15, 0.904, 3)
  skin(aft, -2.82, -1.37, 0.903, 2)
  skin(front, 1.16, 3.42, 0.904, 3)
  seam(middle, 1.13, 0.907)
  seam(middle, -1.335, 0.907)
  seam(aft, -2.793, 0.91)
  seam(front, 3.394, 0.914)

  hull(
    motor,
    [
      [-4.54, 0.49],
      [-4.49, 0.568],
      [-4.4, 0.604],
      [-3.91, 0.765],
      [-3.64, 0.814],
      [-2.86, 0.9],
      [-2.82, 0.895],
    ],
    ivory
  )
  bulkhead(motor, -2.844, 0.888, 1)
  bulkhead(motor, -4.48, 0.537, -1)
  band(motor, -3.89, 0.073, 0.784, trim)
  band(motor, -3.805, 0.085, 0.807, aluminum)
  band(motor, -3.705, 0.034, 0.819, trim)
  band(motor, -4.43, 0.115, 0.615, mid)
  seam(motor, -4.49, 0.56, 16)
  for (let i = 0; i < 26; i++) {
    const a = (i * tau) / 26
    const fin = radialBox(motor, -4.15, 0.692, a, 0.415, 0.062, 0.023, mid)
    fin.rotateY(-0.3)
  }
  shaft(tail, -4.69, 0, 0, 0.36, 0.4, black)
  for (let i = 0; i < 8; i++) {
    const a = (tau * i) / 8
    shaft(tail, -4.75, 0.34 * Math.sin(a), 0.34 * Math.cos(a), 0.038, 0.19, aluminum, 'x', 10)
    radialBox(tail, -4.79, 0.545, a, 0.072, 0.041, 0.362, mid)
  }
  hull(
    tail,
    [
      [-5.16, 0.711],
      [-5.155, 0.743],
      [-5.1, 0.762],
      [-4.85, 0.766],
      [-4.76, 0.74],
      [-4.75, 0.712],
      [-4.83, 0.696],
      [-5.14, 0.695],
      [-5.16, 0.711],
    ],
    ivory
  )
  band(tail, -5.119, 0.04, 0.766, aluminum)
  band(tail, -4.8, 0.049, 0.764, trim)
  shaft(rotor, -4.977, 0, 0, 0.17, 0.37, trim, 'x', 36, 0.235)
  shaft(rotor, -5.18, 0, 0, 0.057, 0.12, scarlet, 'x', 24, 0.175)
  for (let i = 0; i < 9; i++) {
    const a = (i * tau) / 9
    const vane = radialBox(rotor, -4.99, 0.403, a, 0.065, 0.19, 0.503, aluminum)
    vane.rotateZ(0.63)
    vane.rotateX(0.16)
  }
  for (const s of [-1, 1]) {
    const fin = flat(
      motor,
      [
        [-4.66, 0.32],
        [-4.61, 0.827],
        [-4.51, 0.85],
        [-4.14, 0.832],
        [-3.76, 0.62],
        [-3.55, 0.443],
      ],
      0,
      0.196,
      0.034,
      ivory
    )
    if (s === -1) fin.rotation.x = pi
    box(motor, -4.478, 0.84 * s, 0, 0.27, 0.042, 0.242, scarlet)
    box(motor, -4.25, 0.682 * s, 0, 0.666, 0.045, 0.31, mid)
  }
  for (const s of [-1, 1]) {
    const blade = flat(
      motor,
      [
        [-4.63, 0.42],
        [-4.8, 1.28],
        [-4.47, 1.31],
        [-3.93, 0.5],
      ],
      0,
      0.09,
      0.034,
      white
    )
    blade.rotation.x = (pi / 2) * s
    box(motor, -4.622, 0, s * 1.29, 0.335, 0.128, 0.071, aluminum)
  }

  hull(
    sonar,
    [
      [3.414, 0.883],
      [3.48, 0.903],
      [3.66, 0.88],
      [4.19, 0.746],
      [4.32, 0.685],
    ],
    white
  )
  bulkhead(sonar, 3.447, 0.895, -1)
  bulkhead(sonar, 4.3, 0.674, 1)
  hull(
    sonar,
    [
      [3.497, 0.906],
      [3.706, 0.878],
      [3.727, 0.87],
    ],
    ivory
  )
  band(sonar, 3.481, 0.061, 0.91, enamel)
  band(sonar, 3.781, 0.029, 0.864, trim)
  band(sonar, 4.238, 0.051, 0.743, aluminum)
  band(sonar, 4.284, 0.036, 0.728, black)
  bulkhead(bow, 4.306, 0.694, -1)
  const cap = [
    [4.293, 0.699],
    [4.354, 0.71],
  ]
  for (let i = 1; i <= 16; i++) {
    const a = ((i / 16) * pi) / 2
    cap.push([4.354 + 0.588 * Math.sin(a), 0.709 * Math.cos(a)])
  }
  hull(bow, cap, ivory)
  band(bow, 4.38, 0.039, 0.718, mid)
  hoop(bow, 4.405, 0.705, 0.012, white)
  shaft(bow, 4.922, 0, 0, 0.226, 0.105, trim)
  shaft(bow, 4.985, 0, 0, 0.194, 0.044, black)
  shaft(bow, 5.012, 0, 0, 0.131, 0.031, glass)
  hoop(bow, 5.018, 0.157, 0.012, scarlet)
  shaft(bow, 5.028, 0, 0, 0.06, 0.009, lens)
  for (let i = 0; i < 18; i++) {
    const a = (i * tau) / 18
    radialBox(bow, 4.45, 0.704, a, 0.026, 0.032, 0.013, mid)
  }

  const casing = [
    [-1.53, 0.726],
    [-1.48, 1.345],
    [-1.39, 1.453],
    [0.354, 1.453],
    [0.63, 1.332],
    [1.06, 0.758],
  ]
  const bridgeDepth = 0.977
  const bridgeBevel = 0.07
  flat(sail, casing, 0, bridgeDepth, bridgeBevel, ivory)
  const roof = [
    [-1.53, 1.366],
    [-1.406, 1.508],
    [0.357, 1.508],
    [0.59, 1.406],
    [0.548, 1.363],
  ]
  flat(sail, roof, 0, 1.032, 0.026, white)
  flat(
    sail,
    [
      [0.339, 1.448],
      [0.55, 1.354],
      [0.914, 0.9],
      [0.783, 0.9],
      [0.383, 1.332],
    ],
    0,
    1.05,
    0.025,
    mid
  )
  for (const s of [-1, 1]) {
    const z = s * 0.575
    const wall = bridgeDepth / 2 + bridgeBevel
    const fitting = (x, y, w, h, projection, material) =>
      box(sail, x, y, s * wall, w, h, projection * 2, material)
    fitting(-0.443, 1.146, 1.739, 0.022, 0.016, aluminum)
    fitting(-0.478, 0.91, 1.91, 0.019, 0.012, trim)
    fitting(-0.7945, 1.205, 0.018, 0.464, 0.029, trim)
    fitting(-1.286, 1.183, 0.035, 0.51, 0.031, scarlet)
    fitting(0.226, 1.173, 0.27, 0.46, 0.037, white)
    for (let j = 0; j < 4; j++) {
      box(sail, 0.2, 1.025 + j * 0.049, z + s * 0.025, 0.183, 0.026, 0.016, trim)
    }
    for (let j = 0; j < 6; j++) {
      const px = -1.081 + j * 0.191
      fitting(px, 1.295, 0.171, 0.144, 0.055, trim)
      box(sail, px, 1.295, z + 0.044 * s, 0.151, 0.118, 0.017, glass)
      box(sail, px, 1.334, z + 0.055 * s, 0.129, 0.008, 0.009, aluminum)
    }
    box(sail, -0.25, 0.831, z, 2.44, 0.065, 0.116, trim)
    box(sail, -0.21, 0.8, z, 2.34, 0.032, 0.165, aluminum)
    fitting(-1.003, 1.062, 0.32, 0.21, 0.033, white)
    for (const px of [-1.13, -0.881])
      for (const y of [0.986, 1.127]) sideDisk(sail, px, y, z + 0.02 * s, 0.014, 0.015, mid, 8)
    bar(sail, [-1.29, 1.62, 0.412 * s], [0.28, 1.62, 0.412 * s], 0.012, trim)
    for (let i = 0; i < 5; i++)
      bar(sail, [-1.29 + i * 0.392, 1.51, 0.412 * s], [-1.29 + i * 0.392, 1.62, 0.412 * s], 0.012, trim)
  }
  for (const [y, r, h, m] of [
    [1.527, 0.35, 0.07, mid],
    [1.581, 0.324, 0.041, black],
    [1.612, 0.377, 0.04, white],
    [1.64, 0.344, 0.03, aluminum],
    [1.66, 0.291, 0.03, rubber],
    [1.68, 0.265, 0.034, ivory],
  ]) {
    shaft(sail, -0.907, y, 0, r, h, m, 'y', 48)
  }
  for (let i = 0; i < 14; i++) {
    const a = (tau * i) / 14
    shaft(sail, -0.907 + 0.31 * Math.cos(a), 1.665, 0.31 * Math.sin(a), 0.014, 0.031, trim, 'y', 8)
  }
  for (const [x, z, h, r] of [
    [-0.4, 0.09, 0.284, 0.038],
    [-0.13, -0.185, 0.159, 0.025],
    [0.106, 0.04, 0.183, 0.037],
  ]) {
    shaft(sail, x, 1.54, z, 0.074, 0.071, mid, 'y')
    shaft(sail, x, 1.54 + h / 2, z, r, h, trim, 'y')
    shaft(sail, x, 1.54 + h, z, r + 0.006, 0.035, scarlet, 'y')
  }
  box(sail, -0.358, 1.837, 0.091, 0.15, 0.055, 0.076, mid)
  box(sail, -0.277, 1.837, 0.091, 0.024, 0.043, 0.062, glass)
  for (let i = 0; i < 8; i++) box(sail, 0.132 + i * 0.022, 1.54, -0.196, 0.012, 0.019, 0.21, trim)

  const [x0, y0] = casing[4]
  const [x1, y1] = casing[5]
  const slope = Math.atan2(x1 - x0, y0 - y1)
  const nx = Math.cos(slope)
  const ny = Math.sin(slope)
  const wx = x0 + (x1 - x0) * 0.35 + bridgeBevel * nx
  const wy = y0 + (y1 - y0) * 0.35 + bridgeBevel * ny
  for (const z of [-0.255, 0.255]) {
    box(sail, wx, wy, z, 0.052, 0.347, 0.417, trim).rotation.z = slope
    box(sail, wx + 0.028 * nx, wy + 0.028 * ny, z, 0.033, 0.282, 0.364, glass).rotation.z = slope
    const x = wx + 0.048 * nx - 0.078 * ny
    const y = wy + 0.048 * ny + 0.078 * nx
    box(sail, x, y, z, 0.016, 0.01, 0.357, aluminum).rotation.z = slope
  }

  function gun(g, x, y, up, a) {
    for (const [h, r, length, m] of [
      [0, 0.244, 0.117, ivory],
      [0.071, 0.213, 0.058, mid],
      [0.12, 0.204, 0.055, black],
      [0.152, 0.167, 0.051, white],
    ]) {
      shaft(g, x, y + up * h, 0, r, length, m, 'y', 32)
    }
    const ay = y + up * 0.242
    const point = (s, z = 0, dx = 0) => [
      x + Math.sin(a) * s + Math.cos(a) * dx,
      ay + up * (Math.cos(a) * s - Math.sin(a) * dx),
      z,
    ]
    for (const side of [-1, 1]) {
      const s = side * 0.077
      box(g, x, ay, s, 0.181, 0.146, 0.052, ivory)
      sideDisk(g, x, ay, s * 1.45, 0.073, 0.029, mid)
      sideDisk(g, x, ay, s * 1.69, 0.043, 0.012, scarlet)
      bar(g, point(0.052, s * 0.61), point(0.355, s * 0.61), 0.038, trim, 12)
      bar(g, point(0.166, s * 0.61), point(0.323, s * 0.61), 0.046, ivory, 16)
      bar(g, point(0.33, s * 0.61), point(0.486, s * 0.61), 0.019, black, 12)
      bar(g, point(0.445, s * 0.61), point(0.494, s * 0.61), 0.027, aluminum, 10)
      bar(g, point(0.063, s, 0.099), point(0.26, s * 0.7, 0.043), 0.012, aluminum)
    }
    bar(g, point(-0.09), point(0.114), 0.084, rubber, 12)
  }
  gun(dorsal, -3.96, 0.769, 1, -0.172)
  gun(ventral, 0.017, -0.922, -1, 0.008)
  for (const [x, y, up] of [
    [1.58, 0.917, 1],
    [-1.97, -0.903, -1],
  ]) {
    shaft(x > 0 ? front : aft, x, y, 0, 0.193, 0.057, trim, 'y')
    shaft(x > 0 ? front : aft, x, y + up * 0.043, 0, 0.157, 0.024, mid, 'y')
    shaft(x > 0 ? front : aft, x, y + up * 0.063, 0, 0.135, 0.027, white, 'y')
  }

  function port(g, x, y, z, sign, r, center) {
    const k = r / 0.12
    sideDisk(g, x, y, z, r, 0.045 * k, trim, 32)
    sideDisk(g, x, y, z + 0.026 * k * sign, r * 0.896, 0.038 * k, aluminum)
    sideDisk(g, x, y, z + 0.05 * k * sign, r * 0.748, 0.027 * k, black)
    sideDisk(g, x, y, z + 0.067 * k * sign, r * 0.64, 0.024 * k, center)
    if (center === glass) {
      const glint = new T.MeshStandardMaterial({ metalness: 0.86, roughness: 0.14, color: '#505961' })
      const rim = mesh(g, new T.SphereGeometry(r * 0.634, 24, 16), glint, x, y, z + 0.069 * k * sign)
      rim.scale.z = 0.36
      for (let j = 0; j < 3; j++)
        box(
          g,
          x - 0.006 * k,
          y + 0.036 * k + j * 0.004 * k,
          z + 0.092 * k * sign,
          0.072 * k,
          0.003 * k,
          0.003 * k,
          aluminum
        )
    }
    for (let j = 0; j < 8; j++) {
      const a = (tau * j) / 8
      sideDisk(
        g,
        x + r * 0.822 * Math.cos(a),
        y + r * 0.822 * Math.sin(a),
        z + 0.05 * k * sign,
        k * 0.006,
        0.007 * k,
        rubber,
        6
      )
    }
  }
  for (const side of [1, -1]) {
    const a = side > 0 ? 0 : pi
    for (const [g, l, r] of [
      [front, 1.185, 3.365],
      [middle, -1.305, 1.08],
      [aft, -2.764, -1.39],
    ]) {
      const railStart = side > 0 ? -0.099 : pi + 0.022
      panel(g, l, r, 0.907, 0.907, railStart, railStart + 0.077, aluminum)
      panel(g, l, r, 0.911, 0.911, railStart + 0.027, railStart + 0.05, trim)
      for (let i = 0; i < 3; i++) {
        const u = (i * (r - l)) / 3 + l
        panel(g, u + 0.029, u + (r - l) / 3 - 0.025, 0.912, 0.912, a - 0.656, a - 0.632, mid)
        panel(g, u + 0.027, u + (r - l) / 3 - 0.023, 0.91, 0.91, a + 0.622, a + 0.633, aluminum)
      }
      for (const y of [-0.71, 0.678]) bar(g, [l, y, 0.563 * side], [r, y, 0.563 * side], 0.012, aluminum)
      for (let x = l + 0.067; x < r; x += 0.242) {
        box(g, x, -0.66, 0.637 * side, 0.018, 0.059, 0.022, aluminum)
        box(g, x, 0.655, 0.638 * side, 0.021, 0.057, 0.024, mid)
      }
    }
    panel(front, 1.95, 2.018, 0.915, 0.915, a - 0.9, a + 0.95, trim)
    panel(front, 2.048, 2.068, 0.915, 0.915, a - 0.9, a + 0.95, aluminum)
    panel(aft, -2.515, -2.31, 0.915, 0.915, a - 1.57, a + 1.57, aluminum)
    panel(aft, -2.625, -2.545, 0.915, 0.915, a - 1.57, a + 1.57, scarlet)
    for (let j = 0; j < 3; j++) port(front, 2.343 + j * 0.31, 0.188, 0.881 * side, side, 0.133, glass)
    port(middle, -0.844, -0.281, 0.877 * side, side, 0.166, white)
    port(front, 1.49, -0.216, 0.882 * side, side, 0.113, glass)
    port(motor, -3.292, 0.06, 0.845 * side, side, 0.14, trim)
    for (let j = 0; j < 8; j++) {
      const x = -2.2 + j * 0.093
      const a1 = a + 0.115,
        a2 = a + 0.473
      panel(aft, x, x + 0.067, 0.911, 0.911, a1, a2, rubber)
      panel(aft, x, x + 0.019, 0.918, 0.918, a1, a2, aluminum)
    }
    const ventStart = side > 0 ? -0.444 : pi + 0.184
    for (let j = 0; j < 17; j++) {
      const x = -0.472 + j * 0.055
      panel(middle, x, x + 0.039, 0.911, 0.911, ventStart, ventStart + 0.26, trim)
    }
    for (let j = 0; j < 6; j++)
      panel(front, 2.407 + j * 0.118, 2.486 + j * 0.118, 0.91, 0.91, a - 0.33, a - 0.21, mid)
    for (const [x, g, r] of [
      [3.946, sonar, 0.806],
      [-3.547, motor, 0.818],
      [-2.68, aft, 0.906],
      [1.783, front, 0.899],
    ]) {
      box(g, x, 0.017, side * r, 0.149, 0.088, 0.063, rubber)
      box(g, x, 0.017, side * (r + 0.034), 0.108, 0.044, 0.028, x > 0 ? shine : lens)
    }
    for (const [lo, hi, g] of [
      [-2.7, -1.68, aft],
      [1.876, 3.268, front],
    ]) {
      for (let j = 0; j < 7; j++) {
        const x = lo + ((hi - lo) * j) / 6
        bar(g, [x, 0.81, 0.393 * side], [x, 0.992, 0.393 * side], 0.011, trim)
      }
      bar(g, [lo, 0.992, 0.393 * side], [hi, 0.992, 0.393 * side], 0.012, mid)
    }
    const skid = part('Skid ' + side, 0, -0.318, 0.16 * side, 0, 0.12)
    for (const x of [-1.225, -0.41, 0.47, 1.01])
      bar(skid, [x, -0.49, 0.539 * side], [x, -0.93, 0.51 * side], 0.042, trim)
    box(skid, -0.08, -0.942, 0.505 * side, 2.615, 0.076, 0.107, mid)
    box(skid, -0.08, -0.981, 0.505 * side, 2.68, 0.032, 0.116, rubber)
    for (const x of [-1.25, 1.095]) box(skid, x, -0.943, 0.506 * side, 0.107, 0.084, 0.112, scarlet)
    for (const x of [3.16, 3.291]) {
      for (const y of [0.188, -0.125, -0.366]) {
        bar(front, [x, y, 0.8 * side], [x, y, 0.975 * side], 0.012, mid)
      }
      bar(front, [x, -0.41, 0.975 * side], [x, 0.24, 0.975 * side], 0.015, ivory)
    }
    for (let j = 0; j < 6; j++) {
      const y = -0.39 + j * 0.12
      bar(front, [3.15, y, 0.974 * side], [3.3, y, 0.974 * side], 0.012, aluminum)
    }
  }
  panel(middle, -0.84, 1.01, 0.913, 0.913, 0.02, 0.38, insignia)
  panel(middle, -1.01, 0.84, 0.913, 0.913, 0.02, 0.38, insignia).rotateY(pi)
  for (const [g, x, angle] of [
    [front, 1.56, 0.258],
    [aft, -2.19, -0.32],
  ]) {
    const symbol = mesh(
      g,
      new T.CircleGeometry(0.094, 3, pi / 2),
      enamel,
      x,
      0.913 * Math.sin(angle),
      0.913 * Math.cos(angle)
    )
    symbol.rotation.x = -angle
  }
  for (let i = 0; i < 10; i++) {
    const x = 2.59 + 0.058 * i
    box(front, x, 0.909, 0, 0.027, 0.033, 0.26, mid)
  }
  for (const x of [-2.17, -1.823, 2.2, 3.232]) {
    const g = x < 0 ? aft : front
    shaft(g, x, 0.9, 0, 0.13, 0.028, aluminum, 'y')
    shaft(g, x, 0.92, 0, 0.096, 0.02, white, 'y')
    box(g, x, 0.936, 0, 0.086, 0.022, 0.012, mid)
  }
  for (const [g, x] of [
    [aft, -1.76],
    [middle, 0.734],
    [front, 1.74],
    [front, 2.26],
  ]) {
    panel(g, x - 0.17, x + 0.17, 0.909, 0.909, -0.55, -0.17, mid)
    panel(g, x - 0.16, x + 0.16, 0.917, 0.917, -0.54, -0.18, ivory)
    panel(g, x - 0.08, x + 0.066, 0.922, 0.922, -0.33, -0.312, trim)
    for (const side of [-1, 1]) {
      for (const angle of [-0.216, -0.51]) {
        radialBox(g, x + side * 0.117, 0.919, angle, 0.019, 0.018, 0.007, trim)
      }
      radialBox(g, x + 0.158, 0.922, -0.36 + side * 0.081, 0.035, 0.063, 0.018, aluminum)
    }
  }
  for (const [g, x] of [
    [middle, -1.22],
    [middle, -1.04],
    [front, 3.364],
    [aft, -2.286],
    [aft, -2.69],
  ]) {
    for (const a of [0.518, 0.313, 0.131, -0.234, -0.456, -0.582]) {
      radialBox(g, x, 0.914, a, 0.016, 0.042, 0.014, mid)
    }
  }
  for (const { g } of sections) {
    manufacture(g)
    g.traverse((o) => {
      if (o.isMesh) {
        o.castShadow = true
        o.receiveShadow = true
      }
    })
  }
  function spread(value, phase = 0) {
    for (const { g, dx, dy, dz, roll, delay } of sections) {
      const k = smoothStep((value - delay) / (1 - delay))
      g.position.set(dx * k, dy * k, dz * k)
      g.rotation.x = roll * k
    }
    rotor.rotation.x += phase
  }
  return { root, spread }
}

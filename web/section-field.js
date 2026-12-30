import * as T from './vendor/three.module.min.js'
import { smoothStep } from './math.js'

const pi = Math.PI,
  tau = pi * 2

function randomSequence() {
  let state = 367
  return () => {
    state = (state * 16807) % 2147483647
    return state / 2147483647
  }
}

const vertex = `
varying vec2 coord;
varying vec3 N;
varying vec3 V;
void main(){
  vec4 point = modelViewMatrix * vec4(position,1.);
  V = -point.xyz;
  N = normalMatrix * normal;
  coord=uv*2.-1.;
  gl_Position=projectionMatrix*point;
}`

const fragment = `
uniform float phase;
uniform float darkness;
uniform float strength;
uniform float index;
varying vec2 coord;
varying vec3 N;
varying vec3 V;
float pen(float d,float px){
 float a=max(.00001,fwidth(d));
 return 1.-smoothstep(0.,a*px,abs(d));
}
void main() {
 vec2 p=coord;
 float r=length(p);
 float a=atan(p.y,p.x);
 float edge=max(abs(p.x),abs(p.y));
 vec3 normal=normalize(N);
 vec3 v=normalize(V);
 float fresnel=pow(clamp(1.-abs(dot(v,normal)),0.,1.),2.);
 vec3 ref=reflect(-v,normal);
 float line=ref.y*.68+ref.x*.19-.35*ref.z+0.07*sin(phase+index);
 float light=pow(.5+.5*cos((line+p.y*.083+p.x*.08)*10.),17.);
 float shade=smoothstep(.03,.24,-line+.25*p.y+.11*p.x);
 float sweep=smoothstep(.15,.17,line)*(1.-smoothstep(.17,.52,line));
 vec3 base=mix(vec3(.85,.9,.96),vec3(.13,.14,.17),darkness);
 float rim=pen(edge-.999,1.65);
 float darkrim=pen(edge-.957,1.);
 float rings=pen(r-.818,1.)+pen(r-.785,1.2)+pen(r-.59,1.6);
 float ticks=step(.684,r)*step(r,.776)*pen(sin(60.*a),.76);
 float center=step(r,.52)*(pen(p.x,.86)+pen(p.y,.86));
 float grid=step(.5,r)*(pen(sin(24.*p.x),.55)+pen(sin(24.*p.y),.55));
 float ink=min(1.,darkrim*.7+rings+.82*ticks+center*.5+grid*.21);
 float k=abs(index)<.2?1.:.32;
 float red=pen(r-.877,1.9)*k+step(r,.044)*k+step(.842,p.x)*step(p.x,.93)*step(abs(p.y),.022);
 float bevel=smoothstep(.97,.974,edge)*(1.-smoothstep(.985,.991,edge));
 float gloss=pow(abs(dot(normalize(vec2(.76,.65)),ref.xy)),4.);
 float alpha=.037+fresnel*.35+light*.53+sweep*.25+rim*.68+shade*.21+bevel*.33;
 vec3 c=mix(base,vec3(.035,.042,.051),shade*.92)+vec3(1.3,1.34,1.4)*(light*1.56+rim*.47+sweep*.56+bevel*gloss);
 c=mix(c,mix(vec3(.042,.042,.046),vec3(.96),darkness),min(1.,ink*.92));
 c=mix(c,vec3(.68,.003,.013),min(1.,red));
 alpha=clamp(alpha+ink*.51+red*.83,0.,.99);
 gl_FragColor=vec4(c,strength*alpha);
}`

function stack(scene) {
  const sheets = []
  const box = new T.BoxGeometry(2, 2, 0.03)
  const outline = new T.EdgesGeometry(box)
  const lens = new T.Group()
  const porcelain = new T.MeshStandardMaterial({ color: 0xd8dce1, roughness: 0.26, metalness: 0.54 })
  const ruby = new T.MeshStandardMaterial({ color: 0xa30011, roughness: 0.24, metalness: 0.48 })
  const glass = new T.MeshStandardMaterial({
    color: 0xdce0e6,
    roughness: 0.19,
    metalness: 0.7,
    transparent: true,
    opacity: 0.47,
  })
  for (const [r, width, material] of [
    [0.74, 0.018, porcelain],
    [0.692, 0.007, porcelain],
    [0.108, 0.012, porcelain],
    [0.064, 0.011, ruby],
  ]) {
    lens.add(new T.Mesh(new T.TorusGeometry(r, width, 8, 96), material))
  }
  const optic = new T.Mesh(new T.SphereGeometry(0.672, 64, 32), glass)
  optic.scale.z = 0.057
  lens.add(optic)
  const hub = new T.Mesh(new T.CylinderGeometry(0.057, 0.057, 0.142, 32), ruby)
  hub.rotation.x = pi / 2
  lens.add(hub)
  for (let i = -8; i <= 8; i++) {
    const root = new T.Group()
    const rank = Math.abs(i)
    if (i === 0) root.add(lens)
    const acrylic = new T.ShaderMaterial({
      vertexShader: vertex,
      fragmentShader: fragment,
      transparent: true,
      uniforms: { phase: { value: 0 }, index: { value: i }, darkness: { value: 0 }, strength: { value: 1 } },
      side: T.DoubleSide,
      forceSinglePass: true,
    })
    const film = new T.Mesh(new T.PlaneGeometry(2, 2), acrylic)
    const frame = new T.Mesh(
      box,
      new T.MeshStandardMaterial({
        color: rank <= 2 ? 0xf5f7fb : rank === 3 || rank === 6 ? 0xe5ebf5 : 0x252932,
        transparent: true,
        opacity: 0.16,
        roughness: 0.16,
        metalness: 0.85,
        depthWrite: false,
      })
    )
    const edges = new T.LineSegments(
      outline,
      new T.LineBasicMaterial({ color: 0x686e80, transparent: true, depthWrite: false })
    )
    frame.scale.z = rank >= 5 ? 2.4 : rank === 3 ? 1.45 : 0.7
    root.add(film, frame, edges)
    scene.add(root)
    sheets.push({ root, film, frame, edges, i, rank })
  }
  return function arrange({ phase, dark, pages, section, offset, fan }) {
    lens.visible = !section && pages === 1
    for (const { root, film, frame, edges, i, rank } of sheets) {
      const center = section ? -1.39 : 0
      const strength =
        pages * (section ? (i === 0 ? 1 : i === -1 ? 0.73 : i === 1 ? 0.68 : i === -2 ? 0.44 : 0) : 1)
      root.visible = strength > 0.003
      if (!root.visible) continue
      const dx = i * (section ? 0.414 : 0.66 + 0.45 * fan)
      root.position.set(
        center + dx + offset,
        section ? 0 : Math.sin(i * 0.41 + phase * 0.7) * fan * 0.98,
        section ? 0 : Math.sin(i * 0.78) * 0.38 * fan
      )
      root.rotation.set(
        section ? 0.1 * i : phase * 0.29 + i * (0.026 + fan * 0.21),
        pi / 2 + (section ? 0 : 0.1 * Math.sin(i * 0.61 + phase)),
        section ? 0 : Math.sin(i * 0.24) * 0.53 * fan
      )
      const scale = section ? 1.34 + 0.14 * i : 1.36 + 0.21 * Math.cos(i * 1.8 + phase * 0.3)
      root.scale.setScalar(scale)
      const u = film.material.uniforms
      u.phase.value = phase
      u.darkness.value = +dark
      u.strength.value = strength
      edges.material.color.set(dark ? 0xced8e0 : 0x4e5663)
      edges.material.opacity = strength * (section ? 0.21 : 0.26)
      const big = rank >= 5
      frame.material.opacity = strength * (section ? 0.044 : big ? 0.81 : rank === 3 ? 0.55 : 0.124)
    }
  }
}

function dustField(scene) {
  const rand = randomSequence()
  const count = 1420
  const metal = new T.MeshStandardMaterial({ roughness: 0.31, metalness: 0.44 })
  const cubes = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), metal, count)
  cubes.instanceMatrix.setUsage(T.DynamicDrawUsage)
  cubes.frustumCulled = false
  const N = 136
  const edge = new T.EdgesGeometry(new T.BoxGeometry(1, 1, 1))
  const raw = edge.getAttribute('position')
  const cloudGeometry = new T.BufferGeometry()
  const lines = new Float32Array(N * raw.count * 3)
  const points = new T.BufferAttribute(lines, 3).setUsage(T.DynamicDrawUsage)
  cloudGeometry.setAttribute('position', points)
  const cages = new T.LineSegments(
    cloudGeometry,
    new T.LineBasicMaterial({ transparent: true, opacity: 0.35, depthWrite: false })
  )
  cages.frustumCulled = false
  scene.add(cubes, cages)
  const obj = new T.Object3D(),
    v = new T.Vector3()
  const data = []
  for (let i = 0; i < count + N; i++) {
    const t = rand(),
      angle = t * 15 + (i % 2) * pi,
      variance = rand() - 0.5
    const spacing = rand(),
      seed = rand()
    const isEdge = i >= count
    const size = isEdge ? 0.12 + 0.44 * rand() ** 2 : 0.017 + 0.21 * rand() ** 5
    const axis = i % 7 ? 1 : 1.1 + rand() * 2.8
    const mass = Math.min(1, size / (isEdge ? 0.56 : 0.227))
    const life = 1.36 + mass * 0.98 + rand() * 1.48
    const drag = 0.08 + mass * 0.52
    const speed = (2.3 + rand() * 1.6) * (1.12 - mass * 0.46)
    const spin = (rand() - 0.5) * (4.8 - 2.2 * mass)
    data.push({ t, angle, variance, spacing, seed, size, axis, life, drag, speed, spin })
    if (!isEdge)
      cubes.setColorAt(
        i,
        new T.Color(seed > 0.83 ? 0xb20011 : seed > 0.7 ? 0x171923 : seed > 0.42 ? 0xb9bdc6 : 0xf7f8fc)
      )
  }
  edge.dispose()
  return function flow({ time, scanAt, section, cloud, dark, cut }) {
    cubes.visible = cages.visible = cloud > 0.001
    if (!cubes.visible) return
    cages.material.color.set(dark ? 0xd4deed : 0x272832)
    cages.material.opacity = (dark ? 0.29 : 0.3) * cloud
    let cursor = 0
    for (let i = 0; i < data.length; i++) {
      const { t, angle, variance, spacing, seed, size, axis, life, drag, speed, spin } = data[i]
      let fade
      if (section) {
        const u = (t + time / life) % 1
        const age = u * life
        const born = time - age
        const launch = scanAt ? scanAt(born) : cut
        const origin = launch + Math.min(0, cut - launch) * (1 - 0.46 * drag)
        const slip = age - drag * (1 - Math.exp(-age / drag))
        const gust = 0.94 + 0.21 * Math.sin(born * 3.6 + angle * 0.47)
        const travel = slip * speed * gust
        const swirl = 2.35 * age + seed * tau + Math.sin(born * 1.72)
        const drift = u * (0.26 + spacing * 0.68)
        const a = angle + seed * 1.78 + age * (0.31 + variance * 1.3)
        const r = 0.901 + variance * 0.12 + u * (0.56 + 2.35 * variance)
        obj.position.set(
          origin + 0.16 - travel + drift * 0.3 * Math.sin(swirl),
          Math.sin(a) * r + drift * Math.sin(swirl) + u * (0.74 + 0.54 * Math.sin(born * 2.1)),
          Math.cos(a) * r + drift * Math.cos(swirl) + (spacing - 0.5) * travel * 0.38
        )
        const roll = spin * slip
        obj.rotation.set(
          variance * 0.23 + roll,
          spacing * 0.21 + roll * seed,
          roll * 0.57 + drift * Math.sin(swirl)
        )
        fade = smoothStep(u / 0.07) * (1 - smoothStep((u - 0.5) / 0.5)) * (0.89 - 0.21 * u)
      } else {
        const age = Math.max(0, time - (1 - t) * 0.41 - 0.24 * spacing)
        const slip = age - drag * (1 - Math.exp(-age / drag))
        const wave = angle + 0.71 + slip * (1.32 + spin * 0.67)
        const r = (1 + variance * 0.86) * (0.91 + 0.4 * seed) + slip * (0.35 + spacing)
        obj.position.set(
          t * 14 - 6.6 - speed * slip + 0.17 * Math.sin(wave),
          Math.sin(wave) * r + Math.sin(t * 6.5 + age) * 1.17 + age * 0.28,
          Math.cos(wave) * r + (spacing - 0.5) * (i >= count ? 4 : 1.1)
        )
        const rate = Math.sin(t * 8) * 0.58 + spacing * 0.18
        obj.rotation.set(
          rate + slip * spin,
          rate * 0.87 + slip * (seed - 0.5) * 4,
          rate * 0.51 + slip * spin * 0.46
        )
        fade = 0.84
      }
      const k = size * cloud * fade
      obj.scale.set(section ? k * axis : k, k, k)
      obj.updateMatrix()
      if (i < count) cubes.setMatrixAt(i, obj.matrix)
      else {
        for (let j = 0; j < raw.count; j++) {
          v.fromBufferAttribute(raw, j).applyMatrix4(obj.matrix)
          v.toArray(lines, cursor)
          cursor += 3
        }
      }
    }
    cubes.instanceMatrix.needsUpdate = true
    points.needsUpdate = true
  }
}

function ribCage(scene) {
  const nodes = []
  const add = (a, b) => {
    nodes.push(...a, ...b)
  }
  const ring = (x, r, a) => [x, Math.sin(a) * r, Math.cos(a) * r]
  const contour = [
    [-5.14, 0.75],
    [-4.76, 0.75],
    [-4.55, 0.49],
    [-4.4, 0.6],
    [-3.87, 0.784],
    [-3.69, 0.81],
    [-2.82, 0.898],
    [-1.38, 0.903],
    [1.146, 0.904],
    [3.42, 0.904],
    [3.73, 0.87],
    [4.32, 0.695],
    [4.7, 0.59],
    [4.88, 0.31],
    [4.95, 0.052],
  ]
  for (let j = 0; j < contour.length; j++) {
    const [x, r] = contour[j]
    for (let n = 0; n < 72; n++) {
      const a = (n * tau) / 72
      add(ring(x, r, a), ring(x, r, a + tau / 72))
      if (j && n % 3 === 0) add(ring(...contour[j - 1], a), ring(x, r, a))
    }
  }
  for (let j = -16; j <= 12; j++) {
    const x = j * 0.16
    for (let n = 0; n < 72; n++) add(ring(x, 0.9, (n * tau) / 72), ring(x, 0.9, ((n + 1) * tau) / 72))
  }
  for (const z of [-0.58, 0.58]) {
    add([-1.46, 0.76, z], [-1.46, 1.462, z])
    add([-1.46, 1.462, z], [0.365, 1.462, z])
    add([0.365, 1.462, z], [0.936, 0.793, z])
    add([-1.46, 1.462, z], [-1.46, 1.462, -z])
  }
  const geo = new T.BufferGeometry()
  geo.setAttribute('position', new T.Float32BufferAttribute(nodes, 3))
  const clip = new T.Plane(new T.Vector3(-1, 0, 0), 0)
  const line = new T.LineSegments(
    geo,
    new T.LineBasicMaterial({ transparent: true, depthWrite: false, clippingPlanes: [clip] })
  )
  scene.add(line)
  return ({ trace, cut, dark }) => {
    line.visible = trace > 0.001
    if (!line.visible) return
    line.material.color.set(dark ? 0xd9dfe6 : 0x36373b)
    line.material.opacity = trace * (dark ? 0.54 : 0.39)
    clip.constant = cut + 0.03
  }
}

export function sectionField(scene, sub) {
  const clip = new T.Plane(new T.Vector3(1, 0, 0), 10)
  sub.traverse((obj) => {
    if (!obj.isMesh) return
    obj.material.clippingPlanes = [clip]
    obj.material.clipShadows = true
  })
  const plates = stack(scene)
  const cloud = dustField(scene)
  const frame = ribCage(scene)
  return function update(state) {
    const { cut, showSub } = state
    sub.visible = showSub
    clip.constant = -cut
    cloud(state)
    plates(state)
    frame(state)
  }
}

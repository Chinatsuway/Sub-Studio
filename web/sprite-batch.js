const floatsPerSprite = 20
const vertex = `#version 300 es
layout(location=0) in vec4 block;
layout(location=1) in vec4 pose;
layout(location=2) in vec4 repeatUV;
layout(location=3) in vec4 area;
layout(location=4) in vec4 tint;
uniform vec4 camera;
uniform float zoom;
out vec2 uv;
flat out vec4 region;
flat out vec4 color;
void main() {
  vec2 corner = vec2(gl_VertexID & 1, gl_VertexID >> 1);
  vec2 delta = (corner - .5) * block.zw;
  vec2 pos = block.xy + mat2(pose.x, pose.y, -pose.y, pose.x) * delta;
  gl_Position = vec4((pos - camera.xy) * camera.zw, 0., 1.);
  if (zoom < pose.z) gl_Position.x = 2.;
  uv = repeatUV.xy + corner * repeatUV.zw;
  region = area;
  color = tint;
}`

const fragment = `#version 300 es
precision highp float;
uniform sampler2D atlas;
in vec2 uv;
flat in vec4 region;
flat in vec4 color;
out vec4 pixel;
void main() {
  vec2 size = vec2(textureSize(atlas, 0));
  vec2 texel = uv * region.zw;
  vec2 pad = min(region.zw * .5, max(vec2(.5), fwidth(texel) * .5));
  vec2 pos = region.xy + clamp(fract(uv) * region.zw, pad, region.zw - pad);
  pixel = textureGrad(atlas, pos / size, dFdx(texel) / size, dFdy(texel) / size) * color;
}`

function program(gl) {
  const result = gl.createProgram()
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const shader = gl.createShader(type)
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(result, shader)
    gl.deleteShader(shader)
  }
  gl.linkProgram(result)
  if (!gl.getProgramParameter(result, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(result))
  return result
}

function spriteFor(part, art) {
  const { sprite } = part
  return sprite && !art.failed.has(sprite.texture) ? sprite : null
}

function regionKey(p, sprite) {
  if (sprite) return sprite.texture + ':' + sprite.src
  return JSON.stringify([p.width, p.height, p.label, p.text, p.scale])
}

function pack(regions, limit) {
  const list = [...regions.values()].sort((a, b) => b.h - a.h)
  const area = list.reduce((sum, r) => sum + r.w * r.h, 0)
  const widest = list.reduce((w, r) => Math.max(w, r.w), 0)
  const width = Math.min(4096, limit, Math.max(512, Math.ceil(Math.sqrt(area)), Math.ceil(widest) + 4))
  const budget = Math.min(12 * 1024 * 1024, width * limit)
  let scale = Math.min(1, Math.sqrt(budget / (area * 1.2)))
  while (scale >= 0.0625) {
    let x = 2
    let y = 2
    let row = 0
    for (const r of list) {
      const k = r.part.label || Math.max(r.w, r.h) <= 128 ? Math.min(1, scale * 2) : scale
      const w = Math.ceil(r.w * k)
      const h = Math.ceil(r.h * k)
      if (w + 4 > width) {
        y = Infinity
        break
      }
      if (x + w + 2 > width) {
        x = 2
        y += row + 4
        row = 0
      }
      r.rect = [x, y, w, h]
      x += w + 4
      row = Math.max(row, h)
    }
    const height = y + row + 2
    if (width * height <= budget) return new OffscreenCanvas(width, height)
    scale *= 0.9
  }
}

function textureSheet(art, regions, limit) {
  const image = pack(regions, limit)
  if (!image) return
  const g = image.getContext('2d', { willReadFrequently: true })
  g.imageSmoothingQuality = 'high'
  for (const { part, sprite, rect } of regions.values()) {
    if (sprite) {
      g.drawImage(art.image(sprite.texture), ...sprite.src, ...rect)
    } else {
      const [x, y, w, h] = rect
      g.save()
      g.translate(x, y)
      g.scale(w / part.width, h / part.height)
      art.drawPart(g, {
        ...part,
        sprite: null,
        angle: 0,
        flipX: false,
        flipY: false,
        cx: part.width / 2,
        cy: part.height / 2,
        left: 0,
        top: 0,
        tint: [255, 255, 255, 255],
      })
      g.restore()
    }
  }
  return image
}

function instance(data, i, p, pos, rect, sprite) {
  const { width, height, angle, flipX, flipY } = p
  const tile = sprite && p.tile
  const [sx, sy, ox, oy] = tile ?? [1, 1, 0, 0]
  const tw = tile ? sprite.src[2] * sx : width
  const th = tile ? sprite.src[3] * sy : height
  const [r, g, b, a] = sprite || p.label ? p.tint : [255, 255, 255, p.tint[3]]
  const alpha = Math.min(1, a / 255)
  data.set([p.cx + pos[0], p.cy - pos[1], width, height], i)
  data.set([Math.cos(angle), Math.sin(angle), p.wire ? 1 / height : 0, 0], i + 4)
  data[i + 8] = ((flipX ? width : 0) - ox) / tw
  data[i + 9] = ((flipY ? height : 0) - oy) / th
  data[i + 10] = (flipX ? -width : width) / tw
  data[i + 11] = (flipY ? -height : height) / th
  data.set(rect, i + 12)
  data.set([r * alpha / 255, g * alpha / 255, b * alpha / 255, alpha], i + 16)
}

export class SpriteBatch {
  init() {
    const canvas = new OffscreenCanvas(1, 1)
    const gl = canvas.getContext('webgl2', { depth: false, antialias: false, failIfMajorPerformanceCaveat: true })
    if (!gl) return false
    const shader = program(gl)
    gl.useProgram(shader)
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, 2)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    const stride = floatsPerSprite * Float32Array.BYTES_PER_ELEMENT
    for (let i = 0; i < 5; i++) {
      gl.enableVertexAttribArray(i)
      gl.vertexAttribPointer(i, 4, gl.FLOAT, false, stride, 16 * i)
      gl.vertexAttribDivisor(i, 1)
    }
    this.camera = gl.getUniformLocation(shader, 'camera')
    this.zoom = gl.getUniformLocation(shader, 'zoom')
    this.limit = gl.getParameter(gl.MAX_TEXTURE_SIZE)
    this.gl = gl
    return true
  }

  clear() {
    if (this.idle) cancelIdleCallback(this.idle)
    this.idle = null
    this.ships = this.regions = this.instances = null
    if (this.gl) {
      this.gl.getExtension('WEBGL_lose_context')?.loseContext()
      this.gl = null
    }
  }

  prepare(view) {
    if (this.idle) cancelIdleCallback(this.idle)
    if (this.disabled || view.art.pending.size || !view.scene.hasDocument || this.ships === view.ships) return
    this.idle = requestIdleCallback(() => {
      this.idle = null
      if (view.navigating || this.ships === view.ships || !view.ships || view.art.pending.size) return
      try {
        if (!this.gl && !this.init()) this.disabled = true
        else if (!this.gl.isContextLost() && !this.update(view)) this.upload(view)
      } catch (error) {
        console.warn(error)
        this.disabled = true
        this.clear()
      }
    })
  }

  upload(view) {
    const gl = this.gl
    const regions = new Map()
    let ready = true
    for (const { parts } of view.ships) {
      for (const part of parts) {
        const sprite = spriteFor(part, view.art)
        const key = regionKey(part, sprite)
        if (regions.has(key)) continue
        const w = sprite?.src[2] ?? (part.label ? part.width * 3 : part.width)
        const h = sprite?.src[3] ?? (part.label ? part.height * 3 : part.height)
        if (!(w > 0 && h > 0)) return
        if (sprite && !view.art.image(sprite.texture)) ready = false
        regions.set(key, { part, sprite, w, h })
      }
    }
    if (!ready || !regions.size) return
    const atlas = textureSheet(view.art, regions, this.limit)
    if (!atlas) return
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, atlas)
    gl.generateMipmap(gl.TEXTURE_2D)
    if (gl.getError() !== gl.NO_ERROR) throw Error('无法上传贴图')
    this.regions = new Map([...regions].map(([key, r]) => [key, r.rect]))
    this.update(view)
  }

  update(view) {
    if (!this.regions) return false
    const gl = this.gl
    const size = view.ships.reduce((sum, ship) => sum + ship.parts.length, 0) * floatsPerSprite
    if (!this.instances || this.instances.length < size) this.instances = new Float32Array(size)
    let count = 0
    for (const { parts, pos } of view.ships) {
      for (const part of parts) {
        const sprite = spriteFor(part, view.art)
        const rect = this.regions.get(regionKey(part, sprite))
        if (!rect) return false
        instance(this.instances, count * floatsPerSprite, part, pos, rect, sprite)
        count++
      }
    }
    if (count) gl.bufferData(gl.ARRAY_BUFFER, this.instances, gl.DYNAMIC_DRAW, 0, count * floatsPerSprite)
    this.count = count
    this.ships = view.ships
    return true
  }

  draw(view, g) {
    const gl = this.gl
    if (!gl || gl.isContextLost()) return false
    if (this.ships !== view.ships && !this.update(view)) return false
    const { width, height } = view.canvas
    if (gl.canvas.width !== width || gl.canvas.height !== height) {
      gl.canvas.width = width
      gl.canvas.height = height
      gl.viewport(0, 0, width, height)
    }
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.uniform4f(this.camera, view.cx, -view.cy, 2 * view.zoom / view.w, -2 * view.zoom / view.h)
    gl.uniform1f(this.zoom, view.zoom * view.ratio)
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.count)
    g.drawImage(gl.canvas, 0, 0, view.w, view.h)
    return true
  }
}

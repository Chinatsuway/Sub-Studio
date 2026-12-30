import { lerp, smootherStep } from './math.js'

const p = new Uint8Array([
  151, 160, 137, 91, 90, 15, 131, 13, 201, 95, 96, 53, 194, 233, 7, 225, 140, 36, 103, 30, 69, 142, 8, 99, 37,
  240, 21, 10, 23, 190, 6, 148, 247, 120, 234, 75, 0, 26, 197, 62, 94, 252, 219, 203, 117, 35, 11, 32, 57, 177,
  33, 88, 237, 149, 56, 87, 174, 20, 125, 136, 171, 168, 68, 175, 74, 165, 71, 134, 139, 48, 27, 166, 77, 146,
  158, 231, 83, 111, 229, 122, 60, 211, 133, 230, 220, 105, 92, 41, 55, 46, 245, 40, 244, 102, 143, 54, 65, 25,
  63, 161, 1, 216, 80, 73, 209, 76, 132, 187, 208, 89, 18, 169, 200, 196, 135, 130, 116, 188, 159, 86, 164, 100,
  109, 198, 173, 186, 3, 64, 52, 217, 226, 250, 124, 123, 5, 202, 38, 147, 118, 126, 255, 82, 85, 212, 207, 206,
  59, 227, 47, 16, 58, 17, 182, 189, 28, 42, 223, 183, 170, 213, 119, 248, 152, 2, 44, 154, 163, 70, 221, 153,
  101, 155, 167, 43, 172, 9, 129, 22, 39, 253, 19, 98, 108, 110, 79, 113, 224, 232, 178, 185, 112, 104, 218,
  246, 97, 228, 251, 34, 242, 193, 238, 210, 144, 12, 191, 179, 162, 241, 81, 51, 145, 235, 249, 14, 239, 107,
  49, 192, 214, 31, 181, 199, 106, 157, 184, 84, 204, 176, 115, 121, 50, 45, 127, 4, 150, 254, 138, 236, 205,
  93, 222, 114, 67, 29, 24, 72, 243, 141, 128, 195, 78, 66, 215, 61, 156, 180,
])
const size = 256
function gradient(hash, x, y) {
  const h = hash & 15
  const u = h < 8 ? x : y
  const v = h < 4 ? y : h === 12 || h === 14 ? x : 0
  return (h & 1 ? -u : u) + (h & 2 ? -v : v)
}

function noise(x, y, z) {
  const ix = Math.floor(x),
    iy = Math.floor(y)
  const a = p[ix] + iy,
    b = p[ix + 1] + iy
  const hash = (k) => p[(p[k & 255] + z) & 255]
  x -= ix
  y -= iy
  const u = smootherStep(x)
  return lerp(
    lerp(gradient(hash(a), x, y), gradient(hash(b), x - 1, y), u),
    lerp(gradient(hash(a + 1), x, y - 1), gradient(hash(b + 1), x - 1, y - 1), u),
    smootherStep(y)
  )
}

let samples
function generate() {
  samples = new Float32Array(size * size)
  let min = Infinity,
    max = -Infinity
  for (let i = 0; i < samples.length; i++) {
    const x = (i % size) / size,
      y = Math.floor(i / size) / size
    let n = 0
    for (let f = 10; f <= 80; f *= 2) n += noise(x * f, y * f, f / 2) / f
    samples[i] = n
    min = Math.min(min, n)
    max = Math.max(max, n)
  }
  for (let i = 0; i < samples.length; i++) samples[i] = (samples[i] - min) / (max - min)
}

function mirror(t) {
  const u = Math.abs(t) % 1
  return Math.min(size - 1, Math.min(u, 1 - u) * 2 * size)
}

export function flickerNoise(time) {
  if (!samples) generate()
  const x = mirror(time),
    y = mirror(time / 2)
  const left = Math.floor(x),
    right = Math.ceil(x)
  const row = (i) => lerp(samples[i * size + left], samples[i * size + right], x - left)
  return lerp(row(Math.floor(y)), row(Math.ceil(y)), y - Math.floor(y))
}

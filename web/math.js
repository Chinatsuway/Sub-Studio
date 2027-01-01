export const clamp = (value, min = 0, max = 1) => Math.max(min, Math.min(max, value))
export const center = ([x, y, w, h]) => [x + w / 2, y - h / 2]
export const lerp = (a, b, t) => a + (b - a) * t
export const norm = (x, a = 0, b = 1) => clamp((x - a) / (b - a))
export const easeOutQuart = (t) => 1 - (1 - t) ** 4
export const smootherStep = (t) => t * t * t * (t * (t * 6 - 15) + 10)

export function randomSequence(state) {
  return () => {
    state = (state * 16807) % 2147483647
    return state / 2147483647
  }
}

export function rotate(x, y, angle) {
  const c = Math.cos(angle)
  const s = Math.sin(angle)
  return [x * c - y * s, x * s + y * c]
}

export function smoothStep(value) {
  const t = clamp(value)
  return t * t * (3 - 2 * t)
}

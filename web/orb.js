const canvas = document.querySelector('#orb'),
  ctx = canvas.getContext('2d')
const pi = Math.PI,
  tau = pi * 2,
  { sin, cos, sqrt, pow, exp } = Math
let seed = 784
const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647
const dust = Array.from({ length: 640 }, () => [rand() * 2 - 1, rand() * 2 - 1, rand(), rand()])
const sparks = Array.from({ length: 850 }, () => [rand() * tau, rand(), rand(), rand()])
let w,
  h,
  r,
  scale,
  last = 0,
  energy = 0
export let activity = { mode: 'idle', level: 0 }
const reduce = matchMedia('(prefers-reduced-motion: reduce)')
new ResizeObserver(() => {
  scale = Math.min(2, window.devicePixelRatio || 1)
  w = canvas.clientWidth
  h = canvas.clientHeight
  canvas.width = w * scale
  canvas.height = h * scale
  r = Math.min(h * 0.375, w * 0.378, 296)
  last = 0
}).observe(canvas)

function ring(radius, width, color, from = 0, to = tau) {
  ctx.beginPath()
  ctx.strokeStyle = color
  ctx.lineWidth = width
  ctx.arc(0, 0, radius, from, to)
  ctx.stroke()
}
function glow(radius, colors) {
  const g = ctx.createRadialGradient(0, 0, 0, 0, 0, radius)
  for (const [stop, color] of colors) g.addColorStop(stop, color)
  ctx.fillStyle = g
  ctx.fillRect(-radius, -radius, 2 * radius, 2 * radius)
}
function layer(angle, fn) {
  ctx.save()
  ctx.rotate(angle)
  fn()
  ctx.restore()
}
function ticks(count, rad, len, width, color, every = 5) {
  ctx.fillStyle = color
  for (let i = 0; i < count; i++) {
    ctx.fillRect(rad, 0, i % every ? len : len * 2.3, width)
    ctx.rotate(tau / count)
  }
}
function frame(ms) {
  requestAnimationFrame(frame)
  if (!r || document.hidden || ms - last < (reduce.matches ? 500 : 39)) return
  last = ms
  const t = reduce.matches ? 0 : ms * 0.001
  const active = activity.mode === 'talk' || activity.mode === 'listen'
  energy +=
    ((active ? 0.28 + activity.level * 0.72 : activity.mode === 'wait' ? 0.46 : 0) - energy) * 0.22
  ctx.setTransform(scale, 0, 0, scale, 0, 0)
  ctx.clearRect(0, 0, w, h)
  ctx.translate(w / 2, h / 2)
  ctx.globalCompositeOperation = 'lighter'
  for (let [u, v, a, b] of dust) {
    const x = u * w * 0.49,
      y = v * h * 0.49
    ctx.fillStyle = 'rgba(61,171,255,' + (0.18 + 0.15 * sin(t * b * 3 + u * 17)) * a + ')'
    ctx.fillRect(x, y, 1.7 * b + 0.5, 1.7 * b + 0.5)
  }
  const k = r / 200
  ctx.scale(k, k)
  glow(330, [
    [0, '#004eb844'],
    [0.48, '#026bd433'],
    [0.7, '#0074dd12'],
    [1, '#03234f00'],
  ])
  for (let side of [-1, 1]) {
    ctx.save()
    ctx.scale(side, 1)
    const g = ctx.createLinearGradient(205, 0, (w * 0.48) / k, 0)
    g.addColorStop(0, '#45cfff85')
    g.addColorStop(1, '#1987cc00')
    ctx.fillStyle = g
    ctx.fillRect(207, 0, 400, 0.65)
    for (let i = 0; i < 60; i++) {
      let a =
        (3 + sin(i * 0.56 + t) * 2 + pow(sin(i * 0.38 - t * 0.8), 8) * 12) *
        (1 + energy * 2.5) *
        exp(-i / 35)
      ctx.fillRect(217 + i * 4, -a / 2, 1.3, a)
    }
    ctx.restore()
  }
  ring(201, 0.65, '#49cbff47')
  ring(187, 0.55, '#43e2ff57')
  layer(t * 0.028, () => ticks(240, 191, 3, 0.75, '#54d7ff9a', 10))
  layer(-t * 0.07, () => {
    for (let i = 0; i < 3; i++) {
      ctx.rotate(tau / 3)
      ring(185, 1.8, '#29ccffc9', -0.88, -0.31)
      ring(185, 1.8, '#2874cd8f', -0.29, 0.86)
      ring(181, 3.5, '#138dd574', 0.25, 0.71)
      ring(181, 3.5, '#40cfffb8', 0.74, 0.86)
    }
  })
  layer(t * 0.12, () => {
    ctx.setLineDash([1.1, 3.1])
    ring(169, 9, '#1b74c880')
    for (let i = 0; i < 4; i++) {
      ctx.rotate(pi / 2)
      ring(169, 9, '#37beffb3', 0.09, 0.46)
    }
  })
  for (let i = 0; i < 4; i++) {
    ctx.rotate(pi / 2)
    ctx.beginPath()
    ctx.moveTo(192, 0)
    ctx.lineTo(201, 4)
    ctx.lineTo(201, -4)
    ctx.fillStyle = '#89f6ff'
    ctx.fill()
    ring(159, 1, '#2f94e680', 0.07, 1.5)
    ring(155, 1.4, '#39c8ffb8', 0.56, 1)
  }
  ring(148, 0.6, '#2bcaff44')
  const busy = activity.mode === 'wait'
  layer(-t * (busy ? 0.9 : 0.16), () => {
    for (let i = 0; i < 5; i++) {
      ctx.rotate(tau / 5)
      ring(142, 1.6, '#38c8ff', 0.15, 0.96)
      ring(142, 3.1, '#57dfff', 0.13, 0.22)
      ring(138, 0.6, '#389cfeb5', 0.2, 1.18)
    }
  })
  const pulse = 1 + 0.022 * sin(t * 1.8) + 0.09 * energy
  ctx.scale(pulse, pulse)
  glow(157, [
    [0, '#0054ff26'],
    [0.5, '#047fe53e'],
    [0.71, '#0a94ff43'],
    [0.8, '#008bff1a'],
    [1, '#00238a00'],
  ])
  // Longitudinal bands of light on a breathing, twisted sphere.
  for (let j = 0; j < 49; j++) {
    const phi = (tau * j) / 49 + t * 0.16
    ctx.beginPath()
    for (let i = 0; i <= 100; i++) {
      const a = (i / 100) * pi
      const twist = phi + 0.84 * cos(3 * a + t * 0.66) + 0.24 * sin(5 * a - t)
      const rad =
        108 +
        7 * sin(phi * 4 + 3 * a + t) +
        6 * sin(7 * a - t + phi * 3) +
        energy * 10 * cos(phi * 7 + t * 4)
      const x = sin(a) * cos(twist) * rad
      const y = cos(a) * rad + sin(twist) * 16 * sin(a)
      ctx.lineTo(x * cos(0.55) - y * sin(0.55), x * sin(0.55) + y * cos(0.55))
    }
    ctx.lineWidth = 0.52
    ctx.strokeStyle = j % 4 ? '#1499ff50' : '#31cfff77'
    ctx.stroke()
  }
  // Layered luminous filaments form the edge and the voice ripple.
  for (let j = 0; j < 32; j++) {
    ctx.beginPath()
    for (let i = 0; i <= 220; i++) {
      const a = (i / 220) * tau
      const rad =
        105 +
        10 * sin(3 * a + j * 0.087 + t) +
        6 * sin(5 * a - j * 0.14 - t * 1.5) +
        5 * sin(8 * a + j * 0.078 + t) +
        energy * 8 * sin(13 * a + t * 4 + j / 4)
      ctx.lineTo(rad * cos(a), rad * sin(a))
    }
    ctx.strokeStyle = j % 5 ? '#0c89ff4d' : '#2adfff93'
    ctx.lineWidth = 0.75
    ctx.stroke()
  }
  for (let [a, d, b, c] of sparks) {
    const rad = pow(d, 0.41) * 131,
      x = cos(a + t * 0.08) * rad,
      y = sin(a + t * 0.08) * rad
    ctx.fillStyle = 'rgba(53,193,255,' + (0.32 + 0.32 * sin(b * 24 + t * 2)) + ')'
    ctx.fillRect(x, y, 1.6 * c + 0.35, 1.6 * c + 0.35)
  }
  glow(80, [
    [0, '#64ffffbb'],
    [0.19, '#37dcffc0'],
    [0.58, '#009aff40'],
    [1, '#0055ff00'],
  ])
  for (let j = 0; j < 21; j++) {
    ctx.beginPath()
    for (let i = -135; i <= 135; i++) {
      const u = i / 135
      const a = pow(1 - u * u, 2) * (10 + 12 * pow(cos(i * 0.042), 4) + energy * 35)
      const y = a * (sin(i * 0.071 + t * 2 + j * 0.14) * 0.66 + sin(i * 0.1 - t * 1.6 - j * 0.21) * 0.38)
      ctx.lineTo(i, y)
    }
    ctx.lineWidth = 0.85
    ctx.strokeStyle = '#32dfff65'
    ctx.stroke()
  }
  layer(0, () => {
    ctx.scale(1, 0.026)
    glow(218, [
      [0, '#aaffff'],
      [0.62, '#168fff5a'],
      [1, '#0088ff00'],
    ])
  })
}
requestAnimationFrame(frame)

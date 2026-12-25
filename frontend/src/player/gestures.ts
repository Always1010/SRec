import { onBeforeUnmount, ref, type Ref } from 'vue'
import { clamp, clock } from './timeline'

interface Inputs {
  media: Ref<HTMLVideoElement | undefined>
  duration: Ref<number>
  locked: Ref<boolean>
  speed: Ref<number>
  holdRate: () => number
  notify: (message: string, ms?: number) => void
  volume: (n: number) => void
  seek: (t: number) => void
  toggle: () => void
  controls: () => void
  dismiss: () => boolean
}

export function gestures(input: Inputs) {
  const brightness = ref(1)
  const scrub = ref<number>()
  let mode: 'tap' | 'hold' | 'seek' | 'volume' | 'light' = 'tap'
  let origin: { id: number, x: number, y: number, time: number, volume: number, brightness: number, paused: boolean } | undefined
  let hold = 0, tap = 0, lastX = 0

  function down(e: PointerEvent) {
    const video = input.media.value
    if (!video || !e.isPrimary || e.button !== 0 || input.dismiss()) return
    const el = e.currentTarget as HTMLElement
    el.setPointerCapture(e.pointerId)
    mode = 'tap'
    origin = {
      id: e.pointerId, x: e.clientX, y: e.clientY, time: video.currentTime,
      volume: video.muted ? 0 : video.volume, brightness: brightness.value, paused: video.paused,
    }
    if (!input.locked.value) hold = window.setTimeout(() => {
      mode = 'hold'
      video.playbackRate = Math.max(input.speed.value, input.holdRate())
      if (video.paused) void video.play().catch(() => input.notify('请点按播放'))
      input.notify('快进中  ·  ' + video.playbackRate + '×', 0)
    }, 450)
  }

  function move(e: PointerEvent) {
    if (!origin || origin.id !== e.pointerId || input.locked.value || mode === 'hold') return
    const dx = e.clientX - origin.x, dy = origin.y - e.clientY
    const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
    if (mode === 'tap') {
      if (Math.hypot(dx, dy) < 9) return
      clearTimeout(hold)
      mode = Math.abs(dx) > Math.abs(dy) ? 'seek' : origin.x < box.x + box.width / 2 ? 'light' : 'volume'
    }
    if (mode === 'seek') {
      const delta = dx / box.width * clamp(input.duration.value / 6, 30, 120)
      scrub.value = clamp(origin.time + delta, 0, input.duration.value)
      input.notify(clock(scrub.value) + '  /  ' + clock(input.duration.value), 0)
    } else if (mode === 'light') {
      brightness.value = clamp(origin.brightness + dy / box.height, .2, 1.5)
      input.notify('画面亮度  ' + Math.round(brightness.value * 100) + '%', 0)
    } else input.volume(origin.volume + dy / box.height)
  }

  function up(e: PointerEvent) {
    if (origin?.id !== e.pointerId) return
    clearTimeout(hold)
    const video = input.media.value
    const commit = e.type === 'pointerup'
    if (mode === 'hold' && video) {
      video.playbackRate = input.speed.value
      if (origin.paused) video.pause()
      input.notify('')
    } else if (mode === 'seek') {
      if (commit && scrub.value !== undefined) input.seek(scrub.value)
      scrub.value = undefined
      input.notify('')
    } else if (mode === 'light') input.notify('')
    else if (commit && mode === 'tap') {
      if (input.locked.value) input.controls()
      else if (tap && Math.abs(lastX - e.clientX) < 55) {
        clearTimeout(tap)
        tap = 0
        const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
        const fraction = (e.clientX - box.left) / box.width
        if (fraction > .33 && fraction < .67) input.toggle()
        else {
          input.seek(origin.time + (fraction < .33 ? -10 : 10))
          input.notify(fraction < .33 ? '后退 10 秒' : '前进 10 秒')
        }
      } else {
        lastX = e.clientX
        clearTimeout(tap)
        tap = window.setTimeout(() => {
          if (e.pointerType === 'mouse') input.toggle()
          else input.controls()
          tap = 0
        }, 250)
      }
    }
    origin = undefined
  }
  onBeforeUnmount(() => { clearTimeout(hold); clearTimeout(tap) })
  return { down, move, up, brightness, scrub }
}

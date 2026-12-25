<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { indexAt, type Comment } from './timeline'

const props = defineProps<{
  video: HTMLVideoElement
  items: Comment[]
  font: number
  area: number
  seconds: number
  offset: number
  block: string
  plain: boolean
}>()

const canvas = ref<HTMLCanvasElement>()
let context: CanvasRenderingContext2D | null = null
let width = 0, height = 0, frame = 0
let resize: ResizeObserver
let cursor = 0, previous = -Infinity
let active: { item: Comment, size: number, row: number, fixed: boolean }[] = []
let rules: string[] = []

function reset() {
  previous = -Infinity
  rules = props.block.toLocaleLowerCase().split(/[\s,，]+/).filter(Boolean)
  draw()
}

function draw() {
  const ctx = context
  if (!ctx || !width) return
  const now = props.video.currentTime - props.offset
  if (previous === now) return
  const life = props.seconds
  const line = props.font + 9
  const rows = Math.max(1, Math.floor((height * props.area / 100 - 10) / line))
  // Rebuild only the visible time window after a seek, including paused seeks.
  if (now < previous || now - previous > 1) {
    active = []
    cursor = indexAt(props.items, now - life) + 1
  }
  previous = now
  ctx.clearRect(0, 0, width, height)
  ctx.font = '600 ' + props.font + 'px system-ui, sans-serif'
  ctx.lineWidth = 2.6
  ctx.lineJoin = 'round'
  ctx.strokeStyle = 'rgba(0,0,0,.78)'
  const velocity = width / life
  const x = (a: typeof active[number], t: number) => a.fixed
    ? (width - a.size) / 2
    : width - (t - a.item.time) * (width + a.size) / life
  active = active.filter(a => a.item.time + life > now)
  while (cursor < props.items.length && props.items[cursor].time <= now) {
    const item = props.items[cursor++]
    if (rules.some(word => item.text.toLocaleLowerCase().includes(word))) continue
    const fixed = item.mode === 4 || item.mode === 5
    const size = ctx.measureText(item.text).width
    // Check both entry and exit so a longer following comment cannot catch up.
    const speed = velocity + size / life
    const busy = new Set(active.filter(a => {
      const left = a.item.time + life - item.time
      return left > 0 && (fixed || a.fixed || x(a, item.time) + a.size + 14 > width || speed * left + 14 > width)
    }).map(a => a.row))
    let row = item.mode === 4 ? rows - 1 : 0
    while (busy.has(row)) row += item.mode === 4 ? -1 : 1
    if (row >= 0 && row < rows) active.push({ item, size, row, fixed })
  }
  for (const a of active) {
    const top = a.row * line + line
    const left = x(a, now)
    ctx.fillStyle = !props.plain && /^#[\da-f]{6}$/i.test(a.item.color) ? a.item.color : 'white'
    ctx.strokeText(a.item.text, left, top)
    ctx.fillText(a.item.text, left, top)
  }
}

function animate() {
  cancelAnimationFrame(frame)
  draw()
  if (!props.video.paused && !props.video.ended) frame = requestAnimationFrame(animate)
}
onMounted(() => {
  const el = canvas.value!
  context = el.getContext('2d')
  resize = new ResizeObserver(() => {
    const scale = Math.min(2, window.devicePixelRatio || 1)
    width = el.clientWidth
    height = el.clientHeight
    el.width = width * scale
    el.height = height * scale
    context?.scale(scale, scale)
    reset()
  })
  resize.observe(el)
  props.video.addEventListener('play', animate)
  props.video.addEventListener('seeked', reset)
  animate()
})
watch(() => [props.font, props.block, props.offset, props.seconds, props.area, props.plain, props.items], reset)
onBeforeUnmount(() => {
  resize.disconnect()
  cancelAnimationFrame(frame)
  props.video.removeEventListener('play', animate)
  props.video.removeEventListener('seeked', reset)
})
</script>

<template>
  <canvas ref="canvas" aria-hidden="true" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none" />
</template>

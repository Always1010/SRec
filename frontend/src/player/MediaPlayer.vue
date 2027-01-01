<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  ArrowLeft, Captions, Forward, LoaderCircle, Lock, Maximize, Minimize, Pause, PictureInPicture2,
  Play, RectangleHorizontal, RefreshCw, Repeat, Rewind, Settings2, Unlock, Volume2, VolumeX, X,
} from 'lucide-vue-next'
import Action from './Action.vue'
import Comments from './Comments.vue'
import { gestures } from './gestures'
import { clock, clamp, indexAt, segmentAt, type VideoDetail } from './timeline'

const props = defineProps<{ detail: VideoDetail, initial: number, defaultSpeed: number }>()
const emit = defineEmits<{ time: [seconds: number], save: [seconds: number], back: [] }>()
const container = ref<HTMLElement>()
const media = ref<HTMLVideoElement>()
const speeds = [.25, .5, .75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3, 3.5, 4]
const speed = ref(clamp(props.defaultSpeed || 1, speeds[0], speeds[speeds.length - 1]))
const actualSpeed = ref(speed.value)
let holding = false
const prefs = reactive({
  show: true, font: 19, opacity: 90, area: 50, seconds: 7, offset: 0, plain: true, block: '',
  subtitles: true, size: 100, captionOffset: 0, holdRate: 2, background: 50, lift: 7, volume: 1,
})
try {
  Object.assign(prefs, JSON.parse(localStorage.getItem('bili-player') || '{}'))
} catch { /* Private browsing may restrict storage. */ }
watch(prefs, () => {
  try { localStorage.setItem('bili-player', JSON.stringify(prefs)) } catch { /* Session only. */ }
})
const current = ref(0)
const duration = ref(props.detail.duration)
const buffered = ref(0)
const paused = ref(true)
const muted = ref(false)
const waiting = ref(false)
const failed = ref(false)
const visible = ref(true)
const locked = ref(false)
const expanded = ref(false)
const full = ref(false)
const pip = !!document.pictureInPictureEnabled
const panel = ref<'播放' | '弹幕' | '字幕' | '倍速' | ''>('')
const tabs = (['播放', '弹幕', '字幕'] as const).filter(tab => tab !== '字幕' || props.detail.segments.length)
const start = ref<number>()
const end = ref<number>()
const hint = ref('')
const hover = ref<number>()
const dragging = ref<number>()
const bars = computed(() => scrub.value !== undefined || visible.value || !!panel.value || paused.value || dragging.value !== undefined)
const cue = computed(() => segmentAt(props.detail.segments, current.value - prefs.captionOffset))
const subtitle = computed(() => cue.value?.text)
function replayCue() {
  if (!cue.value) return
  seek(cue.value.time + prefs.captionOffset, true)
  panel.value = ''
}
const chapter = computed(() => props.detail.chapters[indexAt(props.detail.chapters, current.value)])
let hideTimer = 0, hintTimer = 0, frame = 0
let resume = props.initial, lastEmission = 0

function notify(message: string, ms = 1400) {
  hint.value = message
  clearTimeout(hintTimer)
  if (ms) hintTimer = window.setTimeout(() => hint.value = '', ms)
}
function show() {
  visible.value = true
  clearTimeout(hideTimer)
  hideTimer = window.setTimeout(() => visible.value = false, 3000)
}
function open(tab: typeof panel.value) {
  show()
  panel.value = panel.value === tab ? '' : tab
}
function metadata() {
  const el = media.value!
  if (Number.isFinite(el.duration)) duration.value = el.duration
  applySpeed()
  el.volume = clamp(prefs.volume, 0, 1)
  if (resume > 0) {
    seek(resume)
    notify('已定位至 ' + clock(resume))
    resume = 0
  }
}
function sync() {
  const el = media.value
  if (!el) return
  if (end.value !== undefined && el.currentTime >= end.value && !el.seeking) el.currentTime = start.value!
  if (current.value !== el.currentTime) {
    current.value = el.currentTime
    if (el.paused || el.seeking || Math.abs(current.value - lastEmission) >= .08) {
      lastEmission = current.value
      emit('time', current.value)
    }
  }
}
function tick() {
  cancelAnimationFrame(frame)
  sync()
  if (media.value && !media.value.paused) frame = requestAnimationFrame(tick)
}
function play() {
  paused.value = false
  show()
  tick()
}
function pause() {
  paused.value = true
  waiting.value = false
  sync()
  emit('save', current.value)
}
function toggle() {
  if (!media.value) return
  if (media.value.paused) void media.value.play().catch(() => notify('无法播放，请重试'))
  else media.value.pause()
}
function seek(seconds: number, autoplay = false) {
  const el = media.value
  if (!el) return
  const target = clamp(seconds, 0, duration.value)
  if (end.value !== undefined && (target < start.value! || target >= end.value)) start.value = end.value = undefined
  if (el.readyState === 0) resume = target
  else {
    el.currentTime = target
    sync()
    if (el.paused) emit('save', target)
  }
  if (autoplay && el.paused) toggle()
  show()
}
function retry() {
  failed.value = false
  resume = current.value || resume
  media.value?.load()
}
function applySpeed() {
  const el = media.value!
  // Reloads use the selected speed. A long press only overrides the current rate.
  const rate = holding ? Math.max(speed.value, prefs.holdRate) : speed.value
  try {
    if (el.playbackRate !== rate) el.playbackRate = rate
    if (el.playbackRate === rate && el.defaultPlaybackRate !== speed.value) el.defaultPlaybackRate = speed.value
  } catch { /* Some browsers reject unsupported rates. Read back the effective rate below. */ }
  actualSpeed.value = el.playbackRate
  if (actualSpeed.value !== rate) {
    notify('无法切换至 ' + rate + '×，当前为 ' + actualSpeed.value + '×')
    return false
  }
  return true
}
function holdSpeed(active: boolean) {
  holding = active
  if (applySpeed()) notify(active ? '快进中  ·  ' + actualSpeed.value + '×' : '', 0)
}
function changeSpeed(rate: number) {
  speed.value = clamp(rate, speeds[0], speeds[speeds.length - 1])
  if (applySpeed()) notify(actualSpeed.value + '×')
  else speed.value = actualSpeed.value
  panel.value = ''
  show()
}
function volume(next: number) {
  const el = media.value!
  el.volume = clamp(next, 0, 1)
  el.muted = false
  prefs.volume = el.volume
  notify(Math.abs(el.volume - clamp(next, 0, 1)) > .01 ? '请使用设备音量键' : '音量  ' + Math.round(el.volume * 100) + '%')
}
function mute() {
  const el = media.value!
  if (!el.volume) volume(.6)
  else el.muted = !el.muted
}
function mark() {
  if (start.value === undefined) {
    start.value = current.value
    notify('已设置起点 A，播放至终点后再次点按')
  } else if (end.value !== undefined) {
    start.value = end.value = undefined
    notify('已取消循环')
  } else if (current.value > start.value + .25) {
    end.value = current.value
    seek(start.value, true)
    notify('循环  ' + clock(start.value) + ' – ' + clock(end.value))
  } else notify('终点 B 需要晚于起点 A')
}
function pageMode() {
  expanded.value = !expanded.value
  panel.value = ''
  show()
}
async function screenMode() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else if (container.value?.requestFullscreen && document.fullscreenEnabled) await container.value.requestFullscreen()
    else pageMode()
  } catch { pageMode() }
  panel.value = ''
  show()
}
function fullscreenChange() {
  full.value = document.fullscreenElement === container.value
}
async function picture() {
  try {
    if (document.pictureInPictureElement) await document.exitPictureInPicture()
    else await media.value!.requestPictureInPicture()
    panel.value = ''
  } catch { notify('此浏览器暂不支持画中画') }
}
function back() {
  if (full.value) void screenMode()
  else if (expanded.value) pageMode()
  else emit('back')
}

const { down, move, up, brightness, scrub } = gestures({
  media, duration, holdSpeed, locked, notify, seek, toggle, volume,
  controls() { if (visible.value) visible.value = false; else show() },
  dismiss() { if (!panel.value) return false; panel.value = ''; show(); return true },
})
const position = computed(() => dragging.value ?? scrub.value ?? current.value)
const preview = computed(() => dragging.value ?? scrub.value ?? hover.value)
const previewImage = computed(() => props.detail.thumbnails[indexAt(props.detail.thumbnails, preview.value ?? 0)]?.src)
const percent = (n: number) => clamp(n / (duration.value || 1) * 100, 0, 100) + '%'
function previewAt(e: PointerEvent) {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  hover.value = clamp((e.clientX - box.x) / box.width, 0, 1) * duration.value
}
function progress() {
  const el = media.value!
  for (let i = 0; i < el.buffered.length; i++) {
    if (el.buffered.start(i) <= el.currentTime && el.buffered.end(i) >= el.currentTime) {
      buffered.value = el.buffered.end(i)
      return
    }
  }
  buffered.value = el.currentTime
}
function key(e: KeyboardEvent) {
  if (e.altKey || e.metaKey || e.ctrlKey || e.target instanceof HTMLElement && e.target.closest('input,textarea,select,[contenteditable]')) return
  if (e.key === 'Escape') {
    if (panel.value) panel.value = ''
    else if (locked.value) locked.value = false
    else if (expanded.value) pageMode()
    return
  }
  if (locked.value || e.key === ' ' && e.target instanceof HTMLElement && e.target.closest('button,a,summary')) return
  switch (e.key.toLowerCase()) {
    case ' ': case 'k': toggle(); break
    case 'arrowleft': case 'j': seek(current.value - (e.key === 'ArrowLeft' ? 5 : 10)); break
    case 'arrowright': case 'l': seek(current.value + (e.key === 'ArrowRight' ? 5 : 10)); break
    case 'arrowup': volume(prefs.volume + .05); break
    case 'arrowdown': volume(prefs.volume - .05); break
    case 'm': mute(); break
    case 'f': void screenMode(); break
    case 'd': prefs.show = !prefs.show; break
    case 'c': if (props.detail.segments.length) prefs.subtitles = !prefs.subtitles; break
    case '[': case ']': changeSpeed(speed.value + (e.key === '[' ? -.25 : .25)); break
    default: return
  }
  e.preventDefault()
  show()
}
onMounted(() => {
  applySpeed()
  window.addEventListener('keydown', key)
  document.addEventListener('fullscreenchange', fullscreenChange)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', key)
  document.removeEventListener('fullscreenchange', fullscreenChange)
  cancelAnimationFrame(frame)
  clearTimeout(hideTimer)
  clearTimeout(hintTimer)
})
defineExpose({ seek, notify })
</script>

<template>
  <section ref="container" class="cinema" :class="{ expanded, idle: !bars }" aria-label="录播播放器"
    @pointermove="e => e.pointerType === 'mouse' && show()" @focusin="show">
    <video ref="media" playsinline preload="metadata" :style="{ filter: 'brightness(' + brightness + ')' }"
      :src="detail.src" :poster="detail.cover || undefined" @loadedmetadata="metadata" @play="play"
      @pause="pause" @timeupdate="sync" @seeked="sync(); progress()" @progress="progress"
      @waiting="waiting = true" @playing="waiting = false; applySpeed()" @canplay="waiting = false"
      @ratechange="actualSpeed = media!.playbackRate"
      @error="failed = true; waiting = false" @volumechange="muted = !!media?.muted" />
    <Comments v-if="media && prefs.show && detail.danmaku.length" :video="media"
      :items="detail.danmaku" :font="prefs.font" :area="prefs.area" :seconds="prefs.seconds"
      :offset="prefs.offset" :block="prefs.block" :plain="prefs.plain" :style="{opacity: prefs.opacity / 100}" />
    <div v-if="prefs.subtitles && subtitle" class="caption" :style="{
      bottom: bars && !locked ? 'max(66px,' + prefs.lift + '%)' : prefs.lift + '%',

    }"><span :style="{fontSize: prefs.size + '%', background: 'rgba(0,0,0,' + prefs.background / 100 + ')'}">{{ subtitle }}</span></div>
    <div class="gesture" @pointerdown="down" @pointermove="move" @pointerup="up"
      @pointercancel="up" @lostpointercapture="up" @contextmenu.prevent />
    <div v-if="failed" class="failure">
      <span>暂时无法载入视频</span><button @click="retry"><RefreshCw :size="16" /> 重新加载</button>
    </div>
    <LoaderCircle v-else-if="waiting && !paused" class="spin" />
    <button v-else-if="paused && !panel && !locked && !hint" class="start" title="播放" aria-label="开始播放" @click="toggle">
      <Play :size="25" fill="currentColor" />
    </button>
    <output v-if="hint" class="hint">{{ hint }}</output>
    <Action v-if="bars && !panel && !failed" class="lock" :label="locked ? '解锁' : '锁定播放器'" @click="locked = !locked; show()">
      <Lock v-if="locked" /><Unlock v-else />
    </Action>
    <div v-if="bars && !locked" class="overlay">
      <div v-if="full || expanded" class="top"><Action label="退出全屏" @click="back"><ArrowLeft /></Action>{{ detail.title }}</div>
      <div class="toolbar">
        <div class="seek" @pointermove="previewAt" @pointerleave="hover = undefined">
          <div class="track">
            <i class="loaded" :style="{ width: percent(buffered) }" />
            <i class="played" :style="{ width: percent(position) }" />
            <i v-for="item in detail.chapters" :key="item.time" class="chapter" :style="{ left: percent(item.time) }" />
            <i v-if="start !== undefined" class="marker" :style="{ left: percent(start), width: percent((end ?? start) - start) }" />
            <i class="thumb" :style="{ left: percent(position) }" />
          </div>
          <input type="range" :max="duration" min="0" step=".1" :value="position" :aria-valuetext="clock(position)" aria-label="播放进度"
            @input="dragging = ($event.target as HTMLInputElement).valueAsNumber"
            @change="seek(($event.target as HTMLInputElement).valueAsNumber); dragging = hover = undefined"
            @pointercancel="dragging = hover = undefined" />
          <div v-if="preview !== undefined" class="preview" :style="{ left: 'clamp(65px,' + percent(preview) + ',100% - 65px)' }">
            <img v-if="previewImage" :src="previewImage" alt="" />{{ clock(preview) }}
          </div>
        </div>
        <div class="keys">
          <Action :label="paused ? '播放 (K)' : '暂停 (K)'" @click="toggle"><component :is="paused ? Play : Pause" fill="currentColor" /></Action>
          <Action class="wide" label="后退 10 秒 (J)" @click="seek(current - 10)"><Rewind /></Action>
          <Action class="wide" label="前进 10 秒 (L)" @click="seek(current + 10)"><Forward /></Action>
          <Action class="desk" :label="muted ? '取消静音 (M)' : '静音 (M)'" @click="mute"><component :is="muted || !prefs.volume ? VolumeX : Volume2" /></Action>
          <input class="wide volume" type="range" min="0" max="1" step=".01" aria-label="音量" :value="muted ? 0 : prefs.volume" @input="volume(($event.target as HTMLInputElement).valueAsNumber)" />
          <span class="clock">{{ clock(position) }} <span>/ {{ clock(duration) }}</span></span>
          <span class="name">{{ chapter?.title }}</span>
          <Action label="播放速度" class="rate" @click="open('倍速')">{{ actualSpeed }}×</Action>
          <Action :label="prefs.show ? '关闭弹幕 (D)' : '开启弹幕 (D)'" :class="{on: prefs.show}" @click="prefs.show = !prefs.show"><b class="dan">弹</b></Action>
          <Action v-if="detail.segments.length" class="desk" :label="prefs.subtitles ? '关闭字幕 (C)' : '开启字幕 (C)'" :class="{on: prefs.subtitles}" @click="prefs.subtitles = !prefs.subtitles"><Captions /></Action>
          <Action label="播放设置" @click="open('播放')"><Settings2 /></Action>
          <Action v-if="pip" class="wide" label="画中画" @click="picture"><PictureInPicture2 /></Action>
          <Action v-if="!full" class="desk" :label="expanded ? '退出网页全屏' : '网页全屏'" @click="pageMode"><RectangleHorizontal /></Action>
          <Action :label="full ? '退出全屏 (F)' : '全屏 (F)'" @click="screenMode"><component :is="full ? Minimize : Maximize" /></Action>
        </div>
      </div>
    </div>
    <aside v-if="panel" class="settings">
      <div class="tabs">
        <template v-if="panel !== '倍速'">
          <button v-for="tab in tabs" :key="tab" :class="{on: panel === tab}" @click="panel = tab">{{ tab }}</button>
        </template>
        <span v-else>播放速度</span>
        <Action label="关闭设置" @click="open('')"><X /></Action>
      </div>
      <div v-if="panel === '倍速'" class="speeds">
        <button v-for="n in speeds" :key="n" :class="{on: actualSpeed === n}" :aria-pressed="actualSpeed === n" @click="changeSpeed(n)">{{ n }}×</button>
      </div>
      <template v-else-if="panel === '播放'">
        <p v-if="detail.width && detail.height">回放分辨率 {{ detail.width }} × {{ detail.height }}</p>
        <button class="setting" @click="mark"><Repeat />{{ start === undefined ? '设置循环起点 A' : end === undefined ? '设置循环终点 B' : '取消循环' }}<small v-if="start !== undefined">{{ clock(start) }} – {{ end !== undefined ? clock(end) : '…' }}</small></button>
        <button v-if="start !== undefined && end === undefined" class="setting" @click="start = undefined">清除起点</button>
        <label>长按倍速 {{ prefs.holdRate }}×<input type="range" v-model.number="prefs.holdRate" min="2" max="3" step=".5" /></label>
        <label>音量<input type="range" min="0" max="1" step=".01" :value="muted ? 0 : prefs.volume" @input="volume(($event.target as HTMLInputElement).valueAsNumber)" /></label>
        <button v-if="pip" class="setting" @click="picture"><PictureInPicture2 />画中画</button>
        <button v-if="!full" class="setting" @click="pageMode"><RectangleHorizontal />{{ expanded ? '退出网页全屏' : '网页全屏' }}</button>
        <p>左右滑动定位，左侧上下滑动调亮度，右侧调音量。长按 {{ prefs.holdRate }}×，双击两侧快进或后退 10 秒，中间播放或暂停。</p>
        <p class="desk">空格 播放 · ← → 定位 · ↑ ↓ 音量 · [ ] 变速 · F 全屏 · D 弹幕<template v-if="detail.segments.length"> · C 字幕</template></p>
      </template>
      <template v-else-if="panel === '弹幕'">
        <label>显示弹幕<input type="checkbox" v-model="prefs.show" /></label>
        <label>统一白色<input type="checkbox" v-model="prefs.plain" /></label>
        <label>字号 {{ prefs.font }}<input type="range" v-model.number="prefs.font" min="12" max="40" /></label>
        <label>不透明度 {{ prefs.opacity }}%<input type="range" v-model.number="prefs.opacity" min="10" max="100" /></label>
        <label>显示区域 {{ prefs.area }}%<input type="range" v-model.number="prefs.area" min="10" max="100" step="5" /></label>
        <label>穿屏 {{ prefs.seconds }} 秒<input type="range" v-model.number="prefs.seconds" min="3" max="15" /></label>
        <label>延迟 {{ prefs.offset }} 秒<input type="range" v-model.number="prefs.offset" min="-10" max="10" step=".1" /></label>
        <input v-model="prefs.block" type="text" aria-label="屏蔽关键词" placeholder="屏蔽关键词，用空格隔开" />
      </template>
      <template v-else>
        <label>显示字幕<input type="checkbox" v-model="prefs.subtitles" /></label>
        <button v-if="cue" class="setting" @click="replayCue"><Repeat />重听当前句</button>
        <label>延迟 {{ prefs.captionOffset }} 秒<input type="range" v-model.number="prefs.captionOffset" min="-10" max="10" step=".1" /></label>
        <label>字号 {{ prefs.size }}%<input type="range" v-model.number="prefs.size" min="60" max="180" step="5" /></label>
        <label>底色 {{ prefs.background }}%<input type="range" v-model.number="prefs.background" min="0" max="100" step="5" /></label>
        <label>距底部 {{ prefs.lift }}%<input type="range" v-model.number="prefs.lift" min="2" max="60" /></label>
      </template>
    </aside>
  </section>
</template>

<style scoped src="./media.css"></style>

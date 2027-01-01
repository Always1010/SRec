<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import {
  ArrowLeft, BookmarkPlus, Download, FileDown, GripVertical, Link2, LoaderCircle, RefreshCw, Star,
} from 'lucide-vue-next'
import { api, date, watchUrl } from './api'
import Action from './player/Action.vue'
import MediaPlayer from './player/MediaPlayer.vue'
import StudyPanel from './player/StudyPanel.vue'
import { clamp, clock, indexAt, segmentAt, type VideoDetail, type Note } from './player/timeline'

const props = defineProps<{ id: string, start: number }>()
defineEmits<{ back: [] }>()
const path = 'videos/' + encodeURIComponent(props.id)
const detail = shallowRef<VideoDetail>()
const error = ref('')
const defaultSpeed = ref(1)
const favorite = ref(false)
const starring = ref(false)
const menu = ref(false)
const time = ref(0)
const notes = ref<Note[]>([])
const noteError = ref('')
const saving = ref(false)
const player = ref<InstanceType<typeof MediaPlayer>>()
const study = ref<InstanceType<typeof StudyPanel>>()
const layout = ref<HTMLElement>()
const panelWidth = ref(415)
const percent = computed(() => Math.round(time.value / (detail.value?.duration || 1) * 100))
const chapter = computed(() => detail.value?.chapters[indexAt(detail.value.chapters, time.value)])
const labels = { transcript: '文稿 · Markdown', summary: '总结 · Markdown', subtitle: '字幕 · SRT', xml: '弹幕 · XML', video: '视频 · MP4' }
const downloads = computed(() => (Object.keys(labels) as (keyof typeof labels)[]).filter(k => detail.value?.files[k]))
let timer = 0, lastSent = 0, fetching = false
const offline = ref(false)

async function load() {
  error.value = ''
  try {
    const [data, settings] = await Promise.all([
      api<VideoDetail>(path),
      api<{speed: number}>('settings').catch(() => ({speed: 1})),
    ])
    defaultSpeed.value = settings.speed
    favorite.value = data.favorite
    time.value = props.start >= 0 ? props.start : data.progress >= data.duration - .5 ? 0 : data.progress
    lastSent = time.value
    detail.value = data
  } catch (e) { error.value = (e as Error).message }
}

async function loadNotes() {
  if (saving.value) return
  saving.value = true
  try {
    notes.value = await api<Note[]>('notes?video_id=' + encodeURIComponent(props.id))
    noteError.value = ''
  } catch { noteError.value = '笔记载入失败' }
  finally { saving.value = false }
}
async function save(text: string, seconds: number, bookmark = false) {
  if (saving.value) return
  saving.value = true
  try {
    const note = await api<Note>('notes', 'POST', { video_id: props.id, time: seconds, text })
    notes.value.unshift(note)
    if (bookmark) study.value?.showNotes()
    else study.value?.saved()
    player.value?.notify(bookmark ? '已加入书签' : '笔记已保存')
  } catch (e) { player.value?.notify((e as Error).message) }
  finally { saving.value = false }
}
function bookmark() {
  const text = segmentAt(detail.value!.segments, time.value)?.text || chapter.value?.title || detail.value!.title
  void save('书签 · ' + text.slice(0, 140), time.value, true)
}
async function remove(id: string) {
  if (saving.value) return
  saving.value = true
  try {
    await api('notes/' + encodeURIComponent(id), 'DELETE')
    notes.value = notes.value.filter(note => note.id !== id)
  } catch (e) { player.value?.notify((e as Error).message) }
  finally { saving.value = false }
}
async function star() {
  starring.value = true
  try {
    await api(path, 'PATCH', { favorite: !favorite.value })
    favorite.value = !favorite.value
    player.value?.notify(favorite.value ? '已加入收藏' : '已取消收藏')
  } catch (e) { player.value?.notify((e as Error).message) }
  finally { starring.value = false }
}
async function share() {
  const url = new URL(watchUrl(props.id, Math.floor(time.value)), location.href).href
  try {
    if (navigator.clipboard) await navigator.clipboard.writeText(url)
    else {
      const input = document.createElement('textarea')
      input.value = url
      document.body.append(input)
      input.select()
      const copied = document.execCommand('copy')
      input.remove()
      if (!copied) throw Error()
    }
    player.value?.notify('已复制带时间点的链接')
  } catch { player.value?.notify('复制失败，请检查浏览器权限') }
}
function resize(n: number) {
  if (layout.value) panelWidth.value = clamp(n, 345, Math.min(730, layout.value.clientWidth - 450))
}
function drag(e: PointerEvent) {
  const el = e.currentTarget as HTMLElement
  if (!el.hasPointerCapture(e.pointerId)) return
  resize(layout.value!.getBoundingClientRect().right - e.clientX)
}
function closeMenu(e: Event) {
  if (!(e.target as HTMLElement)?.closest('.downloads')) menu.value = false
}

// Periodic updates keep other devices current. keepalive also covers page navigation.
async function persist(seconds = time.value, leaving = false) {
  if (!detail.value || seconds === lastSent || fetching && !leaving) return
  fetching = true
  try {
    const response = await fetch('/api/' + path, {
      method: 'PATCH', keepalive: true, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ progress: seconds }),
    })
    if (!response.ok) throw Error()
    offline.value = false
    lastSent = seconds
  } catch { offline.value = true }
  finally { fetching = false }
}
function flush() { void persist(time.value, true) }
function background() { if (document.hidden) flush() }
watch(() => props.start, seconds => { if (seconds >= 0) player.value?.seek(seconds) })
onMounted(() => {
  void load()
  void loadNotes()
  timer = window.setInterval(() => void persist(), 5000)
  window.addEventListener('pagehide', flush)
  document.addEventListener('visibilitychange', background)
  document.addEventListener('pointerdown', closeMenu)
})
onBeforeUnmount(() => {
  flush()
  clearInterval(timer)
  window.removeEventListener('pagehide', flush)
  document.removeEventListener('visibilitychange', background)
  document.removeEventListener('pointerdown', closeMenu)
})
</script>

<template>
  <main class="watch">
    <header>
      <Action label="返回" @click="$emit('back')"><ArrowLeft /></Action>
      <h1 :title="detail?.title">{{ detail?.title || '录播播放' }}</h1>
      <template v-if="detail">
        <span v-if="offline" role="status">进度待同步</span>
        <Action :label="favorite ? '取消收藏' : '收藏录播'" :disabled="starring" :class="{ favorite }" @click="star">
          <Star :fill="favorite ? 'currentColor' : 'none'" />
        </Action>
        <Action label="添加时间点书签" :disabled="saving" @click="bookmark"><BookmarkPlus /></Action>
        <Action label="复制当前时间点链接" @click="share"><Link2 /></Action>
        <div v-if="downloads.length" class="downloads" @keydown.esc="menu = false">
          <Action label="下载资料" :aria-expanded="menu" @click="menu = !menu"><Download /></Action>
          <div v-if="menu" class="links">
            <a v-for="key in downloads" :key="key" :href="detail.files[key]" download @click="menu = false">
              <FileDown :size="16" />{{ labels[key] }}
            </a>
          </div>
        </div>
      </template>
    </header>
    <div v-if="error" class="state" role="alert">{{ error }}<button @click="load"><RefreshCw :size="16" />重新加载</button></div>
    <div v-else-if="!detail" class="state"><LoaderCircle />正在载入录播…</div>
    <div v-else ref="layout" class="layout" :style="{ '--panel': panelWidth + 'px' }">
      <section class="main">
        <MediaPlayer ref="player" :detail="detail" :default-speed="defaultSpeed" :initial="time"
          @time="time = $event" @save="persist($event)" @back="$emit('back')" />
        <div class="info">
          <span class="owner">{{ detail.owner }}</span>
          <span>{{ date(detail.started_at) }}</span>
          <span>{{ clock(detail.duration) }}</span>
          <span v-if="detail.width && detail.height">{{ detail.width }} × {{ detail.height }}</span>
          <span v-if="detail.status === 'processing'">资料生成中</span>
          <span class="percent">已看 {{ percent }}%</span>
        </div>
        <div class="chapters" v-if="detail.chapters.length">
          <button v-for="(item,i) in detail.chapters" :key="i" :class="{ current: chapter === item }" @click="player?.seek(item.time, true)">
            <time>{{ clock(item.time) }}</time>{{ item.title }}
          </button>
        </div>
      </section>
      <button class="grip" title="拖动调整资料宽度" aria-label="调整资料宽度，双击还原" @pointerdown="($event.currentTarget as HTMLElement).setPointerCapture($event.pointerId)"
        @pointermove="drag" @dblclick="resize(415)" @keydown.left.prevent.stop="resize(panelWidth + 20)" @keydown.right.prevent.stop="resize(panelWidth - 20)">
        <GripVertical :size="17" />
      </button>
      <StudyPanel ref="study" :detail="detail" :time="time" :notes="notes" :saving="saving" :note-error="noteError"
        @seek="player?.seek($event, true)" @save="save" @remove="remove" @reload="loadNotes" />
    </div>
  </main>
</template>

<style scoped>
.watch {
  width: min(100%, 1960px); height: 100vh; height: 100dvh; margin: auto;
  display: flex; flex-direction: column; padding: 0 clamp(15px,2.2vw,42px) 22px;
}
header, .info, .links a, .state, .state button, .chapters { display: flex; align-items: center }
header { height: 72px; gap: 8px; flex: none }
h1 { flex: 1; white-space: nowrap; text-overflow: ellipsis; overflow: hidden; font-weight: 650; font-size: 20px }
header span { color: var(--warning); font-size: 12px }
header .watch-action { color: var(--muted) }
header :deep(.watch-action svg) { width: 20px; height: 20px }
header :deep(.watch-tip) { top: 100%; bottom: auto; right: 0 }
header > .watch-action:first-child :deep(.watch-tip) { left: 0; right: auto }
header .watch-action:first-child { color: var(--text) }
header .watch-action.favorite { color: var(--accent) }
.downloads { position: relative }
.links {
  position: absolute; top: calc(100% + 5px); right: 0; z-index: 4; padding: 6px; border: 1px solid var(--line);
  box-shadow: 0 10px 35px #00000022; border-radius: 12px; background: var(--card); min-width: 190px;
}
.links a { padding: 9px 12px; font-size: 14px; border-radius: 8px; gap: 8px }
.links a:hover { background: var(--soft); color: var(--accent) }
.layout { display: grid; min-height: 0; flex: 1; grid-template-columns: minmax(0,1fr) 22px min(var(--panel),100% - 455px); grid-template-rows: minmax(0,1fr) }
.main { min-width: 0; overflow: auto; scrollbar-width: thin }
.grip { display: grid; place-items: center; color: var(--muted); cursor: ew-resize; touch-action: none }
.grip:hover { color: var(--accent) }
.info { flex-wrap: wrap; gap: 6px 16px; padding: 14px 4px; color: var(--muted); font-size: 13px }
.owner { color: var(--text); font-weight: 600; font-size: 15px }
.percent { color: var(--accent); margin-left: auto }
.chapters { gap: 10px; overflow: auto; padding: 2px 0 10px; scrollbar-width: thin }
.chapters button {
  background: var(--card); border: 1px solid var(--line); padding: 9px 14px; text-align: left;
  max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: none; border-radius: 12px; font-size: 14px;
}
.chapters time { display: block; color: var(--muted); font-variant-numeric: tabular-nums; font-size: 12px; margin-bottom: 2px }
.chapters button:is(.current,:hover), .chapters button.current time { background: var(--soft); color: var(--accent); border-color: color-mix(in srgb,var(--accent) 40%,transparent) }
.state { flex: 1; justify-content: center; flex-direction: column; color: var(--muted); gap: 12px }
.state button { color: var(--accent); gap: 6px }
@media (max-width: 850px) {
  .watch { padding: 0; background: var(--card) }
  header { height: 50px; gap: 1px; padding: 0 6px }
  h1 { font-size: 15px; margin-inline: 2px 6px }
  header :deep(.watch-action svg) { width: 18px; height: 18px }
  .layout { display: flex; flex-direction: column }
  .main { flex: none; overflow: visible }
  .grip, .info, .chapters { display: none }
  .layout :deep(.study) { flex: 1 }
}
@media (max-width: 850px) and (max-height: 500px) and (orientation: landscape) {
  .layout { display: grid; grid-template-columns: 55% 45% }
  .main { align-self: center }
}
</style>

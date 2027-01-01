<script setup lang="ts">
import { computed } from 'vue'
import { Activity, AlertTriangle, ArrowRight, BookOpenCheck, Star, ChevronRight, CircleCheck, CircleHelp, Clapperboard, History, NotebookPen, Play, Plus, Radio, Video } from 'lucide-vue-next'
import { api, duration, historyOf, useData, watchUrl, type Config, type Health, type Job, type Note, type Question, type Room, type Video as Recording } from '../api'
import { engineName, engineVersion, needsAttention } from '../recorder'
import LoadState from '../LoadState.vue'
import VideoTile from '../VideoTile.vue'
defineProps<{ params: URLSearchParams }>()

const { data, error, busy, refresh, mutate } = useData(async () => {
  const [videos, rooms, jobs, notes, questions, health, config] = await Promise.all([
    api<Recording[]>('videos'), api<Room[]>('rooms').catch(() => null), api<Job[]>('jobs'), api<Note[]>('notes'),
    api<Question[]>('questions'), api<Health>('status'), api<Config>('settings'),
  ])
  return { videos, rooms, jobs, notes, questions, health, config }
}, 30000)

const counts = computed(() => {
  const rooms = data.value?.rooms
  if (!rooms) return null
  return {
    total: rooms.length,
    live: rooms.filter(r => r.live).length,
    recording: rooms.filter(r => r.recording).length,
    auto: rooms.filter(r => r.auto).length,
    attention: rooms.filter(needsAttention).length,
  }
})
const roomTip = computed(() => {
  const c = counts.value
  if (!c) return '暂时无法获取直播间状态'
  if (!c.total) return '添加直播间，开播后自动录制'
  return c.auto ? `${c.auto} 个直播间已开启自动录制` : '所有直播间均已关闭自动录制'
})
const recent = computed(() => historyOf(data.value?.videos || []).find(v => v.src && v.progress < v.duration - 3))
const stats = computed(() => {
  const d = data.value!
  return [
    { path: 'library', icon: Clapperboard, label: '全部录播', value: d.videos.length },
    { path: 'study', icon: CircleHelp, label: '问答', value: d.questions.length },
    { path: 'study?tab=notes', icon: NotebookPen, label: '我的笔记', value: d.notes.length },
    { path: 'study?tab=favorites', icon: Star, label: '我的收藏', value: d.videos.filter(v => v.favorite).length },
  ]
})
const job = computed(() => data.value?.jobs.find(j => j.status === 'running') || data.value?.jobs.find(j => j.status !== 'done'))
const summary = computed(() => data.value?.videos.filter(v => v.summary && v.src).slice(0, 3))
const materials = computed(() => {
  const { config, health } = data.value!
  if (!config.transcribe) return '已关闭自动转写和总结'
  if (!health.whisper || (config.ai && !health.model)) return '检查本地模型状态'
  return config.ai ? '转写字幕，提炼重点与问答' : '仅生成字幕和文稿'
})
function favorite(v: Recording) {
  mutate(() => api('videos/' + encodeURIComponent(v.id), 'PATCH', { favorite: !v.favorite }))
}
</script>

<template>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div v-if="data" class="dashboard">
      <section class="welcome">
        <div class="panel overview">
          <div class="between heading">
            <h1 class="row"><Radio :size="21" />直播间概览</h1>
            <a v-if="counts?.total === 0" class="btn" href="#/rooms"><Plus :size="16" />添加直播间</a>
            <a v-else class="btn" href="#/rooms">管理直播间<ArrowRight :size="16" /></a>
          </div>
          <p class="muted detail">{{ roomTip }}</p>
          <a v-if="counts?.attention" href="#/rooms" class="link monitor-alert"><AlertTriangle :size="14" />{{ counts.attention }} 个直播间需要检查</a>
          <dl class="metrics">
            <div><dt>直播间总数</dt><dd>{{ counts?.total ?? '—' }}</dd></div>
            <div><dt>直播中</dt><dd :class="{ active: counts?.live }">{{ counts?.live ?? '—' }}</dd></div>
            <div><dt>录制中</dt><dd :class="{ active: counts?.recording }">{{ counts?.recording ?? '—' }}</dd></div>
          </dl>
        </div>
        <div class="panel overview">
          <h2>学习概览</h2>
          <div class="stats">
            <a v-for="s in stats" :key="s.path" :href="'#/' + s.path">
              <span class="row"><component :is="s.icon" :size="17" />{{ s.label }}</span>
              <strong>{{ s.value }}</strong>
            </a>
          </div>
        </div>
      </section>
      <section v-if="recent" class="panel resume">
        <a class="row grow" :href="watchUrl(recent.id)">
          <span class="play"><Play fill="currentColor" :size="17" /></span>
          <div class="grow">
            <div class="link">继续观看 · {{ duration(recent.progress) }} / {{ duration(recent.duration) }}</div>
            <h3 class="cut">{{ recent.title }}</h3>
          </div>
        </a>
        <a href="#/library?tab=history" class="icon" aria-label="播放历史" title="播放历史"><History /></a>
      </section>
      <div class="lower">
        <section class="grow">
          <div class="between section-head">
            <h2 class="row"><Video :size="21" />最近录播</h2>
            <a href="#/library" class="link">视频库<ChevronRight :size="16" /></a>
          </div>
          <div v-if="data.videos.length" class="tiles">
            <VideoTile v-for="v in data.videos.slice(0, 6)" :key="v.id" :video="v" :busy="busy" @favorite="favorite" />
          </div>
          <div v-else class="panel empty reel">
            <Clapperboard aria-hidden="true" />
            <h3>{{ job && ['failed', 'review'].includes(job.status) ? '有任务需要检查' : job ? '录播正在整理中' : '还没有录播' }}</h3>
            <p class="muted">视频处理完成后，可在这里回看直播。</p>
            <a href="#/jobs" class="link">查看处理任务<ArrowRight :size="15" /></a>
          </div>
        </section>
        <section>
          <div class="between section-head">
            <h2 class="row"><BookOpenCheck :size="21" />{{ summary?.length ? '近期摘要' : '学习资料' }}</h2>
            <a href="#/study" class="link">学习中心<ChevronRight :size="16" /></a>
          </div>
          <div v-if="summary?.length" class="panel summaries">
            <a v-for="v in summary" :key="v.id" :href="watchUrl(v.id)">
              <h3 class="cut">{{ v.title }}</h3><p class="muted clamp">{{ v.summary }}</p>
            </a>
          </div>
          <div v-else class="panel steps">
            <a v-for="(step, i) in [
              ['录制直播', counts?.recording ? `正在录制 ${counts.recording} 个直播间` : '管理直播间与画质', 'rooms'],
              ['整理视频', data.config.paused ? '任务队列已暂停' : job?.stage || (data.config.cut_silence ? '剪去静音，生成回放' : '保留完整时长，生成回放'), 'jobs'],
              ['字幕、文稿与总结', materials, 'settings']
            ]" :key="i" class="row" :href="'#/' + step[2]">
              <span>0{{ i + 1 }}</span>
              <div class="grow"><h3>{{ step[0] }}</h3><p class="small muted">{{ step[1] }}</p></div>
              <ChevronRight :size="16" />
            </a>
          </div>
        </section>
      </div>
      <a href="#/settings" class="status muted small row">
        <CircleCheck v-if="data.health.recorder" :size="15" /><Activity v-else :size="15" />
        {{ engineName(data.health) }}<span v-if="engineVersion(data.health)">v{{ engineVersion(data.health) }}</span> · {{ data.health.recorder ? '引擎已连接' : '引擎未连接' }}
        <span v-if="counts?.attention">· {{ counts.attention }} 个直播间需关注</span>
        <span>·</span>剩余空间 {{ data.health.free_gb.toFixed(1) }} GB
      </a>
    </div>
  </LoadState>
</template>

<style scoped>
.dashboard { display: grid; gap: 32px; grid-template-columns: minmax(0,1fr) }
.welcome, .lower { display: grid; grid-template-columns: minmax(0, 1.9fr) minmax(315px, 1fr); gap: 22px }
.lower > * { min-width: 0 }
.overview { display: flex; flex-direction: column }
.heading { flex-wrap: wrap }
.site .heading h1 { font-size: 21px }
.heading .btn { padding: 7px 13px }
.detail { margin-top: 4px }
.monitor-alert { margin-top: 8px }
.metrics { display: grid; grid-template-columns: repeat(3,1fr); margin: auto 0 0; padding-top: 27px }
.metrics div + div { border-left: 1px solid var(--line); padding-left: 20% }
.metrics dt { font-size: 14px; color: var(--muted) }
.metrics dd { margin: 6px 0 0; font: 600 35px/1.1 Arial,sans-serif }
.metrics .active, .stats svg, h1 svg, h2 svg, .status svg { color: var(--accent) }
.stats { display: grid; grid-template-columns: repeat(2, 1fr); margin-top: 17px; gap: 16px 12px }
.stats a { display: flex; flex-direction: column; align-items: flex-start }
.stats a:hover strong { color: var(--accent) }
.stats span { font-size: 14px; color: var(--muted); gap: 6px }
.stats strong { margin-top: 3px; font: 600 23px/1.2 Arial,sans-serif }
.site .resume { display: flex; align-items: center; padding: 15px 20px; gap: 12px }
.play { background: var(--primary); color: white; border-radius: 50%; width: 37px; height: 37px; display: grid; place-items: center; margin-right: 5px }
.site .reel, .site .steps { min-height: 260px }
.site .reel { padding: 26px }
.site .reel > svg { color: var(--muted); stroke-width: 1.4 }
.reel .link { margin-top: 6px }
.steps { display: grid; align-content: space-between }
.steps a { gap: 16px; padding-block: 12px }
.steps a:first-child { padding-top: 0 }
.steps a:last-child { padding-bottom: 0 }
.steps a + a { border-top: 1px solid var(--line) }
.steps span { font: 500 14px/1.5 monospace; color: var(--accent) }
.steps svg { color: var(--muted) }
.steps a:hover h3, .summaries a:hover h3 { color: var(--accent) }
.steps p, .summaries p { margin-top: 3px }
.summaries a { display: block }
.summaries a + a { border-top: 1px solid var(--line); margin-top: 15px; padding-top: 15px }
.status { justify-self: center; flex-wrap: wrap; justify-content: center }
@media (max-width: 880px) {
  .welcome, .lower { grid-template-columns: minmax(0,1fr) }
  .stats { grid-template-columns: repeat(4,1fr); margin: 0; gap: 5px }
  .overview h2 { display: none }
  .site .overview:nth-child(2) { padding: 15px 7px }
  .stats a { align-items: center }
  .site .steps { min-height: auto }
  .dashboard, .lower { gap: 22px }
  .welcome { gap: 14px }
}
@media (max-width: 600px) {
  .site .heading h1 { font-size: 18px }
  .heading .btn { font-size: 13px; padding: 6px 10px }
  .metrics { padding-top: 18px }
  .metrics dt, .site .detail { font-size: 13px }
  .metrics dd { font-size: 27px }
  .stats span { font-size: 12px }
  .stats svg, .heading h1 svg { display: none }
  .stats strong { font-size: 21px }
  .site .reel { min-height: auto }
  .site .resume { padding: 13px 12px; gap: 5px }
  .resume .link, .site .status { font-size: 12px }
  .site .status { gap: 5px }
}
</style>

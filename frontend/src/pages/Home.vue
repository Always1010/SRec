<script setup lang="ts">
import { computed } from 'vue'
import { ArrowRight, BookOpenCheck, Star, ChevronRight, CircleCheck, CircleHelp, Clapperboard, History, NotebookPen, Play, Plus, Video } from 'lucide-vue-next'
import { api, duration, historyOf, useData, watchUrl, type Config, type Health, type Job, type Note, type Question, type Room, type Video as Recording } from '../api'
import LoadState from '../LoadState.vue'
import VideoTile from '../VideoTile.vue'
import desk from '../desk.svg'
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
  if (!rooms || !data.value?.health.recorder) return null
  return {
    total: rooms.length,
    live: rooms.filter(r => r.live).length,
    recording: rooms.filter(r => r.recording).length,
    auto: rooms.filter(r => r.auto).length,
  }
})
const roomTip = computed(() => {
  const c = counts.value
  if (!data.value?.health.recorder) return '录播服务未连接'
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
function favorite(v: Recording) {
  mutate(() => api('videos/' + encodeURIComponent(v.id), 'PATCH', { favorite: !v.favorite }))
}
</script>

<template>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div v-if="data" class="dashboard">
      <section class="welcome">
        <div class="hero">
          <img :src="desk" alt="" />
          <div class="intro">
            <h1>直播间概览</h1>
            <p class="detail" :class="{ warn: !counts }">{{ roomTip }}</p>
            <dl class="metrics">
              <div><dt>直播间总数</dt><dd>{{ counts?.total ?? '—' }}</dd></div>
              <div><dt :class="{ live: counts?.live }">直播中</dt><dd>{{ counts?.live ?? '—' }}</dd></div>
              <div><dt :class="{ recording: counts?.recording }">录制中</dt><dd>{{ counts?.recording ?? '—' }}</dd></div>
            </dl>
            <a v-if="!data.health.recorder" class="btn" href="#/settings">查看服务状态<ArrowRight :size="17" /></a>
            <a v-else-if="counts?.total === 0" class="btn" href="#/rooms"><Plus :size="17" />添加直播间</a>
            <a v-else class="btn" href="#/rooms">管理直播间<ArrowRight :size="17" /></a>
          </div>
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
            <svg viewBox="0 0 128 92" aria-hidden="true">
              <ellipse cx="63" cy="82" rx="47" ry="5" fill="currentColor" opacity=".12"/>
              <rect x="31" y="12" width="80" height="53" rx="10" transform="rotate(11 71 38)" fill="#b6e7d9"/>
              <g transform="rotate(-6 60 48)">
                <rect x="17" y="21" width="83" height="55" rx="9" fill="var(--card)" stroke="#65baab" stroke-width="3"/>
                <path d="M25 30h66M25 67h66" stroke="#65baab" stroke-width="5" stroke-dasharray="6 6"/>
                <path d="M53 37v23l18-12Z" fill="#28a68e"/>
              </g>
              <path d="m18 6 3 8 8 3-8 3-3 8-3-8-8-3 8-3zM112 54l3 7 6 2-6 3-3 7-2-7-7-3 7-2z" fill="#f2b74b"/>
            </svg>
            <h3>{{ job && ['failed', 'review'].includes(job.status) ? '有任务需要检查' : job ? '录播正在整理中' : '还没有录播' }}</h3>
            <p class="muted">视频处理完成后，可以在这里回看直播、查看文稿和总结。</p>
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
              ['整理视频', data.config.paused ? '任务队列已暂停' : job?.stage || '剪去静音，校准弹幕时间', 'jobs'],
              ['生成文稿与总结', !data.config.ai ? '仅转写字幕与文稿' : !data.health.whisper || !data.health.model ? '检查本地模型状态' : '转写字幕，提炼重点与问答', 'settings']
            ]" :key="i" class="row" :href="'#/' + step[2]">
              <span>0{{ i + 1 }}</span>
              <div class="grow"><h3>{{ step[0] }}</h3><p class="small muted">{{ step[1] }}</p></div>
              <ChevronRight :size="16" />
            </a>
          </div>
        </section>
      </div>
      <a href="#/settings" class="status muted small row">
        <CircleCheck v-if="data.health.recorder" :size="15" />{{ data.health.recorder ? '录播服务已连接' : '录播服务未连接' }}
        <span>·</span>剩余空间 {{ data.health.free_gb.toFixed(1) }} GB
      </a>
    </div>
  </LoadState>
</template>

<style scoped>
.dashboard { display: grid; gap: 30px; grid-template-columns: minmax(0,1fr) }
.welcome, .lower { display: grid; grid-template-columns: minmax(0, 2.2fr) minmax(300px, 1fr); gap: 24px }
.lower > * { min-width: 0 }
.hero { background: linear-gradient(113deg,#e2f8ee 2%,#caf3e5 56%,#a2e3d4); border: 1px solid #b5e7d8; position: relative; isolation: isolate; border-radius: 20px; overflow: hidden; color: #123d37; display: flex; align-items: center; min-height: 285px }
.hero img { position: absolute; right: 1%; top: 50%; transform: translateY(-50%); width: 52%; z-index: -1 }
.intro { padding: 28px 0 28px 36px; width: 49% }
.site .hero h1 { font-weight: 800; font-size: clamp(28px,2.5vw,35px); letter-spacing: -.02em }
.detail, .metrics dt { color: #375f58; font-size: 14px }
.detail { margin-top: 4px }
.detail.warn { color: var(--warning) }
.metrics { display: flex; margin: 21px 0 24px; width: 100%; max-width: 325px; justify-content: space-between }
.metrics div { flex: 1; text-align: center }
.metrics div:first-child { flex: none; padding-right: 9% }
.metrics div + div { border-left: 1px solid #44877340 }
.metrics dt { white-space: nowrap }
.metrics dd { margin: 4px 0 0; font: 700 30px/1.1 Arial,sans-serif }
.metrics :is(.live, .recording)::before { content: ''; display: inline-block; vertical-align: 2px; background: var(--accent); width: 7px; height: 7px; border-radius: 50%; margin-right: 6px }
.metrics .recording::before { background: #ef5555 }
:root[data-theme="dark"] .hero { background: linear-gradient(110deg,#183e3c,#235e52); color: var(--text); border-color: #33685f }
:root[data-theme="dark"] .hero :is(.detail:not(.warn), dt) { color: #b9ecdf }
:root[data-theme="dark"] .metrics div + div { border-color: #b9ecdf40 }
:root[data-theme="dark"] .hero img { filter: brightness(.83) }
.overview { display: flex; flex-direction: column }
.stats { display: grid; grid-template-columns: repeat(2, 1fr); flex: 1; margin-top: 16px; gap: 14px }
.stats a { padding: 12px 16px; border-radius: 12px; background: var(--bg); display: flex; flex-direction: column; justify-content: center }
.stats a:hover { background: var(--soft) }
.stats span { font-size: 14px; color: var(--muted); gap: 6px }
.stats strong { margin-top: 5px; font: 700 27px/1.2 Arial,sans-serif }
.stats svg, h2 svg, .status svg { color: var(--accent) }
.stats a:nth-child(2) svg { color: #7584db }
.stats a:nth-child(3) svg { color: #5d9cbd }
.stats a:nth-child(4) svg { color: #dfa130 }
.site .resume { display: flex; align-items: center; padding: 15px 20px; gap: 12px }
.play { background: var(--accent); color: var(--card); border-radius: 50%; width: 37px; height: 37px; display: grid; place-items: center; margin-right: 5px }
.site .reel, .site .steps { min-height: 267px }
.site .reel { padding: 26px }
.site .reel > svg { width: 104px; height: 76px; margin-bottom: 3px }
.reel .link { margin-top: 8px }
.steps { display: grid; align-content: space-around; gap: 14px }
.steps a { gap: 14px }
.steps span { font: 700 15px/38px monospace; width: 38px; text-align: center; border-radius: 12px; color: var(--accent); background: var(--soft) }
.steps a:nth-child(2) span { background: #e8f1ff; color: #3e68a4 }
.steps a:nth-child(3) span { background: #fff0d9; color: #9f620b }
.steps svg { color: var(--muted) }
.steps a:hover h3, .summaries a:hover h3 { color: var(--accent) }
.steps p, .summaries p { margin-top: 3px }
.summaries a { display: block }
.summaries a + a { border-top: 1px solid var(--line); margin-top: 15px; padding-top: 15px }
.status { justify-self: center }
@media (max-width: 1040px) {
  .intro { padding-left: 23px }
  .welcome, .lower { gap: 17px }
  .stats a { padding: 10px }
}
@media (max-width: 880px) {
  .welcome, .lower { grid-template-columns: minmax(0,1fr) }
  .stats { grid-template-columns: repeat(4,1fr); margin: 0; gap: 5px }
  .overview h2 { display: none }
  .site .overview { padding: 13px 7px }
  .stats a { align-items: center; background: transparent; padding: 4px }
  .steps { min-height: auto!important }
  .dashboard, .lower { gap: 22px }
}
@media (max-width: 600px) {
  .hero { min-height: 226px }
  .hero img { width: 46%; right: -2% }
  .intro { width: 57%; padding: 20px 0 20px 18px }
  .site .hero h1 { font-size: 25px }
  .hero .detail, .metrics dt { font-size: 12px }
  .metrics { margin: 17px 0 19px }
  .metrics div:first-child { padding-right: 6% }
  .metrics dd { font-size: 24px }
  .metrics :is(.live, .recording)::before { width: 5px; height: 5px; margin-right: 3px }
  .hero .btn { font-size: 13px; padding: 7px 12px }
  .stats span { font-size: 12px; gap: 3px }
  .stats svg { display: none }
  .stats strong { font-size: 22px }
  .site .reel { min-height: auto }
}
@media (max-width: 420px) {
  .intro { width: 100%; padding: 20px }
  .site .resume { padding: 13px 12px; gap: 5px }
  .resume .link { font-size: 12px }
  .hero img { width: 36%; right: 1%; top: 20% }
  .metrics { max-width: none; margin-top: 23px }
  .metrics div:first-child { flex: 1; padding-right: 0 }
}
</style>

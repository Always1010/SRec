<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ListChecks, Pause, Play, RefreshCw, RotateCw } from 'lucide-vue-next'
import { api, date, useData, watchUrl, type Job, type Config } from '../api'
import LoadState from '../LoadState.vue'

defineProps<{ params: URLSearchParams }>()
const { data, error, busy, refresh, mutate } = useData(async () => {
  const [jobs, config] = await Promise.all([api<Job[]>('jobs'), api<Config>('settings')])
  return { jobs, paused: config.paused }
}, 5000)
const tabs = [
  { name: '全部', states: [] as string[] },
  { name: '队列中', states: ['running', 'queued'] },
  { name: '待处理', states: ['failed', 'review'] },
  { name: '已完成', states: ['done'] },
]
const labels = { queued: '排队中', running: '进行中', review: '待检查', done: '已完成', failed: '失败' }
const tab = ref(tabs[0])
const jobs = computed(() => data.value?.jobs.filter(j => !tab.value.states.length || tab.value.states.includes(j.status)))
const modes = reactive<Record<string, string>>({})
function pause(paused: boolean) {
  mutate(() => api('settings', 'PATCH', { paused }))
}
function selectedMode(job: Job) {
  if (!job.video_id) return 'all'
  const mode = modes[job.id]
  if (mode === 'all' && !job.originals_removed) return 'all'
  if (mode === 'subtitle' || !job.has_transcript) return 'subtitle'
  return 'summary'
}
function retry(job: Job) {
  const mode = selectedMode(job)
  mutate(async () => {
    await api('jobs/' + encodeURIComponent(job.id) + '/retry', 'POST', { mode })
    delete modes[job.id]
    tab.value = tabs[1]
  })
}
</script>

<template>
  <div class="page-head between">
    <h1>处理任务</h1>
    <div class="row">
      <button class="icon" title="刷新任务" aria-label="刷新任务" :disabled="busy" @click="refresh"><RefreshCw /></button>
      <button v-if="data" class="btn" :class="{light:!data.paused}" :disabled="busy" @click="pause(!data.paused)">
        <Play v-if="data.paused" :size="15" /><Pause v-else :size="15" />
        {{ data.paused ? '恢复队列' : '暂停队列' }}
      </button>
    </div>
  </div>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <p v-if="data?.paused" class="panel warn section-head">已暂停处理。正在执行的任务会在下次进度更新时停止，恢复队列后重新执行。直播录制不受影响。</p>
    <div class="tabs section-head">
      <button v-for="t in tabs" :key="t.name" :class="{ active: tab.name === t.name }" @click="tab = t">{{ t.name }}</button>
    </div>
    <div v-if="!jobs?.length" class="panel empty">
      <ListChecks /><h3>{{ tab.states.length ? '这一分类下没有任务' : '还没有处理任务' }}</h3>
      <p v-if="!tab.states.length" class="muted">录制结束，文件写入完成后，这里会显示视频、字幕和总结的处理进度。</p>
      <a href="#/rooms" class="link">查看直播监控</a>
    </div>
    <div v-else class="stack">
      <article v-for="job in jobs" :key="job.id" class="panel">
        <div class="between">
          <h3 class="grow">{{ job.title || job.owner }}</h3>
          <span class="tag" :class="{active:['done','running'].includes(job.status),warn:job.status === 'review',error:job.status === 'failed'}">{{ labels[job.status] }}</span>
        </div>
        <p class="muted small">{{ job.owner }} · 更新于 {{ date(job.updated_at) }}</p>
        <div class="between stage small">
          <span>{{ job.stage }}</span>
          <span>{{ job.progress }}%</span>
        </div>
        <progress :value="job.progress" max="100" aria-label="处理进度" />
        <p v-if="job.error" class="error small">{{ job.error }}</p>
        <div class="actions controls">
          <a v-if="job.video_id" class="link" :href="watchUrl(job.video_id)"><Play :size="14" />观看录播</a>
          <div v-if="['done','failed','review'].includes(job.status) && (job.video_id || !job.originals_removed)" class="row">
            <select :value="selectedMode(job)" aria-label="处理内容" @change="modes[job.id] = ($event.target as HTMLSelectElement).value">
              <option v-if="job.video_id" value="subtitle">{{ job.has_transcript ? '重新生成' : '生成' }}字幕和文稿</option>
              <option v-if="job.video_id" value="summary" :disabled="!job.has_transcript">{{ job.has_transcript ? '生成 AI 总结' : 'AI 总结需先生成文稿' }}</option>
              <option v-if="!job.originals_removed" value="all">从原视频重试</option>
            </select>
            <button class="btn light" :disabled="busy" @click="retry(job)">
              <template v-if="selectedMode(job) === 'all'"><RotateCw :size="15" />重试</template>
              <template v-else><Play :size="15" />开始</template>
            </button>
          </div>
        </div>
      </article>
    </div>
  </LoadState>
</template>

<style scoped>
.stage { margin: 18px 0 6px }
progress { display: block; appearance: none; background: var(--line); color: var(--accent); width: 100%; height: 7px; border: none; border-radius: 10px; overflow: hidden }
progress::-webkit-progress-bar { background: var(--line) }
progress::-webkit-progress-value { background: var(--accent) }
progress::-moz-progress-bar { background: var(--accent) }
article p { margin-top: 7px }
article span.error { color: var(--danger) }
article span.warn { color: var(--warning) }
.controls:not(:empty) { margin-top: 16px }
.controls > div { margin-left: auto; max-width: 100% }
.controls .btn { flex: none }
@media(max-width: 420px) {
  .controls > div { margin-left: 0 }
  .site .tabs > button { padding-inline: 8px }
}
</style>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { BookOpenCheck, ChevronDown, Trash2 } from 'lucide-vue-next'
import { api, date, useData, type Note, type Question, type Video } from '../api'
import LoadState from '../LoadState.vue'
import Moment from '../Moment.vue'
import VideoTile from '../VideoTile.vue'

const props = defineProps<{ params: URLSearchParams }>()
const tabs = [
  { id: 'questions', name: '问答', empty: '生成总结后，文稿中的问答和观众提问会汇集在这里。' },
  { id: 'notes', name: '我的笔记', empty: '观看录播时记下的笔记会按时间汇集在这里。' },
  { id: 'favorites', name: '我的收藏', empty: '点击录播上的星标，收藏想重看的视频。' },
  { id: 'tags', name: '主题标签', empty: '总结中的标签会自动按主题归类。' },
]
const tab = computed(() => tabs.find(t => t.id === props.params.get('tab')) || tabs[0])
const query = ref('')
const { data, error, busy, refresh, mutate } = useData(async () => {
  if (tab.value.id === 'questions') return { questions: await api<Question[]>('questions') }
  if (tab.value.id === 'notes') return { notes: await api<Note[]>('notes') }
  return { videos: await api<Video[]>('videos') }
})
const matches = (s: string) => s.toLowerCase().includes(query.value.trim().toLowerCase())
const questions = computed(() => data.value?.questions?.filter(q => matches([q.title, q.question, q.answer, q.owner].join(' '))))
const notes = computed(() => data.value?.notes?.filter(n => matches(n.text + ' ' + n.title)))
const favorites = computed(() => data.value?.videos?.filter(v => v.favorite && matches([v.title, v.owner, ...v.tags].join(' '))))
const tags = computed(() => {
  const counts = new Map<string, number>()
  for (const v of data.value?.videos || []) {
    for (const tag of new Set(v.tags)) if (matches(tag)) counts.set(tag, (counts.get(tag) || 0) + 1)
  }
  return Array.from(counts).sort((a, b) => b[1] - a[1])
})
function remove(n: Note) {
  if (confirm('确定永久删除这条笔记？')) mutate(() => api('notes/' + encodeURIComponent(n.id), 'DELETE'))
}
function unstar(v: Video) {
  mutate(() => api('videos/' + encodeURIComponent(v.id), 'PATCH', { favorite: false }))
}
</script>

<template>
  <h1 class="page-head">学习中心</h1>
  <div class="between section-head filters">
    <div class="tabs">
      <a v-for="t in tabs" :key="t.id" :class="{ active: tab.id === t.id }" :href="'#/study?tab=' + t.id">{{ t.name }}</a>
    </div>
    <input v-model="query" type="search" class="field" :placeholder="'筛选' + tab.name" :aria-label="'筛选' + tab.name">
  </div>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div v-if="questions?.length" class="stack">
      <article v-for="(q, i) in questions" :key="q.video_id + '-' + i" class="panel">
        <details>
          <summary class="row">
            <span class="tag active">问</span>
            <strong class="grow">{{ q.question }}</strong>
            <ChevronDown :size="18" />
          </summary>
          <div class="answer">
            <span v-if="q.source" class="small muted">{{ q.answer ? '文稿摘录' : q.source }}<template v-if="q.answer && q.source !== q.answer"> · {{ q.source }}</template></span>
            <p>{{ q.answer || '尚未确认是否有答复，可点击下方时间回看。' }}</p>
          </div>
        </details>
        <Moment :item="q" />
      </article>
    </div>
    <div v-else-if="notes?.length" class="stack">
      <article v-for="note in notes" :key="note.id" class="panel">
        <div class="between">
          <time class="muted small">{{ date(note.created_at) }}</time>
          <button class="icon" title="删除笔记" aria-label="删除笔记" :disabled="busy" @click="remove(note)"><Trash2 /></button>
        </div>
        <p>{{ note.text }}</p>
        <Moment :item="note" />
      </article>
    </div>
    <div v-else-if="tab.id === 'favorites' && favorites?.length" class="tiles">
      <VideoTile v-for="v in favorites" :key="v.id" :video="v" :busy="busy" @favorite="unstar" />
    </div>
    <div v-else-if="tab.id === 'tags' && tags.length" class="actions panel">
      <a v-for="[tag, count] in tags" :key="tag" class="btn light" :href="'#/library?tag=' + encodeURIComponent(tag)">
        # {{ tag }}<span class="tag active">{{ count }}</span>
      </a>
    </div>
    <div v-else class="panel empty">
      <BookOpenCheck />
      <h3>{{ query ? '没有匹配的内容' : tab.empty }}</h3>
      <button v-if="query" class="link" @click="query = ''">清除筛选条件</button>
      <a v-else class="link" href="#/library">浏览视频库</a>
    </div>
  </LoadState>
</template>

<style scoped>
.filters { flex-wrap: wrap }
summary { cursor: pointer; list-style: none }
summary::-webkit-details-marker { display: none }
details[open] summary svg { transform: rotate(180deg) }
.answer { margin-top: 15px; border-left: 3px solid var(--accent); padding: 10px 16px; background: var(--bg); border-radius: 4px 10px 10px 4px }
p { white-space: pre-wrap; line-height: 1.9 }
@media(max-width: 600px) {
  .filters .tabs { font-size: 13px; gap: 2px }
  .filters .tabs a { padding: 7px }
  .filters input { width: 100% }
}
</style>

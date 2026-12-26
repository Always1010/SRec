<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { SearchX } from 'lucide-vue-next'
import { api, useData, type Hit } from '../api'
import LoadState from '../LoadState.vue'
import Moment from '../Moment.vue'

const props = defineProps<{ params: URLSearchParams }>()
const query = props.params.get('q')?.trim() || ''
const danmaku = ref(false)
const kind = ref('')
const { data, error, refresh } = useData(() => api<Hit[]>('search?' + new URLSearchParams({ q: query, danmaku: String(danmaku.value) })))
watch(danmaku, () => { kind.value = ''; refresh() })
const labels: Record<string, string> = { title: '标题', segment: '文稿', summary: '总结', question: '问答', note: '笔记', chapter: '章节', tag: '标签', danmaku: '弹幕' }
const kinds = computed(() => [...new Set(data.value?.map(hit => hit.kind))])
const results = computed(() => data.value?.filter(hit => !kind.value || hit.kind === kind.value))

// Split into text nodes to keep both search terms and transcripts inert.
const words = query.split(/\s+/).filter(Boolean).slice(0, 6)
const pattern = new RegExp('(' + words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'gi')
</script>

<template>
  <div class="page-head between">
    <h1>搜索结果</h1>
    <label class="row muted"><input v-model="danmaku" type="checkbox">包含弹幕</label>
  </div>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <p class="muted section-head">“{{ query }}” · {{ results?.length }} 条结果</p>
    <div v-if="kinds.length" class="tabs section-head">
      <button :class="{ active: !kind }" @click="kind = ''">全部</button>
      <button v-for="k in kinds" :key="k" :class="{ active: kind === k }" @click="kind = k">{{ labels[k] || k }}</button>
    </div>
    <div v-if="results?.length" class="stack">
      <article v-for="(hit, i) in results" :key="i" class="panel">
        <div class="row muted small"><span class="tag active">{{ labels[hit.kind] || hit.kind }}</span>{{ hit.owner }}</div>
        <p><template v-for="(piece, n) in hit.text.split(pattern)" :key="n"><mark v-if="n % 2">{{ piece }}</mark><template v-else>{{ piece }}</template></template></p>
        <Moment :item="hit" />
      </article>
    </div>
    <div v-else class="panel empty"><SearchX /><h3>没有找到相关内容</h3><p class="muted">试试更短的关键词，或勾选「包含弹幕」。</p></div>
  </LoadState>
</template>

<style scoped>
p { white-space: pre-wrap; margin-top: 10px }
mark { background: var(--soft); color: var(--accent); border-radius: 3px }
input { width: 17px; height: 17px; accent-color: var(--accent) }
</style>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { LibraryBig } from 'lucide-vue-next'
import { api, historyOf, useData, type Video } from '../api'
import LoadState from '../LoadState.vue'
import VideoTile from '../VideoTile.vue'

const props = defineProps<{ params: URLSearchParams }>()
const tabs = [
  { id: 'all', name: '全部录播', empty: '还没有录播' },
  { id: 'favorites', name: '我的收藏', empty: '还没有收藏的录播' },
  { id: 'history', name: '观看历史', empty: '还没有播放记录' },
]
const tab = computed(() => tabs.find(t => t.id === props.params.get('tab')) || tabs[0])
const { data, error, busy, refresh, mutate } = useData(() => api<Video[]>('videos'))
const owner = ref('')
const tag = ref(props.params.get('tag') || '')
const owners = computed(() => [...new Set(data.value?.map(v => v.owner))])
const tags = computed(() => [...new Set(data.value?.flatMap(v => v.tags))])
const videos = computed(() => {
  let list = data.value || []
  if (tab.value.id === 'favorites') list = list.filter(v => v.favorite)
  else if (tab.value.id === 'history') list = historyOf(list)
  return list.filter(v => (!owner.value || v.owner === owner.value) && (!tag.value || v.tags.includes(tag.value)))
})
function favorite(v: Video) {
  mutate(() => api('videos/' + encodeURIComponent(v.id), 'PATCH', { favorite: !v.favorite }))
}
</script>

<template>
  <div class="page-head between">
    <h1>视频库</h1>
    <span v-if="data" class="muted">{{ videos.length }} 场录播</span>
  </div>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div class="between section-head filters">
      <div class="tabs">
        <a v-for="t in tabs" :key="t.id" :class="{ active: tab.id === t.id }" :href="'#/library?tab=' + t.id">{{ t.name }}</a>
      </div>
      <div v-if="data?.length" class="row">
        <select v-model="owner" aria-label="按 UP 主筛选">
          <option value="">全部 UP 主</option>
          <option v-for="name in owners" :key="name">{{ name }}</option>
        </select>
        <select v-model="tag" aria-label="按标签筛选">
          <option value="">全部标签</option>
          <option v-for="name in tags" :key="name">{{ name }}</option>
        </select>
      </div>
    </div>
    <div v-if="videos.length" class="tiles">
      <VideoTile v-for="v in videos" :key="v.id" :video="v" :history="tab.id === 'history'" :busy="busy" @favorite="favorite" />
    </div>
    <div v-else class="panel empty">
      <LibraryBig />
      <h3>{{ owner || tag ? '没有匹配的录播' : tab.empty }}</h3>
      <button v-if="owner || tag" class="link" @click="owner = tag = ''">清除筛选条件</button>
      <a v-else-if="!data?.length" class="link" href="#/rooms">查看直播监控</a>
      <a v-else class="link" href="#/library">浏览全部录播</a>
    </div>
  </LoadState>
</template>

<style scoped>
.filters { flex-wrap: wrap }
.filters .row { max-width: 100% }
.filters select { max-width: 42vw }
</style>

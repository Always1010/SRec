<script setup lang="ts">
import { computed, ref } from 'vue'
import { Circle, ExternalLink, Plus, Radio, RefreshCw, Search, Square, Trash2 } from 'lucide-vue-next'
import { api, useData, type Room } from '../api'
import Quality from '../Quality.vue'
import Switch from '../Switch.vue'
import LoadState from '../LoadState.vue'

defineProps<{ params: URLSearchParams }>()
const room = ref('')
const query = ref('')
const filter = ref('all')
const filters = [
  { key: 'all', label: '全部' }, { key: 'live', label: '直播中' }, { key: 'recording', label: '录制中' },
]
const { data, error, busy, refresh, mutate } = useData(() => api<Room[]>('rooms'), 10000)
const multiple = computed(() => (data.value?.length || 0) > 1)
const visible = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return (data.value || []).filter(r => !multiple.value ||
    ((filter.value === 'all' || (filter.value === 'live' ? r.live : r.recording))
      && (r.name.toLowerCase().includes(keyword) || String(r.room_id).includes(keyword))))
})
function add() {
  if (!room.value.trim()) return
  mutate(async () => {
    await api('rooms', 'POST', { room: room.value.trim() })
    room.value = ''
    query.value = ''
    filter.value = 'all'
  })
}
function edit(r: Room, change: Partial<Room>) {
  mutate(() => api('rooms/' + r.room_id, 'PATCH', change))
}
function remove(r: Room) {
  if (confirm('停止监控「' + r.name + '」？已归档的录播会保留。')) {
    mutate(() => api('rooms/' + r.room_id, 'DELETE'))
  }
}
function record(r: Room) {
  if (r.recording && !confirm('确定停止本次录制？')) return
  mutate(() => api('rooms/' + r.room_id + (r.recording ? '/stop' : '/start'), 'POST'))
}
</script>

<template>
  <div class="between page-head">
    <h1>直播监控</h1>
    <button class="icon" title="刷新直播状态" aria-label="刷新直播状态" :disabled="busy" @click="refresh"><RefreshCw /></button>
  </div>
  <form class="panel add" @submit.prevent="add">
    <div class="row">
      <input v-model="room" :disabled="busy" class="field grow" maxlength="512" required placeholder="房间号、直播间或个人空间链接" aria-label="房间号、直播间链接、个人空间链接或 UID">
      <button class="btn" type="submit" :disabled="busy || !room.trim()"><Plus :size="18" />添加</button>
    </div>
    <p class="muted small">也可以输入 <code>UID:用户编号</code>。纯数字按直播间号识别，添加后默认自动录制。</p>
  </form>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div v-if="multiple" class="filters between">
      <div class="tabs" aria-label="直播间状态">
        <button v-for="item in filters" :key="item.key" :class="{active:filter===item.key}"
          :aria-pressed="filter === item.key" @click="filter=item.key">{{ item.label }}</button>
      </div>
      <label class="row field"><Search :size="16" /><input v-model="query" type="search" placeholder="搜索 UP 主或房间号" aria-label="搜索已添加的 UP 主或房间号"></label>
    </div>
    <div v-if="!data?.length" class="panel empty">
      <Radio /><h3>还没有监控的直播间</h3><p class="muted">在上方添加直播间，开播后即可自动录制。</p>
    </div>
    <div v-else-if="!visible.length" class="panel empty">
      <p class="muted">没有匹配的直播间</p>
      <button class="link" @click="query=''; filter='all'">查看全部</button>
    </div>
    <div v-else class="rooms">
      <article v-for="r in visible" :key="r.room_id" class="panel">
        <div class="row heading">
          <span class="avatar">{{ Array.from(r.name)[0] }}</span>
          <div class="grow">
            <h2 class="cut">{{ r.name }}</h2>
            <a class="room-link muted small" :href="'https://live.bilibili.com/' + r.room_id" target="_blank" rel="noopener noreferrer" :title="'在 B 站打开 ' + r.name + ' 的直播间'">房间号 {{ r.room_id }} <ExternalLink :size="12" /></a>
          </div>
          <span class="tag" :class="{active: r.live, recording: r.recording}"><Radio :size="15" />
            {{ r.recording ? '录制中' : r.live ? '直播中' : '未开播' }}
          </span>
        </div>
        <p class="cut muted">{{ r.title || '暂无直播标题' }}</p>
        <div class="between param">自动录制<Switch label="自动录制" :on="r.auto" :disabled="busy" @toggle="edit(r, { auto: $event })" /></div>
        <div class="between param">
          <span>保存弹幕 <span v-if="r.danmaku" class="muted small">{{ r.connected ? '已连接' : '未连接' }}</span></span>
          <Switch label="保存弹幕" :on="r.danmaku" :disabled="busy" @toggle="edit(r, { danmaku: $event })" />
        </div>
        <label class="between param">优先录制画质<Quality :value="r.quality" :disabled="busy" @change="edit(r, { quality: $event })" /></label>
        <div class="between controls">
          <button class="icon" :disabled="busy || r.recording" :title="r.recording ? '请先停止录制' : '移除直播间'" aria-label="移除直播间" @click="remove(r)"><Trash2 /></button>
          <button class="btn light" :disabled="busy || (!r.recording && !r.live)" @click="record(r)">
            <Square v-if="r.recording" class="error" :size="15" fill="currentColor" /><Circle v-else :size="15" />
            {{ r.recording ? '停止录制' : '手动录制' }}
          </button>
        </div>
      </article>
    </div>
  </LoadState>
</template>

<style scoped>
.room-link:hover { color: var(--accent) }
.room-link svg { vertical-align: -1px }
.filters { flex-wrap: wrap; margin-bottom: 18px; gap: 12px }
.filters label { color: var(--muted); min-width: 0 }
.filters input { min-width: 0; width: 100%; background: transparent; border: 0; outline: none; color: var(--text) }
.filters label:focus-within { border-color: var(--accent) }
@media(max-width: 560px) { .filters label { width: 100% } }
.add { margin-bottom: 20px }
.add .row { max-width: 660px }
.add p, article p { margin-top: 10px }
.rooms { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(350px,100%),1fr)); gap: 18px }
.heading { gap: 13px }
.avatar { display: grid; place-items: center; width: 47px; height: 47px; border-radius: 50%; background: var(--soft); color: var(--accent); font-size: 21px; font-weight: 700 }
.site .recording { color: var(--danger); background: var(--bg) }
.param { margin-top: 18px; font-size: 14px }
.controls { border-top: 1px solid var(--line); padding-top: 16px; margin-top: 18px }
@media(max-width: 480px) {
  .add .field, .add .btn { padding-inline: 10px; font-size: 13px }
}
</style>

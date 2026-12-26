<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Circle, ExternalLink, Plus, Radio, RefreshCw, Search, Square, Trash2 } from 'lucide-vue-next'
import { api, useData, type Health, type Platform, type Room } from '../api'
import Quality from '../Quality.vue'
import Switch from '../Switch.vue'
import LoadState from '../LoadState.vue'

defineProps<{ params: URLSearchParams }>()
const room = ref('')
const platform = ref<Platform>('bilibili')
const searching = ref(false)
const searchError = ref('')
type Result = Pick<Room, 'name' | 'room_id' | 'live' | 'title'>
const results = ref<Result[]>()
const source = computed<Platform>(() => /^(https?:\/\/)?live\.douyin\.com\//i.test(room.value.trim()) ? 'douyin' : platform.value)
const official = computed(() => source.value === 'douyin'
  ? 'https://www.douyin.com/search/' + encodeURIComponent(room.value.trim()) + '?type=user'
  : 'https://search.bilibili.com/upuser?keyword=' + encodeURIComponent(room.value.trim()))
const query = ref('')
const health = useData(() => api<Health>('status'), 30000)
watch([room, platform], () => {
  results.value = undefined
  searchError.value = ''
})
async function searchRooms() {
  if (!room.value.trim() || searching.value) return
  searching.value = true
  searchError.value = ''
  results.value = undefined
  try {
    results.value = await api<Result[]>('room-search', 'POST', { platform: source.value, query: room.value.trim() })
  } catch (e) {
    searchError.value = (e as Error).message
  } finally {
    searching.value = false
  }
}
function subscribed(item: Result) {
  return data.value?.some(r => source.value === r.platform && String(item.room_id) === String(r.room_id))
}
function route(r: Room) {
  return 'rooms/' + (r.platform === 'douyin' ? 'douyin/' : '') + encodeURIComponent(r.room_id)
}
function link(platform: Platform, id: Room['room_id']) {
  return (platform === 'douyin' ? 'https://live.douyin.com/' : 'https://live.bilibili.com/') + encodeURIComponent(id)
}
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
      && (r.name.toLowerCase().includes(keyword) || String(r.room_id).toLowerCase().includes(keyword) || (r.platform === 'douyin' ? '抖音' : 'b 站').includes(keyword))))
})
function add(value: string) {
  if (!room.value.trim()) return
  mutate(async () => {
    await api('rooms', 'POST', { room: value, platform: source.value })
    room.value = ''
    query.value = ''
    filter.value = 'all'
  })
}
function edit(r: Room, change: Partial<Room>) {
  mutate(() => api(route(r), 'PATCH', change))
}
function remove(r: Room) {
  if (confirm('停止监控「' + r.name + '」？已归档的录播会保留。')) {
    mutate(() => api(route(r), 'DELETE'))
  }
}
function record(r: Room) {
  if (r.recording && !confirm('确定停止本次录制？')) return
  mutate(() => api(route(r) + (r.recording ? '/stop' : '/start'), 'POST'))
}
</script>

<template>
  <div class="between page-head">
    <h1>直播监控</h1>
    <button class="icon" title="刷新直播状态" aria-label="刷新直播状态" :disabled="busy" @click="refresh"><RefreshCw /></button>
  </div>
  <form class="panel add" @submit.prevent="searchRooms">
    <div class="row lookup">
      <select v-model="platform" aria-label="直播平台" :disabled="busy || searching">
        <option value="bilibili">B 站</option>
        <option value="douyin">抖音</option>
      </select>
      <input v-model="room" :disabled="busy || searching" class="field grow" maxlength="512" required
        :placeholder="platform === 'douyin' ? '抖音号、昵称或直播间链接' : '昵称、房间号、UID 或链接'" aria-label="查找直播间">
      <button class="btn" type="submit" :disabled="busy || searching || !room.trim()"><Search :size="17" />{{ searching ? '查询中' : '搜索' }}</button>
      <button class="btn light" type="button" :disabled="busy || searching || !room.trim()" @click="add(room.trim())"><Plus :size="17" />直接添加</button>
    </div>
    <p class="muted small">{{ platform === 'douyin' ? '用抖音号或直播间链接直接添加。昵称搜索可能需要在抖音登录。' : '可直接添加房间号、直播间或个人空间链接。用户编号请写成 UID:数字。' }}</p>
    <div v-if="searchError || results" class="matches" aria-live="polite">
      <div v-if="searchError || !results?.length" class="between fallback">
        <span class="muted">{{ searchError || '没有找到匹配的直播间' }}</span>
        <a :href="official" target="_blank" rel="noopener noreferrer" class="link">去{{ source === 'douyin' ? '抖音' : 'B 站' }}搜索<ExternalLink :size="14" /></a>
      </div>
      <div v-for="item in results" :key="item.room_id" class="row match">
        <div class="grow">
          <a :href="link(source, item.room_id)" class="room-link" target="_blank" rel="noopener noreferrer">{{ item.name }} <ExternalLink :size="13" /></a>
          <div class="cut small muted">{{ item.live ? '直播中' : '未开播' }} · {{ item.room_id }} {{ item.title }}</div>
        </div>
        <button type="button" class="btn light" :disabled="busy || subscribed(item)" @click="add(String(item.room_id))">
          <Plus v-if="!subscribed(item)" :size="16" />{{ subscribed(item) ? '已监控' : '添加监控' }}
        </button>
      </div>
    </div>
  </form>
  <p v-if="health.data.value?.recorder === false" class="message">B 站录播服务未连接，暂时无法显示 B 站直播间。抖音监控独立运行。</p>
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div v-if="multiple" class="filters between">
      <div class="tabs" aria-label="直播间状态">
        <button v-for="item in filters" :key="item.key" :class="{active:filter===item.key}"
          :aria-pressed="filter === item.key" @click="filter=item.key">{{ item.label }}</button>
      </div>
      <label class="row field"><Search :size="16" /><input v-model="query" type="search" placeholder="筛选已添加的直播间" aria-label="按平台、昵称或房间号筛选"></label>
    </div>
    <div v-if="!data?.length" class="panel empty">
      <Radio /><h3>还没有监控的直播间</h3><p class="muted">在上方添加直播间，开播后即可自动录制。</p>
    </div>
    <div v-else-if="!visible.length" class="panel empty">
      <p class="muted">没有匹配的直播间</p>
      <button class="link" @click="query=''; filter='all'">查看全部</button>
    </div>
    <div v-else class="rooms">
      <article v-for="r in visible" :key="route(r)" class="panel">
        <div class="row heading">
          <span class="avatar">{{ Array.from(r.name)[0] }}</span>
          <div class="grow">
            <h2 class="cut">{{ r.name }}</h2>
            <a class="room-link muted small" :href="link(r.platform, r.room_id)" target="_blank" rel="noopener noreferrer" :title="'打开直播间'">{{ r.platform === 'douyin' ? '抖音' : 'B 站' }} · {{ r.room_id }} <ExternalLink :size="12" /></a>
          </div>
          <span class="tag" :class="{active: r.live, recording: r.recording}"><Radio :size="15" />
            {{ r.recording ? '录制中' : r.error ? '待重试' : r.live ? '直播中' : '未开播' }}
          </span>
        </div>
        <p v-if="r.error" role="status" class="warn small">{{ r.error }}</p>
        <p v-else class="cut muted">{{ r.title || '暂无直播标题' }}</p>
        <div class="between param">自动录制<Switch label="自动录制" :on="r.auto" :disabled="busy" @toggle="edit(r, { auto: $event })" /></div>
        <div class="between param">
          <span>最近检查</span>
          <span class="muted small">
            {{ r.platform === 'bilibili' ? '录播姬' : '抖音' }} ·
            <time v-if="r.checked" :datetime="r.checked" :title="r.checked.slice(0, 19).replace('T', ' ')">{{ r.checked.slice(11, 19) }}</time>
            <template v-else>等待检查</template>
          </span>
        </div>
        <div v-if="r.platform === 'bilibili'" class="between param">
          <span>保存弹幕 <span v-if="r.danmaku" class="muted small">{{ r.connected ? '已连接' : '未连接' }}</span></span>
          <Switch label="保存弹幕" :on="r.danmaku" :disabled="busy" @toggle="edit(r, { danmaku: $event })" />
        </div>
        <div v-else class="between param">保存弹幕<span class="muted small">暂不支持</span></div>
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
.lookup { max-width: 820px }
.lookup select { flex: none }
.matches { margin-top: 16px; max-height: 310px; overflow: auto }
.match, .fallback { border-top: 1px solid var(--line); padding-block: 11px }
.fallback { flex-wrap: wrap }
.match .room-link { font-weight: 600 }
@media (max-width: 660px) {
  .add .lookup { display: grid; grid-template-columns: auto minmax(0, 1fr) }
  .lookup .field { width: 100% }
  .lookup .btn { padding-inline: 8px }
}
.add p, article p { margin-top: 10px }
.rooms { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(350px,100%),1fr)); gap: 18px }
.heading { gap: 13px }
.avatar { display: grid; place-items: center; width: 47px; height: 47px; border-radius: 50%; background: var(--soft); color: var(--accent); font-size: 21px; font-weight: 700 }
.site .recording { color: white; background: var(--primary) }
.param { min-height: 24px; margin-top: 18px; font-size: 14px }
.controls { border-top: 1px solid var(--line); padding-top: 16px; margin-top: 18px }
@media(max-width: 480px) {
  .add .field, .add .btn { padding-inline: 10px; font-size: 13px }
}
</style>

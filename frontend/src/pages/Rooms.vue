<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Activity, AlertTriangle, Circle, ExternalLink, Plus, Radio, RefreshCw, Search, Square, Trash2 } from 'lucide-vue-next'
import { api, useData, type Health, type Platform, type Room } from '../api'
import { checkTime, danmakuState, engineName, engineVersion, needsAttention, recordingSize, recordingTime, roomState } from '../recorder'
import Quality from '../Quality.vue'
import Switch from '../Switch.vue'
import LoadState from '../LoadState.vue'

defineProps<{ params: URLSearchParams }>()
const room = ref('')
const platform = ref<Platform>('bilibili')
const modes = [
  { key: 'text', label: '昵称或链接' },
  { key: 'room', label: '房间号' },
  { key: 'uid', label: 'UID' },
] as const
const mode = ref<typeof modes[number]['key']>('text')
const input = computed(() => room.value.trim())
const numeric = computed(() => mode.value !== 'text')
const placeholder = computed(() => {
  if (platform.value === 'douyin') return '抖音号、昵称或直播间链接'
  if (mode.value === 'uid') return '输入 UP 主的数字 UID'
  if (mode.value === 'room') return '输入直播间号'
  return '昵称、直播间或个人空间链接'
})
const inputError = computed(() => {
  const value = input.value
  if (!value || platform.value !== 'bilibili') return ''
  if (!numeric.value) {
    return /^\d+$/.test(value) ? '请选择「房间号」或「UID」' : ''
  }
  const uid = mode.value === 'uid'
  if (!/^[1-9]\d*$/.test(value)) return (uid ? 'UID' : '房间号') + '应为不以 0 开头的纯数字'
  if (BigInt(value) > (uid ? 9223372036854775807n : 2147483647n)) {
    return uid ? 'UID 超出范围，请核对数字' : '房间号超出范围，若是用户编号请选择「UID」'
  }
  return ''
})
// Only raw input needs the UID marker. Search results already contain room IDs.
const lookupValue = computed(() => mode.value === 'uid' ? 'UID:' + input.value : input.value)
const searching = ref(false)
const searchError = ref('')
type Result = Pick<Room, 'name' | 'room_id' | 'live' | 'title'>
const results = ref<Result[]>()
const source = computed<Platform>(() => /^(https?:\/\/)?live\.douyin\.com\//i.test(input.value) ? 'douyin' : platform.value)
const canAdd = computed(() => numeric.value || source.value === 'douyin' ||
  /^(https?:\/\/)?((live|space)\.bilibili\.com\/|m\.bilibili\.com\/space\/)/i.test(input.value))
const official = computed(() => source.value === 'douyin'
  ? 'https://www.douyin.com/search/' + encodeURIComponent(input.value) + '?type=user'
  : 'https://search.bilibili.com/upuser?keyword=' + encodeURIComponent(input.value))
const query = ref('')
const health = useData(() => api<Health>('status'), 30000)
watch(platform, () => {
  mode.value = 'text'
  room.value = ''
})
watch([room, platform, mode], () => {
  results.value = undefined
  searchError.value = ''
})
async function searchRooms() {
  if (!input.value || inputError.value || searching.value || busy.value) return
  searching.value = true
  searchError.value = ''
  results.value = undefined
  try {
    results.value = await api<Result[]>('room-search', 'POST', { platform: source.value, query: lookupValue.value })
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
const platformFilter = ref('all')
const filters = [
  { key: 'all', label: '全部' }, { key: 'live', label: '直播中' }, { key: 'recording', label: '录制中' }, { key: 'attention', label: '需关注' },
]
const { data, error, busy, refresh, mutate, updatedAt: checkedAt } = useData(() => api<Room[]>('rooms'), 10000)
const counts = computed(() => ({
  total: data.value?.length ?? null,
  live: data.value?.filter(r => r.live).length ?? null,
  recording: data.value?.filter(r => r.recording).length ?? null,
  attention: data.value?.filter(needsAttention).length ?? null,
}))
const legacy = computed(() => health.data.value?.engine === 'legacy')
function refreshAll() { refresh(); health.refresh() }
const visible = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return (data.value || []).filter(r =>
    (platformFilter.value === 'all' || r.platform === platformFilter.value) &&
    (filter.value === 'all' || (filter.value === 'live' ? r.live : filter.value === 'recording' ? r.recording : needsAttention(r))) &&
    [r.name, r.title, String(r.room_id), r.platform === 'douyin' ? '抖音' : 'b 站'].some(v => v.toLowerCase().includes(keyword)))
})
function add(value: string) {
  if (!input.value || inputError.value || searching.value) return
  mutate(async () => {
    await api('rooms', 'POST', { room: value, platform: source.value })
    room.value = ''
    query.value = ''
    filter.value = 'all'
    platformFilter.value = 'all'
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
    <div><h1>直播监控</h1><p class="muted small">在这里单独设置各直播间的录制画质，或跟随<a class="link" href="#/settings">默认设置</a>。</p></div>
    <button class="icon" title="刷新直播状态" aria-label="刷新直播状态" :disabled="busy" @click="refreshAll"><RefreshCw /></button>
  </div>
  <section class="panel engine-overview" aria-label="录制引擎与直播间概览">
    <div class="between engine-heading">
      <div class="row">
        <Activity :size="21" class="engine-icon" />
        <div>
          <h2>{{ engineName(health.data.value) }} <span v-if="health.data.value && engineVersion(health.data.value)" class="muted small">v{{ engineVersion(health.data.value) }}</span></h2>
          <p class="muted small">{{ legacy ? '兼容回退模式 · B 站录播姬与抖音独立采集' : health.data.value ? '独立录制服务 · B 站 / 抖音' : '正在获取引擎状态' }}</p>
        </div>
      </div>
      <a href="#/settings" class="tag" :class="{active: health.data.value?.recorder}">
        <span class="health-dot" :class="{online: health.data.value?.recorder}" />
        {{ health.error.value ? '状态获取失败' : !health.data.value ? '连接检查中' : health.data.value.recorder ? '引擎已连接' : '引擎未连接' }}<ExternalLink :size="12" />
      </a>
    </div>
    <dl class="monitor-metrics">
      <div><dt>监控房间</dt><dd>{{ counts.total ?? '—' }}</dd></div>
      <div><dt>直播中</dt><dd>{{ counts.live ?? '—' }}</dd></div>
      <div><dt>录制中</dt><dd class="accent">{{ counts.recording ?? '—' }}</dd></div>
      <div><dt>需关注</dt><dd>{{ counts.attention ?? '—' }}</dd></div>
    </dl>
    <div class="between snapshot small muted">
      <span>{{ error ? '刷新失败，当前保留上次成功结果' : '每 10 秒同步直播间状态' }}</span>
      <span v-if="checkedAt">上次同步 {{ checkTime(checkedAt) }}</span>
    </div>
    <p v-if="health.error.value || health.data.value?.recorder === false" class="engine-error small" role="status">
      <AlertTriangle :size="16" />{{ health.error.value || health.data.value?.recorder_error || '无法连接录制引擎，请在设置中检查服务状态。' }}
    </p>
  </section>
  <form class="panel add" @submit.prevent="searchRooms">
    <div class="row lookup-options">
      <select v-model="platform" aria-label="直播平台" :disabled="busy || searching">
        <option value="bilibili">B 站</option>
        <option value="douyin">抖音</option>
      </select>
      <div v-if="platform === 'bilibili'" class="tabs" role="group" aria-label="查找方式">
        <button v-for="item in modes" :key="item.key" type="button" :disabled="busy || searching"
          :class="{active: mode === item.key}" :aria-pressed="mode === item.key" @click="mode = item.key">{{ item.label }}</button>
      </div>
    </div>
    <div class="row lookup">
      <input v-model="room" :disabled="busy || searching" class="field grow" maxlength="512" required
        :inputmode="numeric ? 'numeric' : 'text'" :aria-invalid="!!inputError" :aria-describedby="inputError ? 'lookup-error' : undefined"
        :placeholder="placeholder" :aria-label="placeholder">
      <button class="btn" type="submit" :disabled="busy || searching || !input || !!inputError"><Search :size="17" />{{ searching ? '查询中' : '搜索' }}</button>
      <button v-if="canAdd" class="btn light" type="button" :disabled="busy || searching || !input || !!inputError" @click="add(lookupValue)"><Plus :size="17" />直接添加</button>
    </div>
    <p v-if="inputError" id="lookup-error" class="error small" role="status">{{ inputError }}</p>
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
  <LoadState :ready="!!data" :error="error" @retry="refresh">
    <div v-if="data?.length" class="filters between">
      <div class="tabs" aria-label="直播间状态">
        <button v-for="item in filters" :key="item.key" :class="{active:filter===item.key}"
          :aria-pressed="filter === item.key" @click="filter=item.key">{{ item.label }}</button>
      </div>
      <div class="row room-filters">
        <select v-model="platformFilter" aria-label="筛选平台"><option value="all">全部平台</option><option value="bilibili">B 站</option><option value="douyin">抖音</option></select>
        <label class="row field"><Search :size="16" /><input v-model="query" type="search" placeholder="筛选已添加的直播间" aria-label="按平台、昵称或房间号筛选"></label>
      </div>
    </div>
    <div v-if="!data?.length" class="panel empty">
      <Radio /><h3>还没有监控的直播间</h3><p class="muted">在上方添加直播间，开播后即可自动录制。</p>
    </div>
    <div v-else-if="!visible.length" class="panel empty">
      <p class="muted">没有匹配的直播间</p>
      <button class="link" @click="query=''; filter='all'; platformFilter='all'">查看全部</button>
    </div>
    <div v-else class="rooms">
      <article v-for="r in visible" :key="route(r)" class="panel room-card" :class="{'is-recording': r.recording}">
        <div class="row heading">
          <div class="grow">
            <h2 class="cut">{{ r.name }}</h2>
            <a class="room-link muted small" :href="link(r.platform, r.room_id)" target="_blank" rel="noopener noreferrer" :title="'打开直播间'">{{ r.platform === 'douyin' ? '抖音' : 'B 站' }} · {{ r.room_id }} <ExternalLink :size="12" /></a>
          </div>
          <span class="tag" :class="{active: r.live, recording: r.recording}">
            {{ roomState(r) }}
          </span>
        </div>
        <p class="cut muted room-title" :title="r.title">{{ r.title || '暂无直播标题' }}</p>
        <div v-if="r.recording" class="recording-stats" aria-label="当前录制数据">
          <div><span>本次录制时长</span><strong>{{ recordingTime(r.recording_seconds) }}</strong></div>
          <div><span>已写入</span><strong>{{ recordingSize(r.bytes) }}</strong></div>
          <small>{{ r.recording_seconds == null || r.bytes == null ? '— 表示引擎尚未上报' : '录制数据由引擎上报' }}</small>
        </div>
        <p v-if="r.error" role="status" class="room-error small"><AlertTriangle :size="15" />{{ r.error }}</p>
        <p v-else-if="needsAttention(r)" role="status" class="room-error small"><AlertTriangle :size="15" />弹幕未连接，请检查引擎日志与平台登录状态。</p>
        <div class="between param">自动录制<Switch label="自动录制" :on="r.auto" :disabled="busy" @toggle="edit(r, { auto: $event })" /></div>
        <div class="between param">
          <span>最近检查</span>
          <span class="muted small">
            <time v-if="r.checked" :datetime="r.checked">{{ checkTime(r.checked) }}</time>
            <template v-else>尚无检查记录</template>
          </span>
        </div>
        <div class="between param">
          <span>保存弹幕 <span class="muted small">{{ legacy && r.platform === 'douyin' ? '旧引擎仅音视频' : danmakuState(r) }}</span></span>
          <Switch :label="'保存' + (r.platform === 'douyin' ? '抖音' : 'B 站') + '弹幕'" :on="r.danmaku" :disabled="busy || (legacy && r.platform === 'douyin')" @toggle="edit(r, { danmaku: $event })" />
        </div>
        <label class="between param">录制画质<Quality room :value="r.quality" :inherited="r.inherit_quality" :disabled="busy" @change="edit(r, { quality: $event })" /></label>
        <div class="between controls">
          <button class="icon" :disabled="busy || r.recording" :title="r.recording ? '请先停止录制' : '移除直播间'" aria-label="移除直播间" @click="remove(r)"><Trash2 /></button>
          <button class="icon" :disabled="busy || (!r.recording && !r.live)" :title="r.recording ? '停止本次录制' : r.live ? '开始手动录制' : '开播后可手动录制'" :aria-label="r.recording ? '停止本次录制' : '开始手动录制'" @click="record(r)">
            <Square v-if="r.recording" :size="17" fill="currentColor" /><Circle v-else :size="17" />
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
.room-filters { flex-wrap: wrap }
.filters label { color: var(--muted); min-width: 0 }
.filters input { min-width: 0; width: 100%; background: transparent; border: 0; outline: none; color: var(--text) }
.filters label:focus-within { border-color: var(--accent) }
@media(max-width: 560px) { .filters label { width: 100% } }
.add { margin-bottom: 20px }
.lookup-options { flex-wrap: wrap; margin-bottom: 12px }
.lookup { max-width: 820px }
.matches { margin-top: 16px; max-height: 310px; overflow: auto }
.match, .fallback { border-top: 1px solid var(--line); padding-block: 11px }
.fallback { flex-wrap: wrap }
.match .room-link { font-weight: 600 }
@media (max-width: 660px) {
  .add .lookup { flex-wrap: wrap }
  .lookup .field { flex-basis: 100%; width: 100% }
  .lookup .btn { flex: 1; padding-inline: 8px }
}
.add p, article p { margin-top: 10px }
.rooms { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(350px,100%),1fr)); gap: 18px }
.heading { gap: 13px }
.site .recording { color: white; background: var(--primary) }
.engine-overview { margin-bottom: 20px }
.engine-heading { flex-wrap: wrap; gap: 16px }
.engine-heading h2 { font-size: 17px }
.engine-icon, .accent { color: var(--accent) }
.health-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--muted) }
.health-dot.online { background: var(--accent); box-shadow: 0 0 0 3px var(--soft) }
.monitor-metrics { display: grid; grid-template-columns: repeat(4, 1fr); margin: 24px 0 18px }
.monitor-metrics div + div { border-left: 1px solid var(--line); padding-left: 24px }
.monitor-metrics dt { color: var(--muted); font-size: 13px }
.monitor-metrics dd { font-size: 30px; font-weight: 600; line-height: 1.3; margin: 5px 0 0; font-variant-numeric: tabular-nums }
.snapshot { border-top: 1px solid var(--line); padding-top: 13px; flex-wrap: wrap; gap: 4px }
.engine-error, .room-error { color: var(--warning); display: flex; align-items: flex-start; gap: 7px }
.engine-error svg, .room-error svg { flex: none; margin-top: 3px }
.engine-error { margin-top: 12px }
.room-error { background: var(--soft); padding: 10px; border-radius: 7px }
.room-card { display: flex; flex-direction: column }
.room-card.is-recording { border-top: 3px solid var(--accent); padding-top: 22px }
.room-card label.param { margin-bottom: 18px }
.room-card .controls { margin-top: auto }
.room-title { min-height: 23px }
.recording-stats { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 7px; background: var(--bg); border-radius: 9px; padding: 12px; margin-top: 14px }
.recording-stats span { display: block; font-size: 12px; color: var(--muted) }
.recording-stats strong { font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums }
.recording-stats small { grid-column: 1 / -1; font-size: 11px; color: var(--muted) }
@media(max-width: 560px) {
  .monitor-metrics { margin-top: 20px }
  .monitor-metrics div + div { padding-left: 13px }
  .monitor-metrics dd { font-size: 26px }
  .room-filters { width: 100% }
  .room-filters label { flex: 1; width: auto }
}
.param { min-height: 24px; margin-top: 18px; font-size: 14px }
.controls { border-top: 1px solid var(--line); padding-top: 16px; margin-top: 18px }
@media(max-width: 480px) {
  .add .field, .add .btn { padding-inline: 10px; font-size: 13px }
}
</style>

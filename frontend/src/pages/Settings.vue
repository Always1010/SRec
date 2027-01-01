<script setup lang="ts">
import { computed, ref } from 'vue'
import { Activity, CircleCheck, ExternalLink, HardDrive, Radio, RefreshCw, Save, SlidersHorizontal, Sparkles } from 'lucide-vue-next'
import { api, useData, type Health, type Config } from '../api'
import { engineName, engineVersion } from '../recorder'
import LoadState from '../LoadState.vue'
import Quality from '../Quality.vue'
import Switch from '../Switch.vue'

defineProps<{ params: URLSearchParams }>()
const { data, error, refresh } = useData(() => api<Config>('settings'))
const health = useData(() => api<Health>('status'), 15000)
const status = health.data
const saving = ref(false)
const saved = ref(false)
const edits = ref<Partial<Config>>({})
const config = computed(() => data.value && { ...data.value, ...edits.value })
const changes = computed(() => Object.entries(edits.value).filter(([k, v]) =>
  (config.value?.cut_silence || !['silence_db', 'silence_seconds', 'padding'].includes(k)) && data.value?.[k as keyof Config] !== v))
const fields = [
  { key: 'silence_db', name: '静音阈值', unit: 'dB', min: -80, max: -10, detail: '音量低于此值视为静音。' },
  { key: 'silence_seconds', name: '最短静音时长', unit: '秒', min: 1, max: 120, detail: '静音持续达到此时长才剪除。' },
  { key: 'padding', name: '两端保留时长', unit: '秒', min: 0, max: 10, detail: '在剪辑点前后保留少量声音。' },
  { key: 'speed', name: '默认播放速度', unit: '倍', min: 0.25, max: 4, detail: '打开录播时使用的初始倍速。' },
] as const
function edit(patch: Partial<Config>) {
  saved.value = false
  Object.assign(edits.value, patch)
}
async function save() {
  if (saving.value || !changes.value.length) return
  saving.value = true
  try {
    data.value = await api<Config>('settings', 'PATCH', Object.fromEntries(changes.value))
    edits.value = {}
    error.value = ''
    saved.value = true
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <form @submit.prevent="save">
    <div class="page-head between">
      <div><h1>设置</h1><p class="muted small">录制、处理与学习资料的工作方式</p></div>
      <div class="row">
        <span v-if="saved" class="link" role="status"><CircleCheck :size="16" />已保存</span>
        <button type="submit" class="btn" :disabled="saving || !changes.length"><Save :size="16" />{{ saving ? '保存中…' : '保存设置' }}</button>
      </div>
    </div>
    <LoadState :ready="!!config" :error="error" @retry="refresh">
      <div v-if="config" class="layout">
        <fieldset :disabled="saving" class="stack">
          <section class="panel">
            <h2 class="row"><Radio :size="20" />默认录制参数</h2>
            <label class="between setting">
              <span class="grow">录制画质<small>回放最高保存为所选分辨率。原画保留直播源分辨率，低清画面不会放大。可在直播监控中单独设置。</small></span>
              <Quality :value="config.quality" @change="edit({quality: $event})" />
            </label>
            <div class="between setting">
              <span class="grow">保留原片<small>录制时会暂存直播源，画质可能高于回放。关闭后，新录制的原片会在归档校验通过后删除，历史原片不受影响。</small></span>
              <Switch label="保留原片" :on="config.keep_original" @toggle="edit({keep_original: $event})" />
            </div>
            <div class="between setting">
              <span class="grow">默认保存弹幕<small>{{ status?.engine === 'legacy' ? '旧版引擎仅支持 B 站弹幕。' : 'B 站与抖音均可保存弹幕；可在直播监控中单独调整。' }}</small></span>
              <Switch label="默认保存弹幕" :on="config.danmaku" @toggle="edit({danmaku: $event})" />
            </div>
          </section>
          <section class="panel">
            <h2 class="row"><SlidersHorizontal :size="20" />剪辑与播放</h2>
            <div class="between setting">
              <span class="grow">自动剪除静音<small>关闭后保留整场直播，包括长时间的静音片段。</small></span>
              <Switch label="自动剪除静音" :on="config.cut_silence" @toggle="edit({cut_silence: $event})" />
            </div>
            <label v-for="f in fields" :key="f.key" class="setting between">
              <span class="grow">{{ f.name }}<small>{{ f.detail }}</small></span>
              <span class="row">
                <input class="field" type="number" :value="config[f.key]" :min="f.min" :max="f.max" required step="any"
                  :disabled="!config.cut_silence && f.key !== 'speed'"
                  @input="edit({[f.key]: ($event.target as HTMLInputElement).valueAsNumber})" />
                <span class="muted unit">{{ f.unit }}</span>
              </span>
            </label>
          </section>
          <section class="panel">
            <h2 class="row"><Sparkles :size="20" />学习资料</h2>
            <div class="between setting">
              <span class="grow">自动生成字幕和文稿<small>关闭后跳过语音识别和 AI 总结。以后仍可在「处理任务」中为单场回放生成资料。</small></span>
              <Switch label="自动生成字幕和文稿" :on="config.transcribe" @toggle="edit($event ? {transcribe: true} : {transcribe: false, ai: false})" />
            </div>
            <div class="between setting">
              <span class="grow">自动生成 AI 总结<small>{{ config.transcribe ? '根据文稿整理章节、要点和问答。关闭后仍会生成字幕和文稿。' : '请先开启「自动生成字幕和文稿」。' }}</small></span>
              <Switch label="自动生成 AI 总结" :disabled="!config.transcribe" :on="config.transcribe && config.ai" @toggle="edit({ai:$event})" />
            </div>
          </section>
        </fieldset>
        <aside class="stack">
          <section class="panel">
            <div class="between"><h2 class="row"><Activity :size="20" />服务状态</h2><button type="button" class="icon" title="刷新服务状态" aria-label="刷新服务状态" @click="health.refresh"><RefreshCw /></button></div>
            <p v-if="health.error.value" class="error">{{ health.error.value }}</p>
            <template v-if="status">
              <div class="setting between"><span class="grow">{{ engineName(status) }}<small v-if="engineVersion(status)">v{{ engineVersion(status) }}</small></span><span class="tag" :class="{ active:status.recorder }">{{ status.recorder ? '已连接' : '未连接' }}</span></div>
              <p class="muted small">{{ status.engine === 'rust-srec' ? '独立运行的 rust-srec 录制服务，通过适配接口接入 SRec 学习系统。' : '当前处于回退模式，使用 B 站录播姬与抖音独立采集。' }}</p>
              <div v-if="!status.recorder" class="diagnostic" role="status">
                <p class="error small">{{ status.recorder_error || '未能连接录制引擎' }}</p>
                <p class="muted small">{{ status.engine === 'rust-srec' ? '请检查 rust-srec API 服务是否运行，以及本机引擎地址和访问凭据是否匹配。' : '请检查录播姬是否运行及连接配置。抖音采集独立运行。' }}</p>
              </div>
              <div class="capability-list small"><span>B 站</span><span>抖音</span><span>{{ status.engine === 'rust-srec' ? '音视频与弹幕' : '兼容回退' }}</span></div>
              <a href="#/rooms" class="link service-link">查看直播监控<ExternalLink :size="13" /></a>
              <div class="setting between"><span class="grow">语音识别<small>{{ config.whisper }}</small></span><span class="tag" :class="{active:status.whisper}">{{ status.whisper ? '已安装' : '未就绪' }}</span></div>
              <div class="setting between"><span class="grow">总结模型<small>{{ config.model }}</small></span><span class="tag" :class="{active:status.model}">{{ status.model ? '已安装' : '未就绪' }}</span></div>
              <div class="setting between small muted"><span>CPU {{ status.cpu_percent }}%</span><span>内存 {{ status.memory_percent }}%</span></div>
            </template>
            <p v-else-if="!health.error.value" class="muted small" role="status">正在检查录制服务与本地模型…</p>
          </section>
          <section class="panel">
            <h2 class="row"><HardDrive :size="20" />录播归档</h2>
            <p class="archive-path">{{ config.archive }}</p>
            <template v-if="status">
              <progress v-if="status.total_gb > 0" :value="Math.max(0, status.total_gb - status.free_gb)" :max="status.total_gb" aria-label="已用磁盘空间" />
              <small>剩余 {{ status.free_gb }} GB，共 {{ status.total_gb }} GB</small>
              <p v-if="status.free_gb <= 50" class="warn small">剩余空间不足，处理队列需要超过 50 GB 的可用空间。</p>
            </template>
          </section>
          <section class="panel attribution">
            <h3>开源组件与界面借鉴</h3>
            <p class="muted small">录制接入 rust-srec v0.9.4；监控状态、筛选与诊断交互参考其控制台设计。SRec 保留 Vue 3 学习界面与资料处理流程。</p>
            <a href="#/license" class="link">查看许可、版权与回退说明<ExternalLink :size="13" /></a>
          </section>
        </aside>
      </div>
    </LoadState>
  </form>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(0,1.55fr) minmax(300px,1fr); gap: 20px; align-items: start }
fieldset { border: 0; margin: 0; padding: 0 }
h2 svg { color: var(--accent) }
.setting { margin-top: 19px }
.setting + .setting { padding-top: 16px; border-top: 1px solid var(--line) }
small { display: block; font-size: 13px; color: var(--muted); margin-top: 3px }
input { width: 90px }
input:disabled { opacity: .55 }
.unit { width: 20px }
p, progress { margin-top: 14px }
.page-head p { margin-top: 3px }
.capability-list { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 13px }
.capability-list span { background: var(--soft); color: var(--accent); border-radius: 5px; padding: 2px 8px }
.diagnostic { background: var(--bg); border: 1px solid var(--line); padding: 12px; border-radius: 9px; margin-top: 14px }
.diagnostic p { margin-top: 0 }
.diagnostic p + p { margin-top: 6px }
.service-link, .attribution .link { margin-top: 12px }
.archive-path { font-family: monospace; overflow-wrap: anywhere }
progress { display: block; width: 100%; height: 8px; accent-color: var(--accent) }
@media(max-width: 800px) {
  .layout { grid-template-columns: minmax(0,1fr) }
  .site .page-head { position: sticky; top: 0; z-index: 2; background: var(--bg); padding: 9px 0 }
}
</style>

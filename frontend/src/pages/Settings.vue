<script setup lang="ts">
import { computed, ref } from 'vue'
import { Activity, CircleCheck, HardDrive, Radio, Save, SlidersHorizontal, Sparkles } from 'lucide-vue-next'
import { api, useData, type Health, type Config } from '../api'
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
const changes = computed(() => Object.entries(edits.value).filter(([k, v]) => data.value?.[k as keyof Config] !== v))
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
      <h1>设置</h1>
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
              <span class="grow">优先录制画质<small>已单独设置画质的直播间沿用各自的选择。</small></span>
              <Quality :value="config.quality" @change="edit({quality: $event})" />
            </label>
            <div class="between setting">
              <span class="grow">保存 B 站弹幕<small>抖音仅录制音视频。</small></span>
              <Switch label="默认保存弹幕" :on="config.danmaku" @toggle="edit({danmaku: $event})" />
            </div>
          </section>
          <section class="panel">
            <h2 class="row"><SlidersHorizontal :size="20" />剪辑与播放</h2>
            <label v-for="f in fields" :key="f.key" class="setting between">
              <span class="grow">{{ f.name }}<small>{{ f.detail }}</small></span>
              <span class="row">
                <input class="field" type="number" :value="config[f.key]" :min="f.min" :max="f.max" required step="any"
                  @input="edit({[f.key]: ($event.target as HTMLInputElement).valueAsNumber})" />
                <span class="muted unit">{{ f.unit }}</span>
              </span>
            </label>
          </section>
          <section class="panel">
            <h2 class="row"><Sparkles :size="20" />学习资料</h2>
            <div class="between setting">
              <span class="grow">自动生成 AI 总结<small>按录播内容整理章节、要点和问答。关闭后仍会转写字幕和文稿。</small></span>
              <Switch label="自动生成 AI 总结" :on="config.ai" @toggle="edit({ai:$event})" />
            </div>
          </section>
        </fieldset>
        <aside class="stack">
          <section class="panel">
            <h2 class="row"><Activity :size="20" />服务状态</h2>
            <p v-if="health.error.value" class="error">{{ health.error.value }}</p>
            <template v-if="status">
              <div class="setting between"><span class="grow">B 站录播姬<small v-if="status.recorder_version">v{{ status.recorder_version }}</small></span><span class="tag" :class="{ active:status.recorder }">{{ status.recorder ? '已连接' : '未连接' }}</span></div>
              <p v-if="status.recorder_error" class="error small">{{ status.recorder_error }}</p>
              <div class="setting between"><span class="grow">语音识别<small>{{ config.whisper }}</small></span><span class="tag" :class="{active:status.whisper}">{{ status.whisper ? '已安装' : '未就绪' }}</span></div>
              <div class="setting between"><span class="grow">总结模型<small>{{ config.model }}</small></span><span class="tag" :class="{active:status.model}">{{ status.model ? '已安装' : '未就绪' }}</span></div>
              <div class="setting between small muted"><span>CPU {{ status.cpu_percent }}%</span><span>内存 {{ status.memory_percent }}%</span></div>
            </template>
          </section>
          <section class="panel">
            <h2 class="row"><HardDrive :size="20" />录播归档</h2>
            <p>{{ config.archive }}</p>
            <template v-if="status">
              <progress :value="status.total_gb - status.free_gb" :max="status.total_gb" aria-label="已用磁盘空间" />
              <small>剩余 {{ status.free_gb }} GB，共 {{ status.total_gb }} GB</small>
              <p v-if="status.free_gb <= 50" class="warn small">剩余空间不足，处理队列需要超过 50 GB 的可用空间。</p>
            </template>
          </section>
          <a href="#/license" class="link">开源许可与版权声明 · GPLv3</a>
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
.unit { width: 20px }
p, progress { margin-top: 14px }
progress { display: block; width: 100%; height: 8px; accent-color: var(--accent) }
@media(max-width: 800px) {
  .layout { grid-template-columns: minmax(0,1fr) }
  .site .page-head { position: sticky; top: 0; z-index: 2; background: var(--bg); padding: 9px 0 }
}
</style>

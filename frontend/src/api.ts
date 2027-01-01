import { onMounted, onUnmounted, ref, shallowRef } from 'vue'

export interface Video {
  id: string
  title: string
  owner: string
  room_id: number
  started_at: string
  duration: number
  progress: number
  last_played: string | null
  favorite: boolean
  tags: string[]
  summary: string
  cover: string
  src: string
  status: string
}
export type Platform = 'bilibili' | 'douyin'
export interface Room {
  platform: Platform
  room_id: string | number
  error?: string
  checked?: string | null
  name: string
  title: string
  live: boolean
  recording: boolean
  auto: boolean
  danmaku: boolean
  quality: string
  inherit_quality: boolean
  avatar: string
  connected?: boolean | null
  recording_seconds?: number | null
  bytes?: number | null
}
export interface Job {
  id: string
  title: string
  owner: string
  status: 'queued' | 'running' | 'failed' | 'done' | 'review'
  stage: string
  progress: number
  error: string
  updated_at: string
  video_id: string | null
  has_transcript: boolean
  originals_removed: boolean
}
export interface Config {
  quality: string
  keep_original: boolean
  danmaku: boolean
  cut_silence: boolean
  silence_db: number
  silence_seconds: number
  padding: number
  paused: boolean
  speed: number
  transcribe: boolean
  ai: boolean
  archive: string
  model: string
  whisper: string
}
export interface Health {
  engine: 'rust-srec' | 'legacy'
  engine_version: string
  recorder: boolean
  recorder_version: string
  recorder_error: string
  free_gb: number
  total_gb: number
  memory_percent: number
  cpu_percent: number
  whisper: boolean
  model: boolean
}
export interface Hit {
  video_id: string
  title: string
  owner: string
  time: number
  text: string
  kind: string
}
export interface Question extends Omit<Hit, 'text' | 'kind'> {
  question: string
  answer: string
  source: string
}
export interface Note extends Omit<Hit, 'owner' | 'kind'> {
  id: string
  created_at: string
}

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 20000)
  try {
    const response = await fetch('/api/' + path, {
      method, signal: controller.signal,
      headers: data === undefined ? {} : { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
    const body = await response.json().catch(() => null)
    if (!response.ok || body === null) {
      const detail = typeof body?.detail === 'string' ? body.detail : ''
      throw new Error(detail || (response.status === 422 ? '参数不符合要求，请检查输入。' : '服务暂时不可用，请稍后重试。'))
    }
    return body
  } catch (err) {
    if (controller.signal.aborted) throw new Error('请求超时，请检查服务状态。')
    if (err instanceof TypeError) throw new Error('无法连接 SRec，请检查网络。')
    throw err
  } finally {
    clearTimeout(timer)
  }
}

// Keep the last successful snapshot while refreshing. Discard stale polls after a mutation.
export function useData<T>(loader: () => Promise<T>, poll = 0) {
  const data = shallowRef<T>()
  const error = ref('')
  const busy = ref(false)
  const loading = ref(false)
  const updatedAt = ref('')
  let seq = 0
  let timer: number | undefined
  async function refresh() {
    const request = ++seq
    loading.value = true
    try {
      const result = await loader()
      if (seq === request) {
        data.value = result
        updatedAt.value = new Date().toISOString()
        error.value = ''
      }
    } catch (e) {
      if (seq === request) error.value = (e as Error).message
    } finally {
      if (seq === request) loading.value = false
    }
  }
  async function mutate(action: () => Promise<unknown>) {
    if (busy.value) return
    busy.value = true
    ++seq
    loading.value = false
    try {
      await action()
      await refresh()
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      busy.value = false
    }
  }
  function update() {
    if (!busy.value && !loading.value && !document.hidden) refresh()
  }
  onMounted(() => {
    refresh()
    if (poll) {
      timer = window.setInterval(update, poll)
      document.addEventListener('visibilitychange', update)
    }
  })
  onUnmounted(() => {
    ++seq
    clearInterval(timer)
    document.removeEventListener('visibilitychange', update)
  })
  return { data, error, busy, refresh, mutate, updatedAt }
}

export function duration(value: number) {
  const seconds = Math.max(0, Math.floor(value))
  const parts = [Math.floor(seconds / 60) % 60, seconds % 60]
  if (seconds >= 3600) parts.unshift(Math.floor(seconds / 3600))
  return parts.map(n => String(n).padStart(2, '0')).join(':')
}

export function date(value: string) {
  return new Date(value).toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  })
}

export function watchUrl(id: string, time?: number) {
  return '#/watch/' + encodeURIComponent(id) + (time === undefined ? '' : '?t=' + Math.max(0, time))
}

export function historyOf(videos: Video[]) {
  return videos.filter(v => v.last_played).sort((a, b) => Date.parse(b.last_played!) - Date.parse(a.last_played!))
}

import { duration, type Health, type Room } from './api'

export function engineName(health?: Health) {
  if (!health) return '录制引擎'
  return health.engine === 'rust-srec' ? 'rust-srec' : '旧版录制引擎'
}

export function engineVersion(health: Health) {
  return health.engine_version || health.recorder_version || ''
}

export function needsAttention(room: Room) {
  return Boolean(room.error) || (room.recording && room.danmaku && room.connected === false)
}

export function roomState(room: Room) {
  return room.recording ? '录制中' : room.error ? '检查异常' : room.live ? '直播中' : !room.checked ? '等待检查' : '未开播'
}

export function recordingTime(value?: number | null) {
  return value != null && Number.isFinite(value) && value >= 0 ? duration(value) : '—'
}

export function recordingSize(value?: number | null) {
  if (value == null || !Number.isFinite(value) || value < 0) return '—'
  if (value < 1024) return `${Math.floor(value)} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let size = value / 1024
  let unit = 0
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit++ }
  return `${size.toFixed(1)} ${units[unit]}`
}

export function checkTime(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return '尚无检查记录'
  return new Date(value).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
}

export function danmakuState(room: Room) {
  if (!room.danmaku) return '未开启'
  if (!room.recording) return '等待录制'
  return room.connected === true ? '已连接' : room.connected === false ? '未连接' : '连接状态未知'
}

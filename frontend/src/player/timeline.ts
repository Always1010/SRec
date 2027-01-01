export interface Timed { time: number }
export interface Comment extends Timed { text: string, color: string, mode: number, user?: string, sc?: boolean, price?: string }
export interface Note extends Timed { id: string, text: string }
export interface VideoDetail {
  id: string
  width?: number
  height?: number
  title: string
  owner: string
  room_id: number
  started_at: string
  duration: number
  progress: number
  favorite: boolean
  tags: string[]
  summary: string
  cover: string
  src: string
  status: string
  segments: (Timed & { end: number, text: string, raw?: string })[]
  danmaku: Comment[]
  chapters: (Timed & { title: string, summary: string })[]
  questions: (Timed & { question: string, answer: string, source: string })[]
  points: (Timed & { text: string })[]
  notes_md: string
  files: Record<'video' | 'transcript' | 'summary' | 'subtitle' | 'xml', string>
  thumbnails: (Timed & { src: string })[]
}
export const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n))

export function clock(value: number) {
  const sec = Number.isFinite(value) ? Math.floor(Math.max(0, value)) : 0
  const pad = (n: number) => String(n).padStart(2, '0')
  return (sec >= 3600 ? pad(Math.floor(sec / 3600)) + ':' : '') + pad(Math.floor(sec / 60) % 60) + ':' + pad(sec % 60)
}

// Timelines can span hours. Find the last item at or before the playhead.
export function indexAt(items: Timed[], time: number) {
  let lo = 0, hi = items.length
  while (lo < hi) {
    const mid = (lo + hi) >>> 1
    if (items[mid].time <= time) lo = mid + 1
    else hi = mid
  }
  return lo - 1
}
export function segmentAt(items: VideoDetail['segments'], time: number) {
  const segment = items[indexAt(items, time)]
  return segment && time < segment.end ? segment : undefined
}

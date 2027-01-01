<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Bookmark, Check, Crosshair, FileText, Search, Send, Sparkles, Trash2, X } from 'lucide-vue-next'
import Action from './Action.vue'
import { clock, indexAt, segmentAt, type Note, type VideoDetail } from './timeline'

const props = defineProps<{
  detail: VideoDetail, time: number, notes: Note[], saving: boolean, noteError: string
}>()
const emit = defineEmits<{
  seek: [time: number], remove: [id: string], save: [text: string, time: number], reload: []
}>()
const tabs = ['总结', '文稿', '章节', '问答', '弹幕', '笔记'] as const
const hasSummary = props.detail.summary || props.detail.points.length || props.detail.notes_md
const tab = ref<typeof tabs[number]>(hasSummary ? '总结' : props.detail.segments.length ? '文稿' : props.detail.danmaku.length ? '弹幕' : '笔记')
const query = ref('')
const keyword = computed(() => query.value.trim().toLocaleLowerCase())
const original = ref(false)
const onlyPaid = ref(false)
const follows = ref(true)
const scroll = ref<HTMLElement>()
const page = ref(0)
const pageSize = 100
const draft = ref('')
const anchor = ref<number>()
const removeId = ref('')
const rawAvailable = computed(() => props.detail.segments.some(x => x.raw && x.raw !== x.text))
const active = computed(() => segmentAt(props.detail.segments, props.time))
const chapter = computed(() => props.detail.chapters[indexAt(props.detail.chapters, props.time)])
const isStream = computed(() => tab.value === '文稿' || tab.value === '弹幕')
const stream = computed(() => {
  const records = tab.value === '弹幕'
    ? (onlyPaid.value ? props.detail.danmaku.filter(row => row.sc) : props.detail.danmaku)
    : props.detail.segments
  return records.map(row => ({
    time: row.time, source: row,
    text: original.value && 'raw' in row && row.raw ? row.raw : row.text,
    user: 'sc' in row && row.sc ? ('醒目留言 · ' + (row.user || '')) : 'user' in row ? row.user : undefined,
  }))
})
const filtered = computed(() => !keyword.value ? stream.value : stream.value.filter(x =>
  x.text.toLocaleLowerCase().includes(keyword.value) || x.user?.toLocaleLowerCase().includes(keyword.value)))
const total = computed(() => Math.ceil(filtered.value.length / pageSize))
const rows = computed(() => filtered.value.slice(page.value * pageSize, (page.value + 1) * pageSize))
const index = computed(() => {
  if (!isStream.value) return -1
  const i = indexAt(filtered.value, props.time)
  return tab.value === '弹幕' || filtered.value[i]?.source === active.value ? i : -1
})
const currentIndex = computed(() => index.value - page.value * pageSize)
const summaryLines = computed(() => props.detail.notes_md.split(/\r?\n/).map(line => {
  const str = line.trim()
  return { heading: str.startsWith('#'), text: str.replace(/^#+\s*/, '').replace(/\*\*/g, '').replace(/^[-*]\s/, '• ') }
}).filter(line => line.text && line.text !== props.detail.title && line.text !== props.detail.summary))

function match(text: string) {
  if (!keyword.value) return [text]
  const escaped = keyword.value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return text.split(new RegExp('(' + escaped + ')', 'ig'))
}
function jumpPage(n: number) {
  follows.value = false
  page.value = n
  if (scroll.value) scroll.value.scrollTop = 0
}
async function locate() {
  if (!isStream.value || !follows.value) return
  const i = indexAt(filtered.value, props.time)
  if (i < 0) return
  page.value = Math.floor(i / pageSize)
  await nextTick()
  const line = scroll.value?.querySelector<HTMLElement>('[data-row="' + i % pageSize + '"]')
  if (!line || !scroll.value) return
  const box = scroll.value.getBoundingClientRect(), rect = line.getBoundingClientRect()
  if (rect.top < box.top || rect.bottom > box.bottom - box.height * .18) {
    scroll.value.scrollTop += rect.top - box.top - box.height * .28
  }
}
function follow() {
  query.value = ''
  follows.value = true
  void locate()
}
watch(index, () => { if (index.value >= 0) void locate() })
watch(tab, () => {
  query.value = ''
  page.value = 0
  if (scroll.value) scroll.value.scrollTop = 0
  follow()
})
watch(onlyPaid, () => jumpPage(0))
watch(keyword, () => {
  if (keyword.value) jumpPage(0)
  else if (follows.value) void locate()
  else jumpPage(0)
})
function select(time: number) {
  emit('seek', time)
  if (!keyword.value) follows.value = true
}
function submit() {
  if (draft.value.trim() && !props.saving) emit('save', draft.value.trim(), anchor.value ?? props.time)
}
function saved() {
  anchor.value = undefined
  draft.value = ''
}
function showNotes() { tab.value = '笔记' }
defineExpose({ saved, showNotes })
</script>

<template>
  <section class="study" aria-label="学习资料">
    <nav aria-label="学习资料分类">
      <button v-for="name in tabs" :key="name" :aria-pressed="tab === name" @click="tab = name">{{ name }}</button>
    </nav>
    <template v-if="isStream">
      <div class="tools">
        <label class="search">
          <Search :size="16" />
          <input v-model="query" :placeholder="'搜索' + tab" :aria-label="'搜索' + tab" />
          <small v-if="keyword">{{ filtered.length }}</small>
          <Action v-if="query" label="清空搜索" @click="query = ''"><X :size="16" /></Action>
        </label>
        <button v-if="tab === '弹幕'" :class="{ selected: onlyPaid }" title="仅看醒目留言" :aria-pressed="onlyPaid" @click="onlyPaid = !onlyPaid">醒目留言</button>
        <button v-if="tab === '文稿' && rawAvailable" :class="{ selected: original }" title="切换识别原文与校正文稿" @click="original = !original">{{ original ? '原文' : '校正' }}</button>
        <Action :label="follows ? '暂停跟随播放' : '定位并跟随播放'" :class="{ selected: follows }" @click="follows ? follows = false : follow()"><Crosshair :size="18" /></Action>
      </div>
    </template>
    <div v-if="tab === '笔记'" class="editor">
      <textarea v-model="draft" placeholder="记下这一刻的想法…" aria-label="时间点笔记" rows="3" maxlength="4000"
        @input="anchor = draft ? anchor ?? time : undefined" @keydown.ctrl.enter="submit" />
      <div>
        <button title="将笔记定位到当前播放位置" @click="anchor = time">{{ clock(anchor ?? time) }}</button>
        <Action label="保存笔记 (Ctrl + Enter)" :disabled="saving || !draft.trim()" @click="submit"><Send :size="17" /></Action>
      </div>
    </div>
    <div ref="scroll" class="content" @wheel="follows = false" @touchmove.passive="follows = false">
      <template v-if="tab === '总结'">
        <div v-if="detail.summary || detail.tags.length || detail.points.length || summaryLines.length" class="overview">
          <h2><Sparkles :size="18" />本场概览</h2>
          <p v-if="detail.summary" class="summary">{{ detail.summary }}</p>
          <div v-if="detail.tags.length" class="tags"><span v-for="name in detail.tags" :key="name">{{ name }}</span></div>
          <h3 v-if="detail.points.length">重点回顾</h3>
          <button v-for="(item,i) in detail.points" :key="i" class="point" @click="select(item.time)">
            <time>{{ clock(item.time) }}</time><span>{{ item.text }}</span>
          </button>
          <details v-if="summaryLines.length" :open="!detail.summary && !detail.points.length">
            <summary>详细笔记</summary>
            <component v-for="(line,i) in summaryLines" :key="i" :is="line.heading ? 'h3' : 'p'">{{ line.text }}</component>
          </details>
        </div>
        <div v-else class="empty">
          <Sparkles />{{ detail.segments.length ? '暂无总结，可根据文稿生成。' : '生成总结前，请先生成字幕和文稿。' }}
          <a href="#/jobs">查看处理任务</a>
        </div>
      </template>
      <template v-else-if="isStream">
        <button v-for="(item,i) in rows" :key="i" class="line" :class="{ current: i === currentIndex }"
          :data-row="i" :aria-current="i === currentIndex ? 'true' : undefined" @click="select(item.time)">
          <time>{{ clock(item.time) }}</time>
          <span><strong v-if="item.user">{{ item.user }} </strong><template v-for="(part,j) in match(item.text)" :key="j"><mark v-if="j % 2">{{ part }}</mark><template v-else>{{ part }}</template></template></span>
        </button>
        <div v-if="!rows.length" class="empty">
          <FileText />{{ keyword ? '没有找到相关内容' : '这场录播暂无' + tab }}
          <a v-if="tab === '文稿' && !keyword" href="#/jobs">前往处理任务生成字幕和文稿</a>
        </div>
        <footer v-if="total > 1">
          <button :disabled="page === 0" @click="jumpPage(page - 1)">上一页</button>
          {{ page + 1 }} / {{ total }}
          <button :disabled="page + 1 >= total" @click="jumpPage(page + 1)">下一页</button>
        </footer>
      </template>
      <template v-else-if="tab === '章节'">
        <button v-for="(item,i) in detail.chapters" :key="i" class="line chapter" :class="{ current: chapter === item }" @click="select(item.time)">
          <time>{{ clock(item.time) }}</time>
          <span><b>{{ item.title }}</b><small>{{ item.summary }}</small></span>
        </button>
        <div v-if="!detail.chapters.length" class="empty"><FileText />这场录播暂无章节</div>
      </template>
      <template v-else-if="tab === '问答'">
        <article v-for="(item,i) in detail.questions" :key="i">
          <button class="question" @click="select(item.time)">
            <time>{{ clock(item.time) }}</time>{{ item.answer ? '回看文稿原文' : item.source || '回看提问' }}
          </button>
          <h3>{{ item.question }}</h3>
          <details v-if="item.answer">
            <summary>查看回答</summary>
            <p>{{ item.answer }}</p>
            <small v-if="item.source && item.source !== item.answer">文稿摘录 · {{ item.source }}</small>
          </details>
          <small v-else>尚未确认是否有答复</small>
        </article>
        <div v-if="!detail.questions.length" class="empty"><FileText />这场录播暂无问答</div>
      </template>
      <template v-else>
        <button v-if="noteError" class="error" @click="emit('reload')">{{ noteError }} · 点击重试</button>
        <div v-for="note in notes" :key="note.id" class="note">
          <button class="line" @click="select(note.time)"><time>{{ clock(note.time) }}</time><span>{{ note.text }}</span></button>
          <template v-if="removeId === note.id">
            <Action label="确认删除笔记" class="error" :disabled="saving" @click="emit('remove',note.id); removeId = ''"><Check :size="17" /></Action>
            <Action label="取消删除" @click="removeId = ''"><X :size="17" /></Action>
          </template>
          <Action v-else label="删除笔记" @click="removeId = note.id"><Trash2 :size="16" /></Action>
        </div>
        <div v-if="!notes.length && !noteError" class="empty"><Bookmark />还没有书签或笔记</div>
      </template>
    </div>
  </section>
</template>

<style scoped>
.study {
  display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden;
  border-radius: 16px; border: 1px solid var(--line); background: var(--card); box-shadow: var(--shadow);
  font-size: 14px;
}
nav, .tools, .search, .note, .editor div, footer { display: flex; align-items: center }
nav { justify-content: space-between; padding: 0 15px; border-bottom: 1px solid var(--line); gap: 4px }
nav button { padding: 15px 3px 13px; color: var(--muted); border-bottom: 2px solid transparent; white-space: nowrap }
nav button[aria-pressed=true] { color: var(--accent); font-weight: 650; border-color: currentColor }
nav button:hover { color: var(--accent) }
.tools { gap: 8px; padding: 12px 15px 3px; color: var(--muted) }
.search { flex: 1; min-width: 0; background: var(--bg); border-radius: 10px; padding: 0 10px; gap: 8px; height: 36px }
.search input { flex: 1; width: 0; outline: 0; border: none; background: none; color: var(--text) }
.search:focus-within, .editor:focus-within { outline: 1px solid var(--accent) }
.search .watch-action { margin-inline: -6px; width: 24px }
.tools > button { border-radius: 9px; padding: 6px; font-size: 13px }
.selected { color: var(--accent); background: var(--soft) }
.content { flex: 1; overflow: auto; min-height: 0; overscroll-behavior: contain; padding: 10px 9px 22px; scrollbar-width: thin; overflow-wrap: anywhere }
.overview { padding: 9px 12px }
h2, h3 { font-size: 15px; line-height: 1.65; margin-block: 14px 8px }
h2 { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; font-size: 16px }
h2 svg { color: var(--accent) }
p { white-space: pre-wrap; line-height: 1.85; margin: 6px 0 }
.summary { font-size: 15px }
.tags { display: flex; flex-wrap: wrap; gap: 6px; margin: 12px 0 22px }
.tags span { padding: 3px 9px; color: var(--accent); background: var(--soft); font-size: 12px; border-radius: 6px }
.line, .point, .question {
  display: flex; align-items: baseline; gap: 12px; width: 100%; text-align: left; padding: 10px 12px;
  border-radius: 10px; line-height: 1.75; white-space: pre-wrap; overflow-wrap: anywhere;
}
.line span { min-width: 0 }
.point { padding-inline: 0; border-bottom: 1px solid var(--line); border-radius: 0 }
.line:hover { background: var(--bg) }
.point:hover, .question:hover { color: var(--accent) }
.line.current { background: var(--soft); color: var(--accent); font-weight: 550 }
time { flex: none; font-variant-numeric: tabular-nums; color: var(--accent); font-size: 12px; font-weight: 550 }
.line:not(.current) time, strong, small { color: var(--muted); font-weight: 400; font-size: 12px }
mark { background: var(--soft); color: var(--accent); border-radius: 2px }
.chapter { padding-block: 13px }
.chapter small { display: block; margin-top: 4px; font-size: 13px }
article { border-bottom: 1px solid var(--line); padding: 10px 12px 16px }
article h3 { margin-top: 6px }
.question { font-size: 12px; color: var(--muted); padding: 0 }
summary, footer button { font-size: 13px; cursor: pointer; color: var(--accent) }
.overview details { margin-top: 18px }
.empty { display: flex; align-items: center; flex-direction: column; gap: 12px; color: var(--muted); padding: 45px 10px; text-align: center }
.empty a { color: var(--accent) }
footer { justify-content: space-between; padding: 15px; color: var(--muted); font-size: 12px }
.editor { margin: 15px 16px 0; border: 1px solid var(--line); background: var(--bg); padding: 9px 10px 5px; border-radius: 12px }
textarea { display: block; width: 100%; min-height: 38px; resize: vertical; background: none; border: none; outline: 0 }
.editor div { justify-content: space-between; color: var(--accent); font-size: 13px }
.note { align-items: flex-start; color: var(--muted) }
.note .line { color: var(--text); flex: 1; min-width: 0 }
.error { color: var(--danger) }
@media (max-width: 850px) {
  .study { border: 0; border-radius: 0 }
  nav { padding: 0 12px }
  nav button { padding-block: 12px 10px }
  .content { padding-bottom: max(20px,env(safe-area-inset-bottom)) }
}
@media (max-width: 350px) { nav { font-size: 13px; padding: 0 7px } }
</style>

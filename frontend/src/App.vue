<script setup lang="ts">
import { type Component, computed, defineAsyncComponent, onMounted, onUnmounted, ref, watch } from 'vue'
import { BookOpen, House, LibraryBig, ListChecks, Moon, Radio, Search, Settings, Sun } from 'lucide-vue-next'

const nav = [
  { path: 'home', name: '首页', icon: House },
  { path: 'library', name: '视频库', icon: LibraryBig },
  { path: 'study', name: '学习中心', icon: BookOpen },
  { path: 'rooms', name: '直播监控', icon: Radio },
  { path: 'jobs', name: '处理任务', icon: ListChecks },
]
const pages = Object.fromEntries(Object.entries(import.meta.glob<Component>('./pages/*.vue')).map(([path, loader]) =>
  [path.split('/').pop()!.slice(0, -4).toLowerCase(), defineAsyncComponent(loader)]
))
const playback = import.meta.glob<Component>('./Watch.vue')
const Watch = playback['./Watch.vue'] && defineAsyncComponent(playback['./Watch.vue'])
const hash = ref(location.hash.slice(1) || '/home')
const url = computed(() => new URL('http://site' + (hash.value.startsWith('/') ? hash.value : '/home')))
const path = computed(() => url.value.pathname.split('/')[1] || 'home')
const params = computed(() => url.value.searchParams)
const id = computed(() => {
  try { return decodeURIComponent(url.value.pathname.split('/')[2] || '') }
  catch { return '' }
})
const start = computed(() => {
  const time = params.value.get('t')
  return time && Number.isFinite(+time) ? Math.max(0, +time) : -1
})
const query = ref('')
const searchInput = ref<HTMLInputElement>()
const theme = ref(localStorage.getItem('theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
watch(theme, value => {
  document.documentElement.dataset.theme = value
  localStorage.setItem('theme', value)
}, { immediate: true })

watch(hash, () => {
  query.value = params.value.get('q') || ''
  const title = nav.find(item => item.path === path.value)?.name ||
    ({ search: '搜索', watch: '播放', settings: '设置' } as Record<string, string>)[path.value]
  document.title = (title || '直播学习站') + ' · LiveStudy'
}, { immediate: true })

let internalBack = false
function navigate() {
  internalBack = path.value !== 'watch'
  hash.value = location.hash.slice(1) || '/home'
  window.scrollTo({ top: 0 })
}
function back() {
  if (internalBack) history.back()
  else location.hash = '/library'
}
function search() {
  const text = query.value.trim()
  if (text) {
    location.hash = '/search?q=' + encodeURIComponent(text)
    searchInput.value?.blur()
  } else searchInput.value?.focus()
}
function shortcut(e: KeyboardEvent) {
  if (e.key === '/' && !e.ctrlKey && !e.altKey && !e.metaKey && searchInput.value &&
      !(e.target as HTMLElement)?.closest('input,textarea,select,[contenteditable]')) {
    e.preventDefault()
    searchInput.value.focus()
  }
}
onMounted(() => {
  window.addEventListener('hashchange', navigate)
  window.addEventListener('keydown', shortcut)
})
onUnmounted(() => {
  window.removeEventListener('hashchange', navigate)
  window.removeEventListener('keydown', shortcut)
})
</script>

<template>
  <Watch v-if="path === 'watch' && id && Watch" :key="id" :id="id" :start="start" @back="back" />
  <div v-else class="site">
    <header class="topbar">
      <div class="wrap top-inner">
        <a class="brand" href="#/home"><img src="/icon.svg" alt="" width="35" height="35">Live<span>Study</span></a>
        <nav aria-label="主导航">
          <a v-for="item in nav" :key="item.path" :href="'#/' + item.path" :aria-current="path === item.path ? 'page' : undefined">
            <component :is="item.icon" :size="18" />{{ item.name }}
          </a>
        </nav>
        <form role="search" class="global-search" @submit.prevent="search">
          <button type="submit" title="搜索" aria-label="搜索"><Search :size="18" /></button>
          <input ref="searchInput" v-model="query" type="search" aria-label="全站搜索" placeholder="搜索录播、文稿、笔记…" />
          <kbd>/</kbd>
        </form>
        <button class="icon" :title="theme === 'light' ? '切换深色模式' : '切换浅色模式'"
          :aria-label="theme === 'light' ? '切换深色模式' : '切换浅色模式'" @click="theme = theme === 'light' ? 'dark' : 'light'">
          <Moon v-if="theme === 'light'" /><Sun v-else />
        </button>
        <a class="icon" href="#/settings" title="设置" aria-label="设置" :aria-current="path === 'settings' ? 'page' : undefined"><Settings /></a>
      </div>
    </header>
    <main class="wrap">
      <component v-if="Object.hasOwn(pages, path)" :is="pages[path]" :key="hash" :params="params" />
      <section v-else class="panel empty">未找到这个页面。<a href="#/home" class="link">返回首页</a></section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { Bookmark, Clapperboard } from 'lucide-vue-next'
import { date, duration, watchUrl, type Video } from './api'
defineProps<{ video: Video; history?: boolean; busy?: boolean }>()
defineEmits<{ favorite: [video: Video] }>()
</script>

<template>
  <article class="tile">
    <a :href="video.src ? watchUrl(video.id) : '#/jobs'">
      <div class="cover">
        <img v-if="video.cover" :src="video.cover" alt="" loading="lazy" />
        <Clapperboard v-else :size="34" />
        <span>{{ video.src ? duration(video.duration) : video.status === 'failed' ? '处理失败' : '处理中' }}</span>
        <i v-if="video.progress && video.duration" :style="{ width: Math.min(100, video.progress / video.duration * 100) + '%' }" />
      </div>
      <h3 class="clamp">{{ video.title }}</h3>
      <p class="muted small">{{ video.owner }} · {{ date(history && video.last_played || video.started_at) }}</p>
      <p v-if="history" class="link">已看到 {{ duration(video.progress) }}</p>
      <p v-else-if="video.summary" class="clamp muted">{{ video.summary }}</p>
    </a>
    <button class="icon save" :title="video.favorite ? '取消收藏' : '收藏录播'" :aria-label="video.favorite ? '取消收藏' : '收藏录播'"
      :aria-pressed="video.favorite" :disabled="busy" @click="$emit('favorite', video)">
      <Bookmark :fill="video.favorite ? 'currentColor' : 'none'" />
    </button>
  </article>
</template>

<style scoped>
.tile { min-width: 0; position: relative }
.tile:hover h3 { color: var(--accent) }
.cover { position: relative; display: grid; place-items: center; aspect-ratio: 16/9; background: var(--soft); color: var(--accent); border-radius: 13px; overflow: hidden }
.cover img { width: 100%; height: 100%; object-fit: cover; position: absolute }
.cover span, .site .save { position: absolute; right: 8px; background: #0d202cb8; color: white; font-size: 12px; border-radius: 6px; padding: 2px 7px }
.cover span { bottom: 8px }
.cover i { position: absolute; left: 0; bottom: 0; height: 4px; background: #23c8ad }
.site .save { top: 8px; width: 32px; height: 32px }
.site .save[aria-pressed=true] { background: #075f54; color: white }
.tile h3 { margin-top: 10px }
.tile p { margin-top: 5px }
</style>

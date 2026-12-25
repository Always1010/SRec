<script setup lang="ts">
import { Play } from 'lucide-vue-next'
import { duration, watchUrl } from './api'
defineProps<{ item: { video_id: string; time: number; title: string } }>()
</script>

<template>
  <a class="row moment" :href="watchUrl(item.video_id, item.time)">
    <span class="tag active"><Play :size="13" fill="currentColor" />{{ duration(item.time) }}</span>
    <span class="muted cut">{{ item.title }}</span>
  </a>
</template>

<style scoped>
.moment { min-width: 0; margin-top: 12px }
.moment .tag { font-variant-numeric: tabular-nums; white-space: nowrap }
.moment:hover .muted { color: var(--accent); text-decoration: underline }
</style>

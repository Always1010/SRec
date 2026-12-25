<script setup lang="ts">
import { RotateCw } from 'lucide-vue-next'
defineProps<{ error: string; ready: boolean }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div v-if="error" role="alert" class="message between">
    {{ error }}<button class="icon" title="重新加载" aria-label="重新加载" @click="$emit('retry')"><RotateCw /></button>
  </div>
  <slot v-if="ready" />
  <div v-else-if="!error" role="status" class="panel empty muted">正在加载…</div>
</template>

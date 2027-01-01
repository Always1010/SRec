<script setup lang="ts">
const props = defineProps<{ value: string; room?: boolean; inherited?: boolean }>()
const emit = defineEmits<{ change: [value: string] }>()
const labels: Record<string, string> = { source: '原画', '1080p': '1080P', '720p': '720P', '480p': '480P', '360p': '360P' }
function select(e: Event) {
  const target = e.target as HTMLSelectElement
  emit('change', target.value)
  // Keep the old selection until the server accepts an immediate change.
  target.value = props.inherited ? 'default' : props.value
}
</script>

<template>
  <select :value="inherited ? 'default' : value" @change="select">
    <option v-if="room" value="default">跟随默认{{ inherited ? ' · ' + labels[value] : '' }}</option>
    <option v-for="(label, key) in labels" :key="key" :value="key">{{ label }}</option>
  </select>
</template>

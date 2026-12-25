<script setup lang="ts">
const props = defineProps<{ value: string }>()
const emit = defineEmits<{ change: [value: string] }>()
function select(e: Event) {
  const target = e.target as HTMLSelectElement
  emit('change', target.value)
  // Keep the old selection until the server accepts an immediate change.
  target.value = props.value
}
</script>

<template>
  <select :value="value" @change="select">
    <option value="80">流畅</option>
    <option value="150">高清</option>
    <option value="250">超清</option>
    <option value="400">蓝光</option>
    <option value="10000">原画</option>
  </select>
</template>

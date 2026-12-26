<script setup lang="ts">
defineProps<{ label: string; on: boolean }>()
defineEmits<{ toggle: [value: boolean] }>()
</script>

<template>
  <button class="toggle" type="button" role="switch" :aria-label="label" :title="label" :aria-checked="on" @click="$emit('toggle', !on)" />
</template>

<style scoped>
.toggle { background: var(--muted); display: block; width: 42px; height: 24px; flex: none; padding: 3px; border-radius: 24px }
.toggle::before { content: ''; display: block; width: 18px; height: 18px; border-radius: 50%; background: white; transition: transform 130ms }
.toggle[aria-checked=true] { background: var(--primary) }
.toggle[aria-checked=true]::before { transform: translateX(18px) }
</style>

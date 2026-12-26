<script setup lang="ts">
defineProps<{ label: string }>()
</script>

<template>
  <button class="watch-action" type="button" :title="label" :aria-label="label">
    <slot />
    <span class="watch-tip" aria-hidden="true">{{ label }}</span>
  </button>
</template>

<style scoped>
.watch-action {
  display: inline-flex; align-items: center; justify-content: center; position: relative;
  background: none; border: none; cursor: pointer; border-radius: 8px; padding: 0;
  color: inherit; width: 36px; height: 36px; flex: none;
}
.watch-action:disabled { opacity: .42; cursor: default }
.watch-action:enabled:hover { background: color-mix(in srgb, currentColor 9%, transparent) }
.watch-tip {
  position: absolute; bottom: calc(100% + 4px); width: max-content; z-index: 8;
  display: none; padding: 6px 9px; border-radius: 6px; background: #15181f; font-size: 12px;
  font-weight: 400; color: white; pointer-events: none; line-height: 1.4;
}
.watch-action:focus-visible .watch-tip { display: block }
</style>

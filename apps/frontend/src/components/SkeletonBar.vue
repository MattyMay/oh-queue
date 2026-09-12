<template>
  <span class="skeleton-bar" :style="{ width }" />
</template>

<script setup lang="ts">
/**
 * A grey bar that takes the place of text, or of a control, while it loads.
 *
 * Put it inside the element it stands in for, and it takes the height of
 * one line of that element's text. To stand in for a sized element, give it
 * that element's class instead. That class overrides the bar's own styles.
 */
const { width } = defineProps<{
  /** How long the text it stands in for is likely to be, as a CSS length. */
  width?: string
}>()
</script>

<style scoped>
:where(.skeleton-bar) {
  display: inline-block;
  vertical-align: middle;
  width: 100%;
  max-width: 100%;
  height: 1em;
  border-radius: 4px;
  background: var(--color-border-hover);
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  50% {
    opacity: 0.4;
  }
}

@media (prefers-reduced-motion: reduce) {
  :where(.skeleton-bar) {
    animation: none;
  }
}
</style>

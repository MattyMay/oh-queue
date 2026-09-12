<template>
  <div role="status" class="loading-skeleton">
    <span class="visually-hidden">{{ label }}</span>

    <div class="shapes" aria-hidden="true">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * Stands in for content that is loading.
 *
 * A screen reader reads `label`. The shapes in the slot show only after a
 * short delay, so a fast load does not flash them.
 */
defineProps<{
  /** What is loading, in words, such as "Loading your courses". */
  label: string
}>()
</script>

<style scoped>
.shapes {
  display: flex;
  flex-direction: column;
  gap: 0.5em;
  animation: appear 150ms ease-in 250ms both;
}

@keyframes appear {
  from {
    opacity: 0;
  }

  to {
    opacity: 1;
  }
}
</style>

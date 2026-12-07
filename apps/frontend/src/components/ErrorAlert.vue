<template>
  <p role="alert">
    <slot />
    <small v-if="requestId" class="reference">
      Reference: <code>{{ requestId }}</code>
    </small>
  </p>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { ApiError } from '@/api/client'

/**
 * Tells the user that something failed, with the message in the slot.
 *
 * When the backend answered the failed request, the alert also shows the
 * request's id, so that the user can quote it when they report the problem.
 */
const props = defineProps<{
  /** What failed, as a generated composable reports it. */
  error: Error | null | undefined
}>()

const requestId = computed(() =>
  props.error instanceof ApiError ? props.error.requestId : null,
)
</script>

<style scoped>
.reference {
  display: block;
}

.reference code {
  user-select: all;
}
</style>

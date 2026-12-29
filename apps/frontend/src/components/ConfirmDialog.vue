<template>
  <dialog
    ref="dialog"
    :aria-labelledby="`${id}-question`"
    :aria-describedby="`${id}-effect`"
    @cancel.prevent="emit('cancel')"
  >
    <h2 :id="`${id}-question`">{{ question }}</h2>
    <p :id="`${id}-effect`"><slot /></p>
    <div class="actions">
      <button type="button" @click="emit('cancel')">Cancel</button>
      <button type="button" @click="emit('confirm')">{{ action }}</button>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, useId, useTemplateRef } from 'vue'

/**
 * Asks the reader to confirm an action. It covers the page while it is
 * mounted. The slot holds what the action does.
 */
defineProps<{
  question: string
  /** The name of the button that confirms. */
  action: string
}>()

const emit = defineEmits<{ confirm: []; cancel: [] }>()

const id = useId()

const dialog = useTemplateRef<HTMLDialogElement>('dialog')

onMounted(() => dialog.value?.showModal())

// A browser gives focus back only when a dialog closes, not when it is removed.
onBeforeUnmount(() => dialog.value?.close())
</script>

<style scoped>
dialog {
  max-width: 30rem;
  margin: auto;
  padding: 1.5rem;
  color: var(--color-text);
  background: var(--color-background);
  border: 1px solid var(--color-border-hover);
  border-radius: 4px;
}

.actions {
  display: flex;
  gap: 0.5rem;
  margin-top: 1rem;
}
</style>

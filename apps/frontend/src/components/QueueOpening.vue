<template>
  <section aria-labelledby="opening-heading">
    <h2 id="opening-heading" class="visually-hidden">Opening</h2>

    <p aria-live="polite" data-testid="opening">
      <strong>{{ queue.open ? 'Open' : 'Closed' }}</strong>
      <template v-if="queue.next_change">
        {{ queue.open ? 'until' : '– opens' }}
        {{ timeName(queue.next_change) }}
      </template>
    </p>

    <button
      v-if="queue.links.open"
      type="button"
      :disabled="busy"
      @click="ask(openQueue)"
    >
      Open the queue
    </button>
    <button
      v-if="queue.links.close"
      type="button"
      :disabled="busy"
      @click="ask(closeQueue)"
    >
      Close the queue
    </button>

    <ConfirmDialog
      v-if="asking"
      :question="
        queue.open ? 'Close during open hours?' : 'Open outside of hours?'
      "
      :action="queue.open ? 'Close now' : 'Open now'"
      @cancel="asking = false"
      @confirm="send(queue.open ? closeQueue : openQueue)"
    >
      {{ effect }}
    </ConfirmDialog>

    <ErrorAlert v-if="problem" :error="error">{{ problem }}</ErrorAlert>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed, ref, watch } from 'vue'

import { ApiError } from '@/api/client'
import { useCloseQueue, useOpenQueue } from '@/api/generated/endpoints'
import type {
  QueueForStaffPublic,
  QueueForStudentPublic,
} from '@/api/generated/schemas'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { readQueueAgain } from '@/composables/useQueueChanges'
import { timeName } from '@/openings'

/**
 * Shows whether a queue is open, and lets staff open or close it. It asks
 * first when the change goes against the queue's hours.
 */
const props = defineProps<{
  queue: QueueForStudentPublic | QueueForStaffPublic
}>()

const queryClient = useQueryClient()

/** Whether the reader must confirm a change now. */
const asking = ref(false)

const openQueue = useOpenQueue()

const closeQueue = useCloseQueue()

type Change = typeof openQueue | typeof closeQueue

const mutations = [openQueue, closeQueue]

const busy = computed(() => mutations.some((m) => m.isPending.value))

/** Whether opening or closing the queue now goes against its hours. */
const againstHours = computed(() => {
  const queue = props.queue

  if (queue.role === 'Student') {
    return false
  }

  return queue.open
    ? queue.open_by_hours
    : queue.hours_source !== null && !queue.open_by_hours
})

/** What the change does, for the question about it. */
const effect = computed(() => {
  const { open, next_change: next } = props.queue

  if (open) {
    const until = next === null ? '' : ` until ${timeName(next)}`

    return (
      `The hours of this queue keep it open${until}. If you close it now, ` +
      'it stays closed until its next hours start. Students in the queue ' +
      'keep their place.'
    )
  }

  return next === null
    ? 'This queue has no more hours. If you open it now, it stays open ' +
        'until someone closes it.'
    : `The hours of this queue open it ${timeName(next)}. If you open it ` +
        'now, it stays open until those hours end.'
})

const PROBLEMS = new Map([
  [403, 'Only staff of this course can do that.'],
  [409, 'Someone opened or closed this queue first. Look at it again.'],
])

const error = computed(() =>
  mutations.map((m) => m.error.value).find((e) => e !== null),
)

const problem = computed(() => {
  if (error.value === undefined) {
    return null
  }

  const known =
    error.value instanceof ApiError
      ? PROBLEMS.get(error.value.status)
      : undefined

  return known ?? 'Could not do that. Try again.'
})

/** Stop asking when the queue changes, because the question is out of date. */
watch(
  () => props.queue.open,
  () => {
    asking.value = false
  },
)

/** Make a change, or ask first when it goes against the queue's hours. */
function ask(change: Change): void {
  if (againstHours.value) {
    asking.value = true
  } else {
    send(change)
  }
}

function send(change: Change): void {
  asking.value = false

  for (const mutation of mutations) {
    mutation.reset()
  }

  change.mutate(
    { queueId: props.queue.id },
    { onSettled: () => readQueueAgain(queryClient, props.queue.id) },
  )
}
</script>

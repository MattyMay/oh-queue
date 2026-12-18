<template>
  <section aria-labelledby="student-queue-heading">
    <h2 id="student-queue-heading" class="visually-hidden">Your entry</h2>

    <div aria-live="polite">
      <p>{{ entries.waiting }} waiting</p>
      <p data-testid="being-helped">{{ entries.being_helped }} being helped</p>

      <p v-if="entry?.status === 'waiting'" data-testid="place">
        You are number {{ entries.position }} of {{ entries.waiting }}.
      </p>

      <p v-else-if="entry?.status === 'being_helped' && entry.helper">
        {{ personName(entry.helper) }} is helping you.
      </p>
    </div>

    <EntryForm
      v-if="links.join"
      :fields="fields"
      action="Join the queue"
      :busy="busy"
      @send="join"
    />

    <template v-else-if="entry">
      <EntryForm
        v-show="editable"
        :key="entry.id"
        :fields="fields"
        :saved="entry"
        action="Save"
        :busy="busy"
        @send="save"
      />

      <EntryDetails v-if="!editable" :entry="entry" />

      <button
        v-if="entry.links.leave"
        type="button"
        :disabled="busy"
        @click="leave"
      >
        Leave the queue
      </button>
    </template>

    <ErrorAlert v-if="problem" :error="error">{{ problem }}</ErrorAlert>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed } from 'vue'

import { ApiError } from '@/api/client'
import {
  useEditEntry,
  useJoinQueue,
  useLeaveEntry,
} from '@/api/generated/endpoints'
import type {
  EntriesForStudentPublic,
  EntryUpdate,
  FieldSettingsPublic,
  QueueLinksPublic,
} from '@/api/generated/schemas'
import EntryDetails from '@/components/EntryDetails.vue'
import EntryForm from '@/components/EntryForm.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { readQueueAgain } from '@/composables/useQueueChanges'
import { personName } from '@/names'

/** What a student sees of a queue: their own entry, and how to change it. */
const props = defineProps<{
  queueId: number
  links: QueueLinksPublic
  fields: FieldSettingsPublic
  entries: EntriesForStudentPublic
}>()

const queryClient = useQueryClient()

const joinQueue = useJoinQueue()

const editEntry = useEditEntry()

const leaveEntry = useLeaveEntry()

const entry = computed(() => props.entries.entry)

const busy = computed(
  () =>
    joinQueue.isPending.value ||
    editEntry.isPending.value ||
    leaveEntry.isPending.value,
)

/**
 * Whether the student can change a field now. The edit form is hidden, and
 * not removed, when they cannot, so that it keeps what they typed.
 */
const editable = computed(
  () =>
    entry.value?.links.edit != null &&
    Object.values(props.fields).some((setting) => setting !== 'off'),
)

const PROBLEMS = new Map([
  [403, 'Only students of this course can join this queue.'],
  [
    409,
    'The queue or your entry changed before your request. Look at it again.',
  ],
  [422, 'Check what you typed. A meeting link starts with https://.'],
])

const mutations = [joinQueue, editEntry, leaveEntry]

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

function join(values: EntryUpdate): void {
  start()
  joinQueue.mutate(
    { queueId: props.queueId, data: values },
    { onSettled: refresh },
  )
}

function save(values: EntryUpdate): void {
  const current = entry.value

  if (current !== null) {
    start()
    editEntry.mutate(
      { entryId: current.id, data: values },
      { onSettled: refresh },
    )
  }
}

function leave(): void {
  const current = entry.value

  if (current !== null) {
    start()
    leaveEntry.mutate({ entryId: current.id }, { onSettled: refresh })
  }
}

/** Clear the problem of an earlier change. */
function start(): void {
  for (const mutation of mutations) {
    mutation.reset()
  }
}

/**
 * Read the queue and its entries again after a change. A failed change can
 * mean that someone else changed them.
 */
function refresh(): Promise<void> {
  return readQueueAgain(queryClient, props.queueId)
}
</script>

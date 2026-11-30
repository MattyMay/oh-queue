<template>
  <section aria-labelledby="student-queue-heading">
    <h2 id="student-queue-heading" class="visually-hidden">Your entry</h2>

    <div aria-live="polite">
      <p data-testid="waiting">{{ entries.waiting }} waiting</p>

      <p v-if="entry?.status === 'waiting'" data-testid="place">
        You are number {{ entries.position }} of {{ entries.waiting }}.
      </p>

      <p v-else-if="entry?.status === 'being_helped' && entry.helper">
        <span data-testid="helper">{{ personName(entry.helper) }}</span> is
        helping you.
      </p>
    </div>

    <form v-if="links.join" @submit.prevent="join">
      <label for="join-description">What do you need help with?</label>
      <textarea
        id="join-description"
        v-model="description"
        required
        maxlength="500"
      />
      <button type="submit" :disabled="busy">Join the queue</button>
    </form>

    <template v-else-if="entry">
      <form v-if="entry.links.edit" @submit.prevent="save">
        <label for="edit-description">What you need help with</label>
        <textarea
          id="edit-description"
          v-model="edited"
          required
          maxlength="500"
        />
        <button type="submit" :disabled="busy">Save</button>
      </form>

      <p v-else data-testid="description">{{ entry.description }}</p>

      <button
        v-if="entry.links.leave"
        type="button"
        :disabled="busy"
        @click="leave"
      >
        Leave the queue
      </button>
    </template>

    <p v-if="problem" role="alert">{{ problem }}</p>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed, ref, watch } from 'vue'

import { ApiError } from '@/api/client'
import {
  getListEntriesQueryKey,
  getReadQueueQueryKey,
  useEditEntry,
  useJoinQueue,
  useLeaveEntry,
} from '@/api/generated/endpoints'
import type {
  EntriesForStudentPublic,
  QueueLinksPublic,
} from '@/api/generated/schemas'
import { personName } from '@/names'

/** What a student sees of a queue: their own entry, and how to change it. */
const props = defineProps<{
  queueId: number
  links: QueueLinksPublic
  entries: EntriesForStudentPublic
}>()

const queryClient = useQueryClient()

const joinQueue = useJoinQueue()

const editEntry = useEditEntry()

const leaveEntry = useLeaveEntry()

const description = ref('')

const edited = ref('')

const entry = computed(() => props.entries.entry)

const busy = computed(
  () =>
    joinQueue.isPending.value ||
    editEntry.isPending.value ||
    leaveEntry.isPending.value,
)

watch(
  () => entry.value?.description,
  (current) => {
    edited.value = current ?? ''
  },
  { immediate: true },
)

const PROBLEMS = new Map([
  [403, 'Only students of this course can join this queue.'],
  [409, 'Your entry changed before your request. Look at it again.'],
])

const mutations = [joinQueue, editEntry, leaveEntry]

const problem = computed(() => {
  const error = mutations.map((m) => m.error.value).find((e) => e !== null)

  if (error === undefined) {
    return null
  }

  const known =
    error instanceof ApiError ? PROBLEMS.get(error.status) : undefined

  return known ?? 'Could not do that. Try again.'
})

function join(): void {
  start()
  joinQueue.mutate(
    { queueId: props.queueId, data: { description: description.value } },
    {
      onSuccess: () => {
        description.value = ''
      },
      onSettled: refresh,
    },
  )
}

function save(): void {
  const current = entry.value

  if (current !== null) {
    start()
    editEntry.mutate(
      { entryId: current.id, data: { description: edited.value } },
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
 * Read the entries again after a change. A failed change can mean that
 * someone else changed them.
 */
/** Read the queue and its entries again after a change. */
async function refresh(): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({
      queryKey: getListEntriesQueryKey(props.queueId),
    }),
    queryClient.invalidateQueries({
      queryKey: getReadQueueQueryKey(props.queueId),
    }),
  ])
}
</script>

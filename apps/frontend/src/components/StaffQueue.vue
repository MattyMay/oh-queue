<template>
  <section aria-labelledby="staff-queue-heading">
    <h2 id="staff-queue-heading">Open entries</h2>

    <ErrorAlert v-if="problem" :error="error">{{ problem }}</ErrorAlert>

    <p v-if="entries.data.length === 0">Nobody is waiting.</p>

    <ol v-else class="entries">
      <li
        v-for="entry in entries.data"
        :key="entry.id"
        class="entry"
        :data-entry="entry.id"
        :data-status="entry.status"
        :data-pinned="entry.pinned"
      >
        <p>
          <strong>{{ personName(entry.student) }}</strong>
          <span v-if="entry.pinned"> (pinned)</span>
        </p>
        <p data-testid="description">{{ entry.description }}</p>
        <p v-if="entry.helper">
          Helped by
          <span data-testid="helper">{{ personName(entry.helper) }}</span>
        </p>

        <div class="actions">
          <button
            v-if="entry.links.start_help"
            type="button"
            data-action="help"
            :disabled="busy"
            @click="run(startHelp, entry.id)"
          >
            Help <span class="visually-hidden">{{ name(entry) }}</span>
          </button>
          <button
            v-if="entry.links.stop_help"
            type="button"
            data-action="stop-help"
            :disabled="busy"
            @click="run(stopHelp, entry.id)"
          >
            Back to waiting
            <span class="visually-hidden">for {{ name(entry) }}</span>
          </button>

          <button
            v-if="entry.links.unpin"
            type="button"
            data-action="unpin"
            :disabled="busy"
            @click="run(unpinEntry, entry.id)"
          >
            Unpin <span class="visually-hidden">{{ name(entry) }}</span>
          </button>
          <button
            v-if="entry.links.pin"
            type="button"
            data-action="pin"
            :disabled="busy"
            @click="run(pinEntry, entry.id)"
          >
            Pin <span class="visually-hidden">{{ name(entry) }}</span>
          </button>

          <template v-if="entry.links.close">
            <button
              v-for="closing in CLOSINGS"
              :key="closing.outcome"
              type="button"
              :data-action="`close-${closing.outcome}`"
              :disabled="busy"
              @click="close(entry.id, closing.outcome)"
            >
              {{ closing.label }}
              <span class="visually-hidden">{{ name(entry) }}</span>
            </button>
          </template>
        </div>
      </li>
    </ol>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed } from 'vue'

import { ApiError } from '@/api/client'
import {
  getListEntriesQueryKey,
  useCloseEntry,
  usePinEntry,
  useStartHelp,
  useStopHelp,
  useUnpinEntry,
} from '@/api/generated/endpoints'
import type {
  EntriesForStaffPublic,
  EntryPublic,
  StaffOutcome,
} from '@/api/generated/schemas'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { personName } from '@/names'

/** What staff see of a queue: every open entry, and how to act on it. */
const props = defineProps<{
  queueId: number
  entries: EntriesForStaffPublic
}>()

const CLOSINGS: { outcome: StaffOutcome; label: string }[] = [
  { outcome: 'helped', label: 'Helped' },
  { outcome: 'not_found', label: 'Not found' },
  { outcome: 'removed', label: 'Remove' },
]

const queryClient = useQueryClient()

const startHelp = useStartHelp()

const stopHelp = useStopHelp()

const pinEntry = usePinEntry()

const unpinEntry = useUnpinEntry()

const closeEntry = useCloseEntry()

const mutations = [startHelp, stopHelp, pinEntry, unpinEntry, closeEntry]

const busy = computed(() => mutations.some((m) => m.isPending.value))

const PROBLEMS = new Map([
  [403, 'Only staff of this course can do that.'],
  [409, 'Someone changed this entry first. Look at it again.'],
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

/** Name an entry's student, for the hidden part of a button's name. */
function name(entry: EntryPublic): string {
  return personName(entry.student)
}

/** Send a change that takes only the entry. */
function run(
  mutation: { mutate: typeof startHelp.mutate },
  entryId: number,
): void {
  start()
  mutation.mutate({ entryId }, { onSettled: refresh })
}

function close(entryId: number, outcome: StaffOutcome): void {
  start()
  closeEntry.mutate({ entryId, data: { outcome } }, { onSettled: refresh })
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
function refresh(): Promise<void> {
  return queryClient.invalidateQueries({
    queryKey: getListEntriesQueryKey(props.queueId),
  })
}
</script>

<style scoped>
.entries {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding-left: 1.5rem;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
</style>

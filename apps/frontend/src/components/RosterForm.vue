<template>
  <section aria-labelledby="roster-heading">
    <h2 id="roster-heading">Student roster</h2>

    <form @submit.prevent="ask">
      <label :for="`${id}-emails`">
        The email address of every student. This replaces the students in the
        course.
      </label>
      <textarea
        :id="`${id}-emails`"
        v-model="text"
        rows="6"
        required
        :disabled="busy"
        @input="start"
      />
      <button type="submit" :disabled="busy">Preview the changes</button>
    </form>

    <p v-if="wrong.length > 0" role="alert">
      These are not email addresses: {{ wrong.join(', ') }}
    </p>

    <div role="status">
      <div v-if="change" data-testid="roster-change">
        <p v-if="applied">The roster is saved.</p>
        <p>
          <strong>{{ change.removed.length }} removed</strong>,
          {{ change.added.length }} added, {{ change.kept }} kept
        </p>
        <details v-if="change.removed.length > 0">
          <summary>Removed</summary>
          <ul>
            <li v-for="user in change.removed" :key="user.id">
              {{ user.email }}
            </li>
          </ul>
        </details>
        <details v-if="change.added.length > 0">
          <summary>Added</summary>
          <ul>
            <li v-for="email in change.added" :key="email">{{ email }}</li>
          </ul>
        </details>
        <p v-if="change.staff.length > 0">
          Already staff, and not changed: {{ change.staff.join(', ') }}
        </p>
      </div>
    </div>

    <button
      v-if="previewRoster.data.value && !applied"
      type="button"
      :disabled="busy"
      @click="apply"
    >
      Save this roster
    </button>

    <ErrorAlert v-if="error" :error="error">
      Could not do that. Check the addresses and try again.
    </ErrorAlert>
  </section>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed, ref, useId } from 'vue'

import { readAddresses } from '@/addresses'
import {
  getListMembersQueryKey,
  usePreviewRoster,
  useSetRoster,
} from '@/api/generated/endpoints'
import ErrorAlert from '@/components/ErrorAlert.vue'

/**
 * Replaces the students of a course with a pasted list. It shows what
 * changes before it saves.
 */
const props = defineProps<{ courseId: number }>()

const queryClient = useQueryClient()

const previewRoster = usePreviewRoster()

const setRoster = useSetRoster()

const id = useId()

const text = ref('')

/** The parts of the text that are not an address, when it was last sent. */
const wrong = ref<string[]>([])

const busy = computed(
  () => previewRoster.isPending.value || setRoster.isPending.value,
)

const applied = computed(() => setRoster.isSuccess.value)

const change = computed(
  () => setRoster.data.value ?? previewRoster.data.value ?? null,
)

const error = computed(() => previewRoster.error.value ?? setRoster.error.value)

/** Forget the last preview, because it no longer matches the text. */
function start(): void {
  wrong.value = []
  previewRoster.reset()
  setRoster.reset()
}

function ask(): void {
  start()
  const read = readAddresses(text.value)
  wrong.value = read.wrong

  if (read.wrong.length === 0) {
    previewRoster.mutate({
      courseId: props.courseId,
      data: { emails: read.addresses },
    })
  }
}

function apply(): void {
  setRoster.mutate(
    {
      courseId: props.courseId,
      data: { emails: readAddresses(text.value).addresses },
    },
    {
      onSettled: () =>
        queryClient.invalidateQueries({
          queryKey: getListMembersQueryKey(props.courseId),
        }),
    },
  )
}
</script>

<style scoped>
form {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.5rem;
}

textarea {
  width: min(100%, 30rem);
}
</style>

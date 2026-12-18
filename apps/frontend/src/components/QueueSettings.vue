<template>
  <details>
    <summary>Queue settings</summary>

    <form class="settings" @submit.prevent="save">
      <fieldset :disabled="busy">
        <legend>Start from a preset</legend>
        <button
          v-for="preset in PRESETS"
          :key="preset.label"
          type="button"
          @click="Object.assign(draft, preset.fields)"
        >
          {{ preset.label }}
        </button>
      </fieldset>

      <fieldset :disabled="busy">
        <legend>What students fill in</legend>
        <div v-for="field in FIELDS" :key="field.name">
          <label :for="`${id}-${field.name}`">{{ field.label }}</label>
          <select :id="`${id}-${field.name}`" v-model="draft[field.name]">
            <option
              v-for="setting in SETTINGS"
              :key="setting.value"
              :value="setting.value"
            >
              {{ setting.label }}
            </option>
          </select>
        </div>
      </fieldset>

      <button type="submit" :disabled="busy">Save settings</button>
    </form>

    <p role="status">
      <template v-if="saved">Settings saved.</template>
    </p>

    <ErrorAlert v-if="problem" :error="editQueue.error.value">
      {{ problem }}
    </ErrorAlert>
  </details>
</template>

<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { computed, reactive, useId, watch } from 'vue'

import { ApiError } from '@/api/client'
import { useEditQueue } from '@/api/generated/endpoints'
import type { FieldSetting, FieldSettingsPublic } from '@/api/generated/schemas'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { readQueueAgain } from '@/composables/useQueueChanges'

/** A form that sets which fields of an entry a queue asks for. */
const props = defineProps<{
  queueId: number
  fields: FieldSettingsPublic
}>()

const FIELDS: { name: keyof FieldSettingsPublic; label: string }[] = [
  { name: 'description', label: 'Description' },
  { name: 'location', label: 'Location' },
  { name: 'meeting_link', label: 'Meeting link' },
]

const SETTINGS: { value: FieldSetting; label: string }[] = [
  { value: 'required', label: 'Required' },
  { value: 'optional', label: 'Optional' },
  { value: 'off', label: 'Off' },
]

const PRESETS: { label: string; fields: FieldSettingsPublic }[] = [
  {
    label: 'In person',
    fields: {
      description: 'required',
      location: 'required',
      meeting_link: 'off',
    },
  },
  {
    label: 'Remote',
    fields: {
      description: 'required',
      location: 'off',
      meeting_link: 'required',
    },
  },
  {
    label: 'Hybrid',
    fields: {
      description: 'required',
      location: 'optional',
      meeting_link: 'optional',
    },
  },
]

const queryClient = useQueryClient()

const editQueue = useEditQueue({
  mutation: {
    onSettled: () => readQueueAgain(queryClient, props.queueId),
  },
})

/** Whether a save, or the read of the queue after it, still runs. */
const busy = computed(() => editQueue.isPending.value)

const id = useId()

const draft = reactive<FieldSettingsPublic>({ ...props.fields })

for (const { name } of FIELDS) {
  watch(
    () => props.fields[name],
    (current) => {
      draft[name] = current
    },
  )
}

const PROBLEMS = new Map([
  [403, 'Only admins of this course can change this queue.'],
  [404, 'This queue no longer exists.'],
])

const problem = computed(() => {
  const error = editQueue.error.value

  if (error === null) {
    return null
  }

  const known =
    error instanceof ApiError ? PROBLEMS.get(error.status) : undefined

  return known ?? 'Could not save the settings. Try again.'
})

/** Whether the form shows what the last change saved. */
const saved = computed(
  () =>
    editQueue.isSuccess.value &&
    FIELDS.every(({ name }) => draft[name] === props.fields[name]),
)

function save(): void {
  editQueue.mutate({
    queueId: props.queueId,
    data: { fields: { ...draft } },
  })
}
</script>

<style scoped>
.settings {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1rem;
}
</style>

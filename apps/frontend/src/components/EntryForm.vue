<template>
  <form ref="form" class="entry-form" @submit.prevent="send">
    <div v-if="fields.description !== 'off'">
      <label :for="`${id}-description`">
        What do you need help with?{{ hint(fields.description) }}
      </label>
      <textarea
        :id="`${id}-description`"
        v-model="draft.description"
        :required="fields.description === 'required'"
        maxlength="500"
      />
    </div>

    <div v-if="fields.location !== 'off'">
      <label :for="`${id}-location`">
        Where are you?{{ hint(fields.location) }}
      </label>
      <input
        :id="`${id}-location`"
        v-model="draft.location"
        type="text"
        :required="fields.location === 'required'"
        maxlength="200"
      />
    </div>

    <div v-if="fields.meeting_link !== 'off'">
      <label :for="`${id}-meeting-link`">
        Meeting link{{ hint(fields.meeting_link) }}
      </label>
      <input
        :id="`${id}-meeting-link`"
        v-model="draft.meeting_link"
        type="url"
        :required="fields.meeting_link === 'required'"
        maxlength="2000"
        placeholder="https://"
      />
    </div>

    <button type="submit" :disabled="busy">{{ action }}</button>
  </form>
</template>

<script setup lang="ts">
import { nextTick, reactive, useId, useTemplateRef, watch } from 'vue'

import type {
  EntryUpdate,
  FieldSetting,
  FieldSettingsPublic,
} from '@/api/generated/schemas'

/** A form for the fields of an entry that a queue asks for. */
const props = defineProps<{
  fields: FieldSettingsPublic
  /** The values the entry has now. Without them, the form starts empty. */
  saved?: EntryUpdate
  /** The words on the button that sends the form. */
  action: string
  busy: boolean
}>()

const emit = defineEmits<{
  /** The user sent the form. A field with no value, or that is off, is null. */
  send: [values: EntryUpdate]
}>()

const id = useId()

const form = useTemplateRef('form')

const draft = reactive({ description: '', location: '', meeting_link: '' })

const FIELDS = ['description', 'location', 'meeting_link'] as const

for (const field of FIELDS) {
  watch(
    () => props.saved?.[field],
    (current) => {
      draft[field] = current ?? ''
    },
    { immediate: true },
  )
}

/** Mark a field that the user may leave empty. */
function hint(setting: FieldSetting): string {
  return setting === 'optional' ? ' (optional)' : ''
}

/**
 * Send the values, without the spaces around them. The browser accepts
 * spaces in a required field, so check the form again without them.
 */
async function send(): Promise<void> {
  for (const field of FIELDS) {
    draft[field] = draft[field].trim()
  }

  await nextTick()

  if (form.value?.reportValidity() !== true) {
    return
  }

  emit('send', {
    description: valueOf('description'),
    location: valueOf('location'),
    meeting_link: valueOf('meeting_link'),
  })
}

/** Return the draft of a field, or null for no value. */
function valueOf(field: (typeof FIELDS)[number]): string | null {
  return props.fields[field] === 'off' || draft[field] === ''
    ? null
    : draft[field]
}
</script>

<style scoped>
.entry-form {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.5rem;
}
</style>

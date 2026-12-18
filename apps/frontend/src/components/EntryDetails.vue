<template>
  <p v-if="entry.description">{{ entry.description }}</p>
  <p v-if="entry.location">Location: {{ entry.location }}</p>
  <p v-if="entry.meeting_link">
    Meeting link:
    <a :href="entry.meeting_link" target="_blank" rel="noopener noreferrer">
      {{ entry.meeting_link }}
    </a>
  </p>
</template>

<script setup lang="ts">
import type { EntryPublic } from '@/api/generated/schemas'

/** Shows each field of an entry that has a value. */
defineProps<{ entry: EntryPublic }>()
</script>

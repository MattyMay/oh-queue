<template>
  <main :aria-busy="loading">
    <RouterLink
      v-if="queue.data.value"
      :to="{ name: 'course', params: { courseId: queue.data.value.course_id } }"
    >
      Back to the course
    </RouterLink>

    <LoadingSkeleton v-if="loading" label="Loading the queue">
      <h1><SkeletonBar width="8em" /></h1>
      <SkeletonBar width="16em" />
    </LoadingSkeleton>

    <p v-else-if="problem" role="alert">{{ problem }}</p>

    <template v-else-if="queue.data.value && entries.data.value">
      <h1>{{ queue.data.value.name }}</h1>

      <StudentQueue
        v-if="entries.data.value.role === 'Student'"
        :queue-id="queueId"
        :links="queue.data.value.links"
        :entries="entries.data.value"
      />

      <StaffQueue v-else :queue-id="queueId" :entries="entries.data.value" />
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import { ApiError } from '@/api/client'
import { useListEntries, useReadQueue } from '@/api/generated/endpoints'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import SkeletonBar from '@/components/SkeletonBar.vue'
import StaffQueue from '@/components/StaffQueue.vue'
import StudentQueue from '@/components/StudentQueue.vue'
import { useQueueChanges } from '@/composables/useQueueChanges'

const props = defineProps<{ queueId: number }>()

const queue = useReadQueue(() => props.queueId)

const entries = useListEntries(() => props.queueId)

useQueueChanges(() => props.queueId)

const loading = computed(() => queue.isPending.value || entries.isPending.value)

const PROBLEMS = new Map([
  [401, 'Sign in to see this queue.'],
  [403, 'You are not a member of the course of this queue.'],
  [404, 'There is no such queue.'],
])

const problem = computed(() => {
  const error = queue.error.value ?? entries.error.value

  if (error === null) {
    return null
  }

  const known =
    error instanceof ApiError ? PROBLEMS.get(error.status) : undefined

  return known ?? 'Could not load this queue. Reload the page to try again.'
})
</script>

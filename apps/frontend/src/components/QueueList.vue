<template>
  <section :aria-busy="queues.isPending.value" aria-labelledby="queues-heading">
    <h2 id="queues-heading">Queues</h2>

    <LoadingSkeleton v-if="queues.isPending.value" label="Loading the queues">
      <ul>
        <li v-for="n in 2" :key="n"><SkeletonBar width="10em" /></li>
      </ul>
    </LoadingSkeleton>

    <ErrorAlert v-else-if="queues.error.value" :error="queues.error.value">
      Could not load the queues. Reload the page to try again.
    </ErrorAlert>

    <p v-else-if="queues.data.value?.data.length === 0">
      This course has no queues yet.
    </p>

    <ul v-else>
      <li v-for="queue in queues.data.value?.data" :key="queue.id">
        <RouterLink :to="{ name: 'queue', params: { queueId: queue.id } }">
          {{ queue.name }}
        </RouterLink>
        ({{ queue.open ? 'open' : 'closed' }})
      </li>
    </ul>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'

import { useListQueues } from '@/api/generated/endpoints'
import ErrorAlert from '@/components/ErrorAlert.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import SkeletonBar from '@/components/SkeletonBar.vue'
import { untilNextChange } from '@/openings'

/** Lists the queues of a course, each a link to its page, and whether it is open. */
const props = defineProps<{ courseId: number }>()

const queues = useListQueues(() => props.courseId, {
  query: {
    refetchInterval: ({ state }) =>
      untilNextChange(state.data?.data.map((queue) => queue.next_change) ?? []),
  },
})
</script>

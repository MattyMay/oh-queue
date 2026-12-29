<template>
  <main :aria-busy="course.isPending.value">
    <RouterLink :to="{ name: 'home' }">All courses</RouterLink>

    <LoadingSkeleton v-if="course.isPending.value" label="Loading the course">
      <h1><SkeletonBar width="10em" /></h1>
    </LoadingSkeleton>

    <ErrorAlert v-else-if="problem" :error="course.error.value">
      {{ problem }}
    </ErrorAlert>

    <template v-else-if="course.data.value">
      <h1>{{ course.data.value.name }}</h1>

      <RouterLink
        v-if="course.data.value.links.members"
        :to="{ name: 'members', params: { courseId } }"
      >
        Members
      </RouterLink>

      <QueueList :course-id="courseId" />
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import { ApiError } from '@/api/client'
import { useReadCourse } from '@/api/generated/endpoints'
import ErrorAlert from '@/components/ErrorAlert.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import QueueList from '@/components/QueueList.vue'
import SkeletonBar from '@/components/SkeletonBar.vue'

const props = defineProps<{ courseId: number }>()

const course = useReadCourse(() => props.courseId)

const PROBLEMS = new Map([
  [401, 'Sign in to see this course.'],
  [403, 'You are not a member of this course.'],
  [404, 'There is no such course.'],
])

const problem = computed(() => {
  const error = course.error.value

  if (error === null) {
    return null
  }

  const known =
    error instanceof ApiError ? PROBLEMS.get(error.status) : undefined

  return known ?? 'Could not load this course. Reload the page to try again.'
})
</script>

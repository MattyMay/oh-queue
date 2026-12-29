<template>
  <main :aria-busy="members.isPending.value">
    <RouterLink :to="{ name: 'course', params: { courseId } }">
      Back to the course
    </RouterLink>

    <h1>Members</h1>

    <LoadingSkeleton v-if="members.isPending.value" label="Loading the members">
      <ul>
        <li v-for="n in 3" :key="n"><SkeletonBar width="16em" /></li>
      </ul>
    </LoadingSkeleton>

    <ErrorAlert v-else-if="problem" :error="members.error.value">
      {{ problem }}
    </ErrorAlert>

    <template v-else-if="members.data.value">
      <RosterForm :course-id="courseId" />
      <StaffForm :course-id="courseId" />
      <MemberList :course-id="courseId" :members="members.data.value.data" />
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import { ApiError } from '@/api/client'
import { useListMembers } from '@/api/generated/endpoints'
import ErrorAlert from '@/components/ErrorAlert.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import MemberList from '@/components/MemberList.vue'
import RosterForm from '@/components/RosterForm.vue'
import SkeletonBar from '@/components/SkeletonBar.vue'
import StaffForm from '@/components/StaffForm.vue'

const props = defineProps<{ courseId: number }>()

const members = useListMembers(() => props.courseId)

const PROBLEMS = new Map([
  [401, 'Sign in to see these members.'],
  [403, 'Only admins of this course can see its members.'],
  [404, 'There is no such course.'],
])

const problem = computed(() => {
  const error = members.error.value

  if (error === null) {
    return null
  }

  const known =
    error instanceof ApiError ? PROBLEMS.get(error.status) : undefined

  return known ?? 'Could not load the members. Reload the page to try again.'
})
</script>

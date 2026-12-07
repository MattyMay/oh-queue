<template>
  <section :aria-busy="courses.isPending.value">
    <LoadingSkeleton
      v-if="courses.isPending.value"
      label="Loading your courses"
    >
      <ul>
        <li v-for="n in 3" :key="n"><SkeletonBar width="14em" /></li>
      </ul>
    </LoadingSkeleton>

    <ErrorAlert v-else-if="courses.error.value" :error="courses.error.value">
      Could not load your courses. Reload the page to try again.
    </ErrorAlert>

    <p v-else-if="courses.data.value?.data.length === 0">
      You are not in any course yet.
    </p>

    <ul v-else>
      <li v-for="course in courses.data.value?.data" :key="course.id">
        <RouterLink :to="{ name: 'course', params: { courseId: course.id } }">
          {{ course.name }}
        </RouterLink>
        ({{ course.role }})
      </li>
    </ul>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'

import { useListCourses } from '@/api/generated/endpoints'
import ErrorAlert from '@/components/ErrorAlert.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import SkeletonBar from '@/components/SkeletonBar.vue'

const courses = useListCourses()
</script>

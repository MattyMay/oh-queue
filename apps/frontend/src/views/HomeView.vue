<template>
  <main>
    <template v-if="user">
      <h1>Your courses</h1>

      <CourseList />
    </template>

    <h1 v-else-if="!loading && !error">Sign in to see your courses</h1>
  </main>
</template>

<script setup lang="ts">
import CourseList from '@/components/CourseList.vue'
import { useAuth } from '@/composables/useAuth'

const { user, loading, error } = useAuth()
</script>

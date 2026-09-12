<template>
  <header class="site-header">
    <RouterLink :to="{ name: 'home' }" class="site-name">oh-queue</RouterLink>

    <UserMenu />
  </header>

  <RouterView />
</template>

<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'

import UserMenu from '@/components/UserMenu.vue'
</script>

<style scoped>
.site-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 1rem;
}

.site-name {
  font-size: 1.5rem;
  font-weight: 600;
  text-decoration: none;
}
</style>

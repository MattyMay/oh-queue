<template>
  <div class="user-menu" :aria-busy="loading">
    <p v-if="wrongDomain" role="alert">
      Sign in with your university Google account.
    </p>

    <LoadingSkeleton v-if="loading" label="Checking who is signed in">
      <SkeletonBar class="avatar" />
    </LoadingSkeleton>

    <ErrorAlert v-else-if="error" :error="error">
      Could not check who is signed in. Reload the page to try again.
    </ErrorAlert>

    <div v-else-if="user" ref="root" class="dropdown" @focusout="onFocusOut">
      <button
        ref="toggle"
        type="button"
        class="avatar-button"
        :aria-expanded="open"
        aria-controls="user-menu-panel"
        @click="open = !open"
      >
        <!-- Google serves profile pictures only without a Referer header. -->
        <img
          v-if="user.picture_url && !pictureFailed"
          class="avatar"
          :src="user.picture_url"
          alt=""
          referrerpolicy="no-referrer"
          @error="pictureFailed = true"
        />
        <span v-else class="avatar placeholder" aria-hidden="true">{{
          initials
        }}</span>
        <span class="visually-hidden">Account menu for {{ fullName }}</span>
      </button>

      <div v-show="open" id="user-menu-panel" class="panel">
        <p class="name">{{ fullName }}</p>
        <p class="email">{{ user.email }}</p>

        <label class="theme">
          Dark mode
          <input v-model="dark" class="switch" type="checkbox" role="switch" />
        </label>

        <button type="button" @click="signOut">Sign out</button>
      </div>
    </div>

    <button v-else type="button" @click="signIn">Sign in with Google</button>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from 'vue'

import ErrorAlert from '@/components/ErrorAlert.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import SkeletonBar from '@/components/SkeletonBar.vue'
import { useAuth } from '@/composables/useAuth'
import { useTheme } from '@/composables/useTheme'

const { user, loading, error, signIn, signOut } = useAuth()

const { dark } = useTheme()

const wrongDomain =
  new URLSearchParams(window.location.search).get('error') === 'domain'

const open = ref(false)

const pictureFailed = ref(false)

const root = useTemplateRef<HTMLElement>('root')

const toggle = useTemplateRef<HTMLButtonElement>('toggle')

const fullName = computed(() =>
  user.value ? `${user.value.first_name} ${user.value.last_name}` : '',
)

const initials = computed(() =>
  user.value
    ? `${user.value.first_name.charAt(0)}${user.value.last_name.charAt(0)}`
    : '',
)

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKeydown)
})

function onDocumentClick(event: MouseEvent): void {
  const target = event.target

  if (target instanceof Node && !root.value?.contains(target)) {
    open.value = false
  }
}

function onKeydown(event: KeyboardEvent): void {
  if (open.value && event.key === 'Escape') {
    open.value = false
    toggle.value?.focus()
  }
}

function onFocusOut(event: FocusEvent): void {
  const next = event.relatedTarget

  if (next instanceof Node && !root.value?.contains(next)) {
    open.value = false
  }
}
</script>

<style scoped>
.user-menu {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.dropdown {
  position: relative;
}

.avatar-button {
  display: block;
  padding: 0;
  border-radius: 50%;
  line-height: 0;
}

.avatar {
  display: block;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: 50%;
  object-fit: cover;
}

.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  font-weight: 600;
  color: var(--color-heading);
  background: var(--color-background-soft);
}

.panel {
  position: absolute;
  top: calc(100% + 0.5rem);
  right: 0;
  z-index: 10;
  min-width: 14rem;
  padding: 0.75rem 1rem;
  border: 1px solid var(--color-border-hover);
  border-radius: 6px;
  background: var(--color-background);
  box-shadow: 0 4px 12px rgb(0 0 0 / 15%);
}

.name {
  color: var(--color-heading);
  font-weight: 600;
}

.email {
  margin-bottom: 0.75rem;
  overflow-wrap: anywhere;
}

.theme {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  margin-bottom: 0.75rem;
  cursor: pointer;
}

.switch {
  appearance: none;
  position: relative;
  flex-shrink: 0;
  width: 2.5rem;
  height: 1.4rem;
  border: 1px solid currentColor;
  border-radius: 999px;
  background: var(--color-background-mute);
  cursor: pointer;
  transition: background-color 0.2s;
}

.switch::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 0.15rem;
  width: 1rem;
  height: 1rem;
  border-radius: 50%;
  background: currentColor;
  transform: translateY(-50%);
  transition: transform 0.2s;
}

.switch:checked {
  border-color: var(--color-link);
  background: var(--color-link);
}

.switch:checked::before {
  background: var(--color-background);
  transform: translate(1.1rem, -50%);
}

.switch:focus-visible {
  outline: 2px solid var(--color-link);
  outline-offset: 2px;
}

@media (prefers-reduced-motion: reduce) {
  .switch,
  .switch::before {
    transition: none;
  }
}

@media (forced-colors: active) {
  .switch:checked {
    background: Highlight;
  }

  .switch:checked::before {
    background: Canvas;
  }
}
</style>

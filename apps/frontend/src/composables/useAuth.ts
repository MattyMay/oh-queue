import { useQueryClient } from '@tanstack/vue-query'
import { computed, type ComputedRef } from 'vue'

import { ApiError } from '@/api/client'
import {
  getReadMeQueryKey,
  useLogout,
  useReadMe,
} from '@/api/generated/endpoints'
import type { UserPublic } from '@/api/generated/schemas'

/** Who is signed in, and how to sign in or out. */
export interface Auth {
  /** The signed-in user, or `null` when nobody is signed in or the check failed. */
  user: ComputedRef<UserPublic | null>
  loading: ComputedRef<boolean>
  /** Why the app could not tell who is signed in, or `null` when it could. */
  error: ComputedRef<Error | null>
  signIn: () => void
  signOut: () => Promise<void>
}

const SIGN_IN_URL = '/api/v1/auth/login/google'

/**
 * Read who holds the session cookie, through the backend.
 *
 * Every component that calls this shares one cached answer. A 401 means
 * nobody is signed in. Any other failure is an `error`, not a sign-out.
 */
export function useAuth(): Auth {
  const queryClient = useQueryClient()
  const me = useReadMe({ query: { retry: false } })
  const logout = useLogout()

  const signedOut = computed(
    () => me.error.value instanceof ApiError && me.error.value.status === 401,
  )

  const user = computed(() =>
    signedOut.value ? null : (me.data.value ?? null),
  )

  const loading = computed(() => me.isPending.value)
  const error = computed(() => (signedOut.value ? null : me.error.value))

  function signIn(): void {
    window.location.assign(SIGN_IN_URL)
  }

  async function signOut(): Promise<void> {
    await logout.mutateAsync()
    await queryClient.resetQueries({ queryKey: getReadMeQueryKey() })
  }

  return { user, loading, error, signIn, signOut }
}

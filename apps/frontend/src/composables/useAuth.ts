import { useQueryClient } from '@tanstack/vue-query'
import { computed, type ComputedRef } from 'vue'

import { ApiError } from '@/api/client'
import {
  getReadMeQueryKey,
  useLogout,
  useReadMe,
} from '@/api/generated/endpoints'
import type { MePublic } from '@/api/generated/schemas'

/** Who is signed in, and how to sign in or out. */
export interface Auth {
  /** The signed-in user, or `null` when nobody is signed in or the check failed. */
  user: ComputedRef<MePublic | null>
  loading: ComputedRef<boolean>
  /** Why the app could not tell who is signed in, or `null` when it could. */
  error: ComputedRef<Error | null>
  signIn: () => void
  signOut: () => Promise<void>
}

const SIGN_IN_URL = '/api/v1/auth/login'

/** The first wait before a user with no photo is read again, in milliseconds. */
const FIRST_PHOTO_POLL = 250

/** The longest wait between two reads of a user with no photo, in milliseconds. */
const MAX_PHOTO_POLL_WAIT = 2_000

/**
 * How many times to read a user with no photo again, in each page load. A
 * read that fails counts too.
 */
const PHOTO_POLLS = 7

/**
 * Read who holds the session cookie, through the backend.
 *
 * Every component that calls this shares one cached answer. A 401 means
 * nobody is signed in. Any other failure is an `error`, not a sign-out.
 *
 * While the signed-in user has no photo, it reads them again, up to
 * `PHOTO_POLLS` times. The first wait is `FIRST_PHOTO_POLL`. Each wait
 * doubles, up to `MAX_PHOTO_POLL_WAIT`.
 */
export function useAuth(): Auth {
  const queryClient = useQueryClient()

  // The backend stores the photo just after a sign-in answers, so the
  // first read after a first sign-in has none.
  const me = useReadMe({
    query: {
      retry: false,
      refetchInterval: ({ state }) => {
        // TanStack counts a read that fails apart from one that succeeds.
        const reads = state.dataUpdateCount + state.errorUpdateCount

        return state.data !== undefined &&
          state.data.links.photo === null &&
          reads <= PHOTO_POLLS
          ? Math.min(FIRST_PHOTO_POLL * 2 ** (reads - 1), MAX_PHOTO_POLL_WAIT)
          : false
      },
    },
  })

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

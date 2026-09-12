import { ApiError } from './client'

const MAX_RETRIES = 3

const RETRYABLE_CLIENT_ERRORS = new Set([408, 429])

/**
 * Decide if a failed query runs again.
 *
 * Only a failure that can pass on the next try gets a retry: no answer, a
 * 5xx status, 408, or 429. Any other status, and a body that does not parse
 * or match its schema, gives the same result every time.
 *
 * @param failureCount How many times the query failed before this failure.
 * @param error What the query failed with.
 * @returns `true` to run the query again.
 */
export function retryQuery(failureCount: number, error: Error): boolean {
  if (failureCount >= MAX_RETRIES) {
    return false
  }

  if (error instanceof ApiError) {
    return error.status >= 500 || RETRYABLE_CLIENT_ERRORS.has(error.status)
  }

  return error instanceof TypeError
}

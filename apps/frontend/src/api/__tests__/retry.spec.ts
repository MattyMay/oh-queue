import { QueryClient } from '@tanstack/vue-query'
import { describe, it, expect } from 'vitest'
import { ZodError } from 'zod'

import { ApiError } from '../client'
import { retryQuery } from '../retry'

const URL = '/api/v1/courses/7'

describe('retryQuery', () => {
  it.each([401, 403, 404, 422])('does not retry a %i', (status) => {
    expect(retryQuery(0, new ApiError(status, URL, null))).toBe(false)
  })

  it.each([408, 429, 500, 503])('retries a %i', (status) => {
    expect(retryQuery(0, new ApiError(status, URL, null))).toBe(true)
  })

  it('retries a request that got no answer', () => {
    expect(retryQuery(0, new TypeError('Failed to fetch'))).toBe(true)
  })

  it('does not retry a body that does not match its schema', () => {
    expect(retryQuery(0, new ZodError([]))).toBe(false)
  })

  it('does not retry a body that is not JSON', () => {
    expect(retryQuery(0, new SyntaxError('Unexpected token'))).toBe(false)
  })

  it('gives up on a failure that keeps happening', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: retryQuery, retryDelay: 0 } },
    })

    const query = queryClient.fetchQuery({
      queryKey: ['always fails'],
      queryFn: () => Promise.reject(new ApiError(503, URL, null)),
    })

    await expect(query).rejects.toBeInstanceOf(ApiError)
  })
})

import { getResponse, type RequestHandler } from 'msw'

import type { Fetch } from '../client'

const ORIGIN = 'http://frontend.test'

/**
 * Build a `fetch` that answers from MSW handlers, for a test to provide.
 *
 * Nothing is intercepted. Only code that reads the provided `fetch` reaches
 * the handlers. A request that no handler matches answers 404.
 *
 * @param handlers The handlers to try, in order. Use the ones Orval generates.
 * @returns A `fetch` that resolves each request with the first handler that matches.
 */
export function fetchFrom(handlers: RequestHandler[]): Fetch {
  return async (input, init) => {
    const request = new Request(new URL(String(input), ORIGIN), init)
    const response = await getResponse(handlers, request)

    return response ?? new Response(null, { status: 404 })
  }
}

import { describe, it, expect } from 'vitest'
import { createApp } from 'vue'
import { ZodError } from 'zod'
import {
  ApiError,
  fetchKey,
  useApiClient,
  type ApiRequest,
  type Fetch,
} from '../client'
import { UserPublic } from '../generated/schemas'

const ME_URL = '/api/v1/auth/me'

const TESTER: UserPublic = {
  id: 1,
  email: 'tester@example.test',
  first_name: 'Test',
  last_name: 'Er',
  picture_url: null,
  is_superuser: false,
}

describe('useApiClient', () => {
  it('resolves to a body that matches its schema', async () => {
    const request = clientAnswering(Response.json({ ...TESTER }))

    await expect(request(ME_URL, { schema: UserPublic })).resolves.toEqual(
      TESTER,
    )
  })

  it('refuses a body that does not match its schema', async () => {
    const request = clientAnswering(Response.json({ email: TESTER.email }))

    await expect(
      request(ME_URL, { schema: UserPublic }),
    ).rejects.toBeInstanceOf(ZodError)
  })

  it('carries a documented error body', async () => {
    const request = clientAnswering(
      Response.json({ detail: 'Not authenticated' }, { status: 401 }),
    )

    const answer = request(ME_URL, { schema: UserPublic })

    await expect(answer).rejects.toBeInstanceOf(ApiError)
    await expect(answer).rejects.toMatchObject({
      status: 401,
      body: { detail: 'Not authenticated' },
    })
  })

  it('carries the id that the response gives the request', async () => {
    const request = clientAnswering(
      Response.json(
        { detail: 'Internal Server Error' },
        { status: 500, headers: { 'X-Request-ID': 'c0d65323a7dc' } },
      ),
    )

    await expect(request(ME_URL, { schema: UserPublic })).rejects.toMatchObject(
      { requestId: 'c0d65323a7dc' },
    )
  })

  it('carries null for a request whose response gives no id', async () => {
    const request = clientAnswering(
      Response.json({ detail: 'Not authenticated' }, { status: 401 }),
    )

    await expect(request(ME_URL, { schema: UserPublic })).rejects.toMatchObject(
      { requestId: null },
    )
  })

  it('carries null for an error body that is not JSON', async () => {
    const request = clientAnswering(
      new Response('<h1>Bad Gateway</h1>', {
        status: 502,
        headers: { 'content-type': 'text/html' },
      }),
    )

    await expect(request(ME_URL, { schema: UserPublic })).rejects.toMatchObject(
      {
        status: 502,
        body: null,
      },
    )
  })

  it('carries null for a JSON error body in another shape', async () => {
    const request = clientAnswering(
      Response.json({ message: 'Bad Gateway' }, { status: 502 }),
    )

    await expect(request(ME_URL, { schema: UserPublic })).rejects.toMatchObject(
      {
        status: 502,
        body: null,
      },
    )
  })

  it('fails loudly on an error body that says it is JSON and is not', async () => {
    const request = clientAnswering(
      new Response('{"detail":', {
        status: 500,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await expect(
      request(ME_URL, { schema: UserPublic }),
    ).rejects.toBeInstanceOf(SyntaxError)
  })
})

function clientAnswering(response: Response): ApiRequest {
  const answer: Fetch = async () => response

  return createApp({})
    .provide(fetchKey, answer)
    .runWithContext(() => useApiClient())
}

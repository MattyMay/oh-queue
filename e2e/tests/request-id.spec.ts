import { test, expect } from '../fixtures'

test('gives each API request one id that the client does not choose', async ({
  request,
}) => {
  const response = await request.get('/api/v1/health', {
    headers: { 'X-Request-ID': 'chosen-by-client' },
  })

  const ids = response
    .headersArray()
    .filter(({ name }) => name.toLowerCase() === 'x-request-id')
  expect(ids).toHaveLength(1)
  expect(ids[0]?.value).toMatch(/^[0-9a-f]{32}$/)
})

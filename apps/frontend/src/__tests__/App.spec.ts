import { describe, it, expect } from 'vitest'
import App from '@/App.vue'
import { mountWithApi } from '@/api/__tests__/mountWithApi'

describe('App', () => {
  it('links the header to the home page', async () => {
    const wrapper = await mountWithApi(App, [], { path: '/courses/7' })

    expect(wrapper.get('header a').attributes('href')).toBe('/')
  })
})

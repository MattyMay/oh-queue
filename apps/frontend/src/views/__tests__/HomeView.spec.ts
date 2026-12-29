import { describe, it, expect } from 'vitest'
import { http, HttpResponse } from 'msw'
import HomeView from '../HomeView.vue'
import { courseLinks, coursesLinks } from '@/api/__tests__/links'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import {
  getListCoursesMockHandler200,
  getReadMeMockHandler200,
  getReadMeMockHandler401,
} from '@/api/generated/endpoints.msw'

const COURSES = getListCoursesMockHandler200({
  data: [
    {
      id: 1,
      name: 'EECS 280',
      timezone: 'America/Detroit',
      role: 'Admin',
      links: courseLinks(1),
    },
  ],
  links: coursesLinks(),
})

describe('HomeView', () => {
  it('lists the courses of the signed-in user', async () => {
    const signedIn = getReadMeMockHandler200({
      id: 1,
      email: 'tester@example.test',
      first_name: 'Test',
      last_name: 'Er',
      picture_url: null,
      is_superuser: false,
      links: { self: { href: '/api/v1/auth/me', method: 'GET' }, photo: null },
    })

    const wrapper = await mountWithApi(HomeView, [signedIn, COURSES])

    expect(wrapper.text()).toContain('EECS 280')
  })

  it('lists no courses when nobody is signed in', async () => {
    const signedOut = getReadMeMockHandler401({ detail: 'Not authenticated' })

    const wrapper = await mountWithApi(HomeView, [signedOut, COURSES])

    expect(wrapper.text()).not.toContain('EECS 280')
  })

  it('asks a visitor to sign in', async () => {
    const signedOut = getReadMeMockHandler401({ detail: 'Not authenticated' })

    const wrapper = await mountWithApi(HomeView, [signedOut, COURSES])

    expect(wrapper.get('h1').text()).toMatch(/sign in/i)
  })

  it('asks nobody to sign in until the backend answers', async () => {
    const neverAnswers = http.get(
      '*/api/v1/auth/me',
      () => new Promise<never>(() => {}),
    )

    const wrapper = await mountWithApi(HomeView, [neverAnswers, COURSES])

    expect(wrapper.find('h1').exists()).toBe(false)
  })

  it('asks nobody to sign in when the backend fails', async () => {
    const failing = http.get('*/api/v1/auth/me', () =>
      HttpResponse.json({ detail: 'Internal Server Error' }, { status: 500 }),
    )

    const wrapper = await mountWithApi(HomeView, [failing, COURSES])

    expect(wrapper.find('h1').exists()).toBe(false)
  })
})

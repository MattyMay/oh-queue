import { describe, it, expect } from 'vitest'
import { http, HttpResponse } from 'msw'
import App from '@/App.vue'
import { courseLinks, queueLinks, queuesLinks } from '@/api/__tests__/links'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import {
  getListQueuesMockHandler200,
  getReadCourseMockHandler200,
} from '@/api/generated/endpoints.msw'

const FIELDS = {
  description: 'required',
  location: 'off',
  meeting_link: 'off',
} as const

describe('the course page', () => {
  it('names the course', async () => {
    const wrapper = await mountWithApi(
      App,
      [
        getReadCourseMockHandler200({
          id: 7,
          name: 'EECS 280',
          timezone: 'America/Detroit',
          role: 'Student',
          links: courseLinks(7),
        }),
      ],
      { path: '/courses/7' },
    )

    expect(wrapper.get('h1').text()).toBe('EECS 280')
  })

  it('asks for the course it was given', async () => {
    const onlySeven = http.get('*/api/v1/courses/7', () =>
      HttpResponse.json({
        id: 7,
        name: 'EECS 280',
        timezone: 'America/Detroit',
        role: 'Student',
        links: courseLinks(7),
      }),
    )

    const wrapper = await mountWithApi(App, [onlySeven], { path: '/courses/7' })

    expect(wrapper.find('h1').exists()).toBe(true)
  })

  it.each([
    [401, /sign in/i],
    [403, /member/i],
    [404, /no such/i],
    [500, /could not/i],
  ])('explains a %i answer', async (status, keyword) => {
    const failing = http.get('*/api/v1/courses/7', () =>
      HttpResponse.json({ detail: 'refused' }, { status }),
    )

    const wrapper = await mountWithApi(App, [failing], { path: '/courses/7' })

    expect(wrapper.get('main [role="alert"]').text()).toMatch(keyword)
  })

  it('shows a loading status until the course arrives', async () => {
    const neverAnswers = http.get(
      '*/api/v1/courses/7',
      () => new Promise<never>(() => {}),
    )

    const wrapper = await mountWithApi(App, [neverAnswers], {
      path: '/courses/7',
    })

    expect(wrapper.get('main [role="status"]').text()).not.toBe('')
    expect(wrapper.get('main').attributes('aria-busy')).toBe('true')
  })

  it('links to each queue of the course', async () => {
    const wrapper = await mountWithApi(
      App,
      [
        getReadCourseMockHandler200({
          id: 7,
          name: 'EECS 280',
          timezone: 'America/Detroit',
          role: 'Student',
          links: courseLinks(7),
        }),
        getListQueuesMockHandler200({
          data: [
            {
              id: 5,
              course_id: 7,
              name: 'Lab',
              fields: FIELDS,
              hours_source: null,
              open: true,
              open_by_hours: false,
              next_change: null,
              links: queueLinks(5, 7),
            },
            {
              id: 6,
              course_id: 7,
              name: 'Office hours',
              fields: FIELDS,
              hours_source: null,
              open: true,
              open_by_hours: false,
              next_change: null,
              links: queueLinks(6, 7),
            },
          ],
          links: queuesLinks(7),
        }),
      ],
      { path: '/courses/7' },
    )

    const links = wrapper
      .findAll('main section a')
      .map((a) => [a.text(), a.attributes('href')])

    expect(links).toEqual([
      ['Lab', '/queues/5'],
      ['Office hours', '/queues/6'],
    ])
  })

  it.each([true, false])(
    'links to the members only when the course does (%s)',
    async (offered) => {
      const wrapper = await mountWithApi(
        App,
        [
          getReadCourseMockHandler200({
            id: 7,
            name: 'EECS 280',
            timezone: 'America/Detroit',
            role: 'Student',
            links: courseLinks(7, ...(offered ? (['members'] as const) : [])),
          }),
          getListQueuesMockHandler200({ data: [], links: queuesLinks(7) }),
        ],
        { path: '/courses/7' },
      )

      expect(wrapper.find('main a[href="/courses/7/members"]').exists()).toBe(
        offered,
      )
    },
  )

  it('shows no queue links for a course without queues', async () => {
    const wrapper = await mountWithApi(
      App,
      [
        getReadCourseMockHandler200({
          id: 7,
          name: 'EECS 280',
          timezone: 'America/Detroit',
          role: 'Student',
          links: courseLinks(7),
        }),
        getListQueuesMockHandler200({ data: [], links: queuesLinks(7) }),
      ],
      { path: '/courses/7' },
    )

    expect(wrapper.find('main section').exists()).toBe(true)
    expect(wrapper.findAll('main section a')).toHaveLength(0)
    expect(wrapper.find('main section [role="alert"]').exists()).toBe(false)
  })
})

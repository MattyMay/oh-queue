import { describe, it, expect } from 'vitest'
import { http, HttpResponse } from 'msw'
import CourseList from '../CourseList.vue'
import { coursesLinks } from '@/api/__tests__/links'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import { course } from '@/api/__tests__/resources'
import { getListCoursesMockHandler200 } from '@/api/generated/endpoints.msw'

describe('CourseList', () => {
  it('names each course and the role the user has in it', async () => {
    const wrapper = await mountWithApi(CourseList, [
      getListCoursesMockHandler200({
        data: [
          course({ id: 1, name: 'EECS 280', role: 'Staff' }),
          course({ id: 2, name: 'EECS 281', role: 'Student' }),
        ],
        links: coursesLinks(),
      }),
    ])

    const items = wrapper.findAll('li').map((item) => item.text())
    expect(items).toEqual(['EECS 280 (Staff)', 'EECS 281 (Student)'])
  })

  it('links each course to its page', async () => {
    const wrapper = await mountWithApi(CourseList, [
      getListCoursesMockHandler200({
        data: [course({ id: 7 })],
        links: coursesLinks(),
      }),
    ])

    expect(wrapper.get('li a').attributes('href')).toBe('/courses/7')
  })

  it('says so when the user is in no course', async () => {
    const wrapper = await mountWithApi(CourseList, [
      getListCoursesMockHandler200({ data: [], links: coursesLinks() }),
    ])

    expect(wrapper.find('li').exists()).toBe(false)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.get('p').text()).not.toBe('')
  })

  it('reports a backend failure', async () => {
    const failing = http.get('*/api/v1/courses', () =>
      HttpResponse.json({ detail: 'Internal Server Error' }, { status: 500 }),
    )

    const wrapper = await mountWithApi(CourseList, [failing])

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.find('li').exists()).toBe(false)
  })

  it('shows a loading status until the courses arrive', async () => {
    const neverAnswers = http.get(
      '*/api/v1/courses',
      () => new Promise<never>(() => {}),
    )

    const wrapper = await mountWithApi(CourseList, [neverAnswers])

    expect(wrapper.get('[role="status"]').text()).not.toBe('')
    expect(wrapper.get('section').attributes('aria-busy')).toBe('true')
  })
})

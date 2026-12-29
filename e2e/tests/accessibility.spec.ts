import { E2E_ADMIN } from '../api'
import {
  addHours,
  test,
  expect,
  joinQueue,
  setFields,
  wcagViolations,
} from '../fixtures'

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`in ${colorScheme} mode`, () => {
    test.use({ colorScheme })

    test('the home page meets WCAG 2.1 AA for a visitor', async ({ page }) => {
      await page.goto('/')
      await expect(page.getByRole('button', { name: 'sign in' })).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the home page meets WCAG 2.1 AA for a signed-in user', async ({
      signedInPage,
    }) => {
      await signedInPage.goto('/')
      await expect(
        signedInPage.getByRole('heading', { name: 'courses' }),
      ).toBeVisible()
      await expect(signedInPage.getByRole('status')).toHaveCount(0)

      expect(await wcagViolations(signedInPage)).toEqual([])
    })

    test('the open account menu meets WCAG 2.1 AA', async ({
      signedInPage,
    }) => {
      await signedInPage.goto('/')
      await signedInPage.getByRole('button', { name: 'account' }).click()
      await expect(
        signedInPage.getByRole('button', { name: 'sign out' }),
      ).toBeVisible()

      expect(await wcagViolations(signedInPage)).toEqual([])
    })

    test('the course page with its queues meets WCAG 2.1 AA', async ({
      queue,
      pageAs,
    }) => {
      const page = await pageAs(queue.student)
      await page.goto(`/courses/${queue.courseId}`)
      await expect(page.getByRole('link', { name: queue.name })).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for a student who can join', async ({
      queue,
      pageAs,
    }) => {
      const page = await pageAs(queue.student)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByLabel('need help')).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for a waiting student', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      await joinQueue(await apiAs(queue.student), queue.id)
      const page = await pageAs(queue.student)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByTestId('place')).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for a student being helped', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      const entryId = await joinQueue(await apiAs(queue.student), queue.id)
      const help = await (
        await apiAs(queue.staff)
      ).post(`/api/v1/entries/${entryId}/help`)
      expect(help.ok()).toBe(true)
      const page = await pageAs(queue.student)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByRole('main')).toContainText(queue.staff)

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for staff with an open entry', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      await joinQueue(await apiAs(queue.student), queue.id)
      const page = await pageAs(queue.staff)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByRole('listitem')).toHaveCount(1)

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for staff with no open entry', async ({
      queue,
      pageAs,
    }) => {
      const page = await pageAs(queue.staff)
      await page.goto(`/queues/${queue.id}`)
      await expect(
        page.getByRole('heading', { name: queue.name }),
      ).toBeVisible()
      await expect(page.getByRole('status')).toHaveCount(0)

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for a student when it is closed', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      const staff = await apiAs(queue.staff)
      const closed = await staff.post(`/api/v1/queues/${queue.id}/close`)
      expect(closed.ok()).toBe(true)
      const page = await pageAs(queue.student)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByTestId('opening')).toContainText(/closed/i)

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the question before a queue opens outside of its hours meets WCAG 2.1 AA', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      const inAWeek = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000)
      await addHours(await apiAs(E2E_ADMIN), queue.id, inAWeek)
      const page = await pageAs(queue.staff)
      await page.goto(`/queues/${queue.id}`)
      await page.getByRole('button', { name: 'close' }).click()
      await page.getByRole('button', { name: 'open' }).click()
      await expect(page.getByRole('dialog')).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the members page meets WCAG 2.1 AA with a preview of a roster', async ({
      queue,
      pageAs,
    }) => {
      const page = await pageAs(E2E_ADMIN)
      await page.goto(`/courses/${queue.courseId}/members`)
      await page.getByLabel('every student').fill('new@example.test')
      await page.getByRole('button', { name: 'preview' }).click()
      await expect(page.getByTestId('roster-change')).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the open queue settings meet WCAG 2.1 AA', async ({
      queue,
      pageAs,
    }) => {
      const page = await pageAs(E2E_ADMIN)
      await page.goto(`/queues/${queue.id}`)
      await page.getByText('queue settings').click()
      await expect(page.getByRole('button', { name: 'save' })).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA when it asks for every field', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      await setFields(await apiAs(E2E_ADMIN), queue.id, 'optional')
      const page = await pageAs(queue.student)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByLabel('link')).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the queue page meets WCAG 2.1 AA for staff with a meeting link', async ({
      queue,
      pageAs,
      apiAs,
    }) => {
      await setFields(await apiAs(E2E_ADMIN), queue.id, 'optional')
      await joinQueue(await apiAs(queue.student), queue.id, {
        location: 'Table 4',
        meeting_link: 'https://meet.example/ada',
      })
      const page = await pageAs(queue.staff)
      await page.goto(`/queues/${queue.id}`)
      await expect(page.getByRole('listitem').getByRole('link')).toBeVisible()

      expect(await wcagViolations(page)).toEqual([])
    })

    test('the course page meets WCAG 2.1 AA when it shows a problem', async ({
      signedInPage,
    }) => {
      await signedInPage.goto('/courses/2147483647')
      await expect(signedInPage.getByRole('alert')).toBeVisible()

      expect(await wcagViolations(signedInPage)).toEqual([])
    })
  })
}

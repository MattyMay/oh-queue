import { E2E_ADMIN } from '../api'
import { addHours, test, expect } from '../fixtures'

test('a student joins, and sees staff help them without a reload', async ({
  queue,
  pageAs,
}) => {
  const student = await pageAs(queue.student)
  const staff = await pageAs(queue.staff)

  await student.goto(`/courses/${queue.courseId}`)
  await student.getByRole('link', { name: queue.name }).click()
  await student.getByLabel('need help').fill('Segfault in P2')
  await student.getByRole('button', { name: 'join' }).click()
  await expect(student.getByTestId('place')).toBeVisible()

  await staff.goto(`/queues/${queue.id}`)
  const entry = staff
    .getByRole('listitem')
    .filter({ hasText: 'Segfault in P2' })
  await entry.getByRole('button', { name: /^help\b/i }).click()

  await expect(student.getByRole('main')).toContainText(queue.staff)

  await entry.getByRole('button', { name: /^helped\b/i }).click()

  await expect(staff.getByRole('listitem')).toHaveCount(0)
  await expect(student.getByLabel('need help')).toBeVisible()
})

test('a student leaves the queue, and staff see it without a reload', async ({
  queue,
  pageAs,
}) => {
  const student = await pageAs(queue.student)
  const staff = await pageAs(queue.staff)

  await student.goto(`/queues/${queue.id}`)
  await student.getByLabel('need help').fill('Linker error')
  await student.getByRole('button', { name: 'join' }).click()
  await staff.goto(`/queues/${queue.id}`)
  await expect(
    staff.getByRole('listitem').filter({ hasText: 'Linker error' }),
  ).toBeVisible()

  await student.getByRole('button', { name: 'leave' }).click()

  await expect(staff.getByRole('listitem')).toHaveCount(0)
})

test('an admin asks for a meeting link, and a student joins with one', async ({
  queue,
  pageAs,
}) => {
  const student = await pageAs(queue.student)
  const admin = await pageAs(E2E_ADMIN)

  await student.goto(`/queues/${queue.id}`)
  await student.getByLabel('need help').fill('Segfault in P2')

  await admin.goto(`/queues/${queue.id}`)
  await admin.getByText('queue settings').click()
  await admin.getByRole('button', { name: 'remote' }).click()
  await admin.getByRole('button', { name: 'save' }).click()

  await student.getByLabel('link').fill('https://meet.example/ada')
  await student.getByRole('button', { name: 'join' }).click()

  const entry = admin
    .getByRole('listitem')
    .filter({ hasText: 'Segfault in P2' })
  await expect(entry.getByRole('link')).toHaveAttribute(
    'href',
    'https://meet.example/ada',
  )
})

test('staff close and open a queue, and a student sees it without a reload', async ({
  queue,
  pageAs,
}) => {
  const student = await pageAs(queue.student)
  const staff = await pageAs(queue.staff)
  await student.goto(`/queues/${queue.id}`)
  await staff.goto(`/queues/${queue.id}`)
  await expect(student.getByRole('button', { name: 'join' })).toBeVisible()

  await staff.getByRole('button', { name: 'close' }).click()

  await expect(student.getByTestId('opening')).toContainText(/closed/i)
  await expect(student.getByRole('button', { name: 'join' })).toHaveCount(0)

  await staff.getByRole('button', { name: 'open' }).click()

  await expect(student.getByRole('button', { name: 'join' })).toBeVisible()
})

test('staff confirm before they open a queue outside of its hours', async ({
  queue,
  pageAs,
  apiAs,
}) => {
  await addHours(await apiAs(E2E_ADMIN), queue.id, daysFromNow(7))
  const staff = await pageAs(queue.staff)
  await staff.goto(`/queues/${queue.id}`)
  await staff.getByRole('button', { name: 'close' }).click()
  const open = staff.getByRole('button', { name: 'open' })
  const opening = staff.getByTestId('opening')

  await open.click()
  await staff
    .getByRole('dialog')
    .getByRole('button', { name: 'cancel' })
    .click()

  await expect(staff.getByRole('dialog')).toHaveCount(0)
  await expect(opening).toContainText(/closed/i)
  await expect(open).toBeFocused()

  await open.click()
  await staff.getByRole('dialog').getByRole('button', { name: 'open' }).click()

  await expect(opening).not.toContainText(/closed/i)
})

test('staff confirm before they close a queue during its hours', async ({
  queue,
  pageAs,
  apiAs,
}) => {
  await addHours(await apiAs(E2E_ADMIN), queue.id, daysFromNow(-0.5))
  const staff = await pageAs(queue.staff)
  await staff.goto(`/queues/${queue.id}`)

  await staff.getByRole('button', { name: 'close' }).click()
  await staff.getByRole('dialog').getByRole('button', { name: 'close' }).click()

  await expect(staff.getByTestId('opening')).toContainText(/closed/i)
})

/** Return the time a number of days from now. */
function daysFromNow(days: number): Date {
  return new Date(Date.now() + days * 24 * 60 * 60 * 1000)
}

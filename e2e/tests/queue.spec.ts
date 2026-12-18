import { E2E_ADMIN } from '../api'
import { test, expect } from '../fixtures'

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

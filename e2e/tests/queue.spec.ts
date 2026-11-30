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

  await expect(student.getByTestId('helper')).toHaveText(queue.staff)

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

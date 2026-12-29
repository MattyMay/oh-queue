import { E2E_ADMIN } from '../api'
import { test, expect, joinQueue } from '../fixtures'

test('an admin replaces the roster, and a removed student leaves the queue', async ({
  queue,
  pageAs,
  apiAs,
}) => {
  await joinQueue(await apiAs(queue.student), queue.id)
  const staff = await pageAs(queue.staff)
  await staff.goto(`/queues/${queue.id}`)
  await expect(staff.getByRole('listitem')).toHaveCount(1)
  const admin = await pageAs(E2E_ADMIN)
  const newcomer = `new-${queue.student}`

  await admin.goto(`/courses/${queue.courseId}`)
  await admin.getByRole('link', { name: 'members' }).click()
  await admin.getByLabel('every student').fill(newcomer)
  await admin.getByRole('button', { name: 'preview' }).click()
  await expect(admin.getByTestId('roster-change')).toContainText(/1 removed/i)
  await admin.getByRole('button', { name: 'save' }).click()

  await expect(admin.getByLabel(`role of ${newcomer}`)).toHaveValue('Student')
  await expect(admin.getByLabel(`role of ${queue.student}`)).toHaveCount(0)
  await expect(staff.getByRole('listitem')).toHaveCount(0)
})

test('an admin confirms before they remove a member', async ({
  queue,
  pageAs,
}) => {
  const admin = await pageAs(E2E_ADMIN)
  await admin.goto(`/courses/${queue.courseId}/members`)
  const role = admin.getByLabel(`role of ${queue.staff}`)
  const remove = admin.getByRole('button', { name: `remove ${queue.staff}` })

  await remove.click()
  await admin
    .getByRole('dialog')
    .getByRole('button', { name: 'cancel' })
    .click()
  await expect(role).toBeVisible()

  await remove.click()
  await admin
    .getByRole('dialog')
    .getByRole('button', { name: 'remove' })
    .click()

  await expect(role).toHaveCount(0)
})

import { test, expect, wcagViolations } from '../fixtures'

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

    test('the course page meets WCAG 2.1 AA when it shows a problem', async ({
      signedInPage,
    }) => {
      await signedInPage.goto('/courses/2147483647')
      await expect(signedInPage.getByRole('alert')).toBeVisible()

      expect(await wcagViolations(signedInPage)).toEqual([])
    })
  })
}

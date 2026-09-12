import { test, expect } from '../fixtures'

test('offers sign-in to a visitor', async ({ page }) => {
  await page.goto('/')

  await expect(page).toHaveTitle('oh-queue')
  await expect(page.getByRole('button', { name: 'sign in' })).toBeVisible()
})

test('shows the signed-in user in the account menu', async ({
  signedInPage,
  devUser,
}) => {
  await signedInPage.goto('/')

  const menuButton = signedInPage.getByRole('button', { name: 'account' })
  await expect(signedInPage.getByText(devUser)).toBeHidden()

  await menuButton.click()

  await expect(menuButton).toHaveAttribute('aria-expanded', 'true')
  await expect(signedInPage.getByText(devUser)).toBeVisible()
  await expect(
    signedInPage.getByRole('button', { name: 'sign out' }),
  ).toBeVisible()
})

import { test, expect } from '../fixtures'

const LIGHT_TEXT = 'rgb(44, 62, 80)'
const DARK_TEXT = 'rgba(235, 235, 235, 0.64)'

test.use({ colorScheme: 'light' })

test('keeps dark mode on after a reload', async ({ signedInPage }) => {
  await signedInPage.goto('/')
  const main = signedInPage.getByRole('main')
  const menuButton = signedInPage.getByRole('button', { name: 'account' })
  await expect(main).toHaveCSS('color', LIGHT_TEXT)

  await menuButton.click()
  await signedInPage.getByRole('switch', { name: 'dark' }).check()

  await expect(main).toHaveCSS('color', DARK_TEXT)

  await signedInPage.reload()

  await expect(main).toHaveCSS('color', DARK_TEXT)
  await menuButton.click()
  await expect(signedInPage.getByRole('switch', { name: 'dark' })).toBeChecked()
})

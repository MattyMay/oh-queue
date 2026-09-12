import AxeBuilder from '@axe-core/playwright'
import { test as base, expect, type Page } from '@playwright/test'

import { DEV_USER_COOKIE, ME_URL } from './api'

interface SignedIn {
  /** The address the signed-in page is signed in as. */
  devUser: string
  /** A page that the backend takes as a signed-in user. */
  signedInPage: Page
}

/**
 * A test that can ask for a signed-in page.
 *
 * `signedInPage` carries the development sign-in cookie, so the backend
 * takes it as `devUser` and adds that user on first sight. Name someone
 * else for one file or one test with:
 *
 *     test.use({ devUser: 'staff@example.test' })
 */
export const test = base.extend<SignedIn>({
  devUser: ['e2e@example.test', { option: true }],

  signedInPage: async ({ context, baseURL, devUser }, use) => {
    if (baseURL === undefined) {
      throw new Error(
        'No baseURL. Set it in playwright.config.ts or PLAYWRIGHT_BASE_URL.',
      )
    }

    await context.addCookies([
      { name: DEV_USER_COOKIE, value: devUser, url: baseURL },
    ])

    const response = await context.request.get(ME_URL)

    if (!response.ok()) {
      throw new Error(
        `The ${DEV_USER_COOKIE} cookie did not sign in (${response.status()}). ` +
          'The backend takes it only with DEV_AUTH on.',
      )
    }

    const page = await context.newPage()

    await use(page)

    await page.close()
  },
})

/**
 * Scans a page with axe for the rules of WCAG 2.1 level AA.
 *
 * The scan leaves out the Vue DevTools overlay. The dev server adds it to
 * every page, and it is not part of the app.
 *
 * @param page The page to scan, after it shows what the test checks.
 * @returns The rules the page breaks. An empty list means it passes.
 */
export async function wcagViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .exclude('#__vue-devtools-container__')
    .exclude('#vue-inspector-container')
    .analyze()

  return results.violations
}

export { expect }

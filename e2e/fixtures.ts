import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import {
  test as base,
  expect,
  type APIRequestContext,
  type Page,
} from '@playwright/test'

import { DEV_USER_COOKIE, E2E_ADMIN, ME_URL } from './api'

/** An open queue in a new course, with a student and a staff member. */
export interface QueueSetup {
  id: number
  name: string
  courseId: number
  /** The address of the course's student. */
  student: string
  /** The address of the course's staff member. */
  staff: string
}

interface SignedIn {
  /** The address the signed-in page is signed in as. */
  devUser: string
  /** A page that the backend takes as a signed-in user. */
  signedInPage: Page
  /** Open a new page, signed in as the user with an address. */
  pageAs: (email: string) => Promise<Page>
  /** Make API requests as the user with an address. */
  apiAs: (email: string) => Promise<APIRequestContext>
  /**
   * A queue of its own for the test, in a course that `E2E_ADMIN` creates.
   * The student and the staff member have new addresses for each test. The
   * course is deleted after it.
   */
  queue: QueueSetup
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
      throw new Error('No baseURL. Set it in playwright.config.ts.')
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

  pageAs: async ({ browser, baseURL }, use) => {
    const contexts: Awaited<ReturnType<typeof browser.newContext>>[] = []

    await use(async (email) => {
      const context = await browser.newContext({ baseURL })

      contexts.push(context)
      await context.addCookies([
        { name: DEV_USER_COOKIE, value: email, url: requireBaseURL(baseURL) },
      ])

      return context.newPage()
    })

    await Promise.all(contexts.map((context) => context.close()))
  },

  apiAs: async ({ playwright, baseURL }, use) => {
    const contexts: APIRequestContext[] = []

    await use(async (email) => {
      const context = await playwright.request.newContext({
        baseURL: requireBaseURL(baseURL),
        extraHTTPHeaders: { cookie: `${DEV_USER_COOKIE}=${email}` },
      })

      contexts.push(context)

      return context
    })

    await Promise.all(contexts.map((context) => context.dispose()))
  },

  queue: async ({ apiAs }, use) => {
    const key = randomUUID().slice(0, 8)
    const admin = await apiAs(E2E_ADMIN)
    const courseId = idOf(
      await post(admin, '/api/v1/courses', {
        name: `E2E ${key}`,
        timezone: 'America/Detroit',
      }),
    )
    const name = 'Lab'
    const id = idOf(
      await post(admin, `/api/v1/courses/${courseId}/queues`, { name }),
    )
    await post(admin, `/api/v1/queues/${id}/open`, {})
    const student = `student-${key}@example.test`
    const staff = `staff-${key}@example.test`

    for (const [email, role] of [
      [student, 'Student'],
      [staff, 'Staff'],
    ]) {
      await post(admin, `/api/v1/courses/${courseId}/members`, { email, role })
    }

    await use({ id, name, courseId, student, staff })

    const deleted = await admin.delete(`/api/v1/courses/${courseId}`)

    if (!deleted.ok()) {
      throw new Error(
        `Could not delete course ${courseId}: ${deleted.status()}`,
      )
    }
  },
})

/**
 * Join a queue through the API, as the user the request context signs in.
 *
 * @param api The request context of a student of the queue's course.
 * @param queueId The queue.
 * @param values The value of each field. The queue must ask for each one.
 * @returns The new entry's id.
 * @throws {Error} When the API refuses.
 */
export async function joinQueue(
  api: APIRequestContext,
  queueId: number,
  values: object = { description: 'Help' },
): Promise<number> {
  return idOf(await post(api, `/api/v1/queues/${queueId}/entries`, values))
}

/**
 * Give a queue one open time, through the API.
 *
 * @param api The request context of an admin of the queue's course.
 * @param queueId The queue.
 * @param startsAt When the queue opens. The time of day is not exact, because
 * the API takes it in the course's time zone.
 * @throws {Error} When the API refuses.
 */
export async function addHours(
  api: APIRequestContext,
  queueId: number,
  startsAt: Date,
): Promise<void> {
  await post(api, `/api/v1/queues/${queueId}/schedules`, {
    rule: 'FREQ=DAILY;COUNT=1',
    starts_at: startsAt.toISOString().slice(0, 19),
    duration: 'PT23H',
  })
}

/**
 * Give every field of a queue's entries the same setting, through the API.
 *
 * @param api The request context of an admin of the queue's course.
 * @param queueId The queue.
 * @param setting The setting.
 * @throws {Error} When the API refuses.
 */
export async function setFields(
  api: APIRequestContext,
  queueId: number,
  setting: 'required' | 'optional' | 'off',
): Promise<void> {
  const url = `/api/v1/queues/${queueId}`
  const response = await api.patch(url, {
    data: {
      fields: {
        description: setting,
        location: setting,
        meeting_link: setting,
      },
    },
  })

  if (!response.ok()) {
    throw new Error(`PATCH ${url} answered ${response.status()}`)
  }
}

/**
 * Return the base URL, or fail with what to set.
 *
 * @throws {Error} When no base URL is set.
 */
function requireBaseURL(baseURL: string | undefined): string {
  if (baseURL === undefined) {
    throw new Error('No baseURL. Set it in playwright.config.ts.')
  }

  return baseURL
}

/**
 * Send a POST request through the API, and return the body of the answer.
 *
 * @throws {Error} When the API refuses.
 */
async function post(
  api: APIRequestContext,
  url: string,
  data: object,
): Promise<unknown> {
  const response = await api.post(url, { data })

  if (!response.ok()) {
    throw new Error(`POST ${url} answered ${response.status()}`)
  }

  return response.json()
}

/**
 * Return the numeric id of a body the API returned.
 *
 * @throws {Error} When the body has no numeric id.
 */
function idOf(body: unknown): number {
  if (
    typeof body === 'object' &&
    body !== null &&
    'id' in body &&
    typeof body.id === 'number'
  ) {
    return body.id
  }

  throw new Error('The answer has no numeric id')
}

/**
 * Scans a page with axe for the rules of WCAG 2.1 level AA, in light mode and
 * then in dark mode.
 *
 * It turns off the page's transitions, and leaves the page in dark mode.
 *
 * @param page The page to scan, after it shows what the test checks. It must
 * follow the color scheme of the system.
 * @returns The rules the page breaks, each with the color scheme it breaks in.
 * An empty list means it passes in both.
 */
export async function wcagViolations(page: Page) {
  // A link fades to its new color. A scan during the fade reads a color that
  // is in neither scheme.
  await page.addStyleTag({
    content: '*, *::before, *::after { transition: none !important; }',
  })

  const violations = []

  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme })

    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze()

    violations.push(
      ...results.violations.map((violation) => ({ colorScheme, ...violation })),
    )
  }

  return violations
}

export { expect }

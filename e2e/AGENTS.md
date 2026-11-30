# e2e

End-to-end tests with [Playwright](https://playwright.dev). They drive the
frontend in a real browser, against the full stack.

## Commands

```bash
npm run test:e2e           # headless, in Chromium, Firefox, and WebKit
npm run test:e2e:ui        # in the Playwright UI
npm run check              # every check in this package
```

Start the stack first, from the repo root: `docker compose up`. The tests
use `http://localhost:5173`, or `PLAYWRIGHT_BASE_URL`.

Await every Playwright call. A call without `await` makes a test pass or
fail at random. The `lint` check fails on one.

## Conventions

- Find elements the way a user does: `getByRole`, `getByLabel`,
  `getByText`. When an element has no role, label, or text to find it by,
  give it a `data-testid` and use `getByTestId`.
- Import `test` and `expect` from `../fixtures`, not from
  `@playwright/test`.
- Set up the state a test needs, such as a queue with students, through
  the UI or the API. Do not touch the database.
- Keep the tests off the public internet, and off Google. The OAuth client
  of the stack is a developer's own, and CI has none.
- A test of a signed-in page asks for `signedInPage`. It carries the
  development sign-in cookie, so the backend takes it as
  `e2e@example.test`. The plain `page` stays signed out. Name someone else
  for a file or a test:

  ```ts
  test.use({ devUser: 'staff@example.test' })
  ```

- A test that needs a queue asks for `queue`. It creates a course of its
  own as `e2e-admin@example.test`, with a queue, a student, and a staff
  member, and deletes the course after the test. Open a page as one of
  them with `pageAs(queue.student)`, and call the API as one of them with
  `apiAs(...)`. Each test gets new addresses, so tests can run in
  parallel.
- When you add a page or a state of a page, add an axe scan of it to
  `tests/accessibility.spec.ts`. Wait until the page shows its content,
  then check that `wcagViolations(page)` from `../fixtures` is empty. axe
  finds only part of the WCAG failures, so a clean scan does not prove
  that a page conforms.

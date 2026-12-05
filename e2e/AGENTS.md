# e2e

End-to-end tests with [Playwright](https://playwright.dev). They drive the
frontend in a real browser, against the full stack.

## Commands

```bash
npm run test:e2e           # headless, in Chromium, Firefox, and WebKit
npm run test:e2e:ui        # in the Playwright UI
npm run check              # every check in this package
```

Docker must run. Each run builds the e2e stack from the source, starts it, and
leaves it up for the next run. The development stack is not used.

Await every Playwright call. A call without `await` makes a test pass or fail at
random. The `lint` check fails on one.

## The e2e stack

The tests run against the production images, which `docker-compose.yml` in this
folder starts. nginx serves the app with the production config: it ends TLS,
serves the build, and proxies `/api`. A test then sees the app that users get,
not the dev server.

The stack differs from `docker-compose.prod.yml` only where a test needs it,
such as the `dev_user` sign-in. Keep it that way. When the production stack
changes, change the e2e stack to match.

## Conventions

- Find elements the way a user does: `getByRole`, `getByLabel`, `getByText`.
  When an element has no role, label, or text to find it by, give it a
  `data-testid` and use `getByTestId`.
- Import `test` and `expect` from `../fixtures`, not from `@playwright/test`.
- Set up the state a test needs, such as a queue with students, through the UI
  or the API. Do not touch the database.
- Keep the tests off the public internet, and off Google. The e2e stack has no
  OAuth client.
- Sign in and set up state with the fixtures in `fixtures.ts`. Each test gets
  its own course and users, so tests can run in parallel.
- When you add a page or a state of a page, add an axe scan of it to
  `tests/accessibility.spec.ts`. Wait until the page shows its content, then
  check that `wcagViolations(page)` from `../fixtures` is empty. axe finds only
  part of the WCAG failures, so a clean scan does not prove that a page
  conforms.
- The scans run in Chromium only. axe reads the structure of the page, and each
  browser builds the same structure. Firefox and WebKit run the other tests.

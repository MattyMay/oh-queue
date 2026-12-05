# e2e

End-to-end tests with [Playwright](https://playwright.dev). They drive the
frontend in a real browser, against the full stack.

## Commands

```bash
npm run test:e2e           # headless, in Chromium, Firefox, and WebKit
npm run test:e2e:ui        # in the Playwright UI
npm run check              # every check in this package
```

Docker must run. The tests start a stack of their own.

## The e2e stack

The tests run against the production images, so that a test sees the app that
users get. The e2e stack (`docker-compose.yml` in this folder) differs from
`docker-compose.prod.yml` only where a test needs it, such as the `dev_user`
sign-in. Keep it that way. When the production stack changes, change the e2e
stack to match.

## Conventions

- Find elements the way a user does: `getByRole`, `getByLabel`, `getByText`.
  When an element has no role, label, or text to find it by, give it a
  `data-testid` and use `getByTestId`.
- Set up the state a test needs, such as a queue with students, through the UI
  or the API. Do not touch the database.
- Keep the tests off the public internet, and off Google.
- Give each test its own data, such as a course and its users, so that tests can
  run in parallel.
- When you add a page or a state of a page, add an axe scan of it to
  `tests/accessibility.spec.ts`. Wait until the page shows its content. axe
  finds only part of the WCAG failures, so a clean scan does not prove that a
  page conforms.

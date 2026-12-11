# frontend

Vue 3 + TypeScript + Vite + Vue Router + Vue Query + Vitest.

## Commands

```bash
npm run test:unit         # vitest
npm run lint              # oxlint --fix, then eslint --fix
npm run format            # prettier --write .
npm run build             # type check and production build
npm run check             # every check, in parallel
```

## Where things go

- `views/` holds the components that a route shows. `components/` holds the ones
  that views share. `composables/` holds shared state and the services behind
  it.
- Lazy-load every route but the landing page, with `() => import(...)`.
- Put a test in `__tests__/` beside the code it covers.

## Components

- The app must conform to [WCAG 2.1](https://www.w3.org/TR/WCAG21/) level AA.
  Every view and component must meet it. Add an axe scan for each new page or
  state of a page (see `e2e/AGENTS.md`).
- Show that content is loading with skeleton shapes that match the content, not
  with text. Set `aria-busy` on the region that loads.
- Use `<script setup lang="ts">`.
- Fix an oxlint finding. Do not suppress it.
- A component takes what it talks to through `inject`, with an `InjectionKey`
  that its module exports. `main.ts` provides the real one. A test provides its
  own.

## Talking to the backend

- Use the composables in `api/generated/`. They check each response body against
  the schema.
- Handle a failure by its type and status, not its message. Show a message for
  each status the route documents and the view can explain, such as 403 or 404.
  Show one general message for every other failure.
- Show a button for an action only when the resource's link for it is set. Do
  not decide it from the role or the state. The backend decides, and the link
  says what it decided. Send the request with the generated composable, not with
  the link's `href`.
- Load an image that a link names, such as a user's photo, with the link's
  `href` as the `src` of an `<img>`. The browser loads it, and an image has no
  JSON body for a composable to check.
- Vue Query retries only a failure that can pass on another try. Do not set
  `retry` on a query unless a failure must show at once.

## Tests

- To test a view, mount `App` at the view's path.
- Find an element as a user does, with the queries of `@testing-library/dom`,
  and act with `@testing-library/user-event`. Use a test ID only when nothing
  else tells two elements apart. See ADR 0008.
- Fake the backend with the generated MSW handlers. They are typed from the
  schema, so a fake that drifts from the backend fails the type check. Give them
  to the component through the injected `fetch`.
- Do not start an MSW server or worker. It patches the global `fetch`, so a test
  passes even when code skips the injected client.
- Give each handler its data. Orval fills missing data with random values, and a
  test must not depend on them. For a response that breaks the schema on
  purpose, write a plain `http` handler.

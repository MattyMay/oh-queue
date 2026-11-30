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

Outside Docker, the Vite dev server needs `VITE_API_PROXY_TARGET` set to
the backend, so that it can proxy `/api`.

## Where things go

- `views/` holds the components that a route shows. `components/` holds
  the ones that views share. `composables/` holds shared state and the
  services behind it.
- Lazy-load every route but the landing page, with `() => import(...)`.
- Put a test in `__tests__/` beside the code it covers.

## Components

- The app must conform to [WCAG 2.1](https://www.w3.org/TR/WCAG21/) level
  AA. Every view and component must meet it. Add an axe scan for each new
  page or state of a page (see `e2e/AGENTS.md`).
- Show that content is loading with `LoadingSkeleton`, not with text. Put
  `SkeletonBar` shapes in it that match the size of the content. Put each
  bar inside the element it stands in for, such as an `<h1>`, or give it
  that element's class. Do not copy a size into a prop. Give it a `label`
  for screen readers, and set `aria-busy` on the region that loads.
- Use `<script setup lang="ts">`, with the blocks in the order
  `<template>`, `<script>`, `<style>`.
- Fix an oxlint finding. Do not suppress it.
- A component takes what it talks to through `inject`, with an
  `InjectionKey` that its module exports, as `api/client.ts` does for
  `fetch`. `main.ts` provides the real one. A test provides its own.

## Talking to the backend

- Use the composables in `api/generated/`. Do not call `fetch`. Each
  request goes through `useApiClient`, which reads the injected `fetch`
  and checks the response body against its Zod schema.
- Do not edit `api/generated/`. Change the backend, then run
  `npm run generate` from the repo root.
- Handle a failure by its type and status, not its message. An `ApiError`
  holds the status, and the error body the backend documents. Show a
  message for each status the route documents and the view can explain,
  such as 403 or 404. Show one general message for every other failure.
  `CourseView.vue` does this.
- Show a button for an action only when the resource's link for it is
  set, such as `entry.links.start_help`. Do not decide it from the role
  or the state. The backend decides, and the link says what it decided.
  Send the request with the generated composable, not with the link's
  `href`.
- Vue Query retries only a failure that can pass on another try. See
  `api/retry.ts`. Do not set `retry` on a query unless a failure must show
  at once, as `useAuth` does for 401.
- The generated client leaves out the routes that stream server-sent
  events. Open a stream through the injected `openStream`
  (`api/streams.ts`). A queue page calls `useQueueChanges`, which reads
  the queue's entries again on each signal.
- Who is signed in comes from `useAuth()`. Only a 401 means that nobody is
  signed in. Any other failure fills `error`, and the component shows it
  rather than offering to sign in.

## Tests

- Mount a component that talks to the backend with `mountWithApi`
  (`api/__tests__/mountWithApi.ts`). It provides a fake `fetch`, a fresh
  `QueryClient`, and a router with the app's routes. To test a view,
  mount `App` at the view's path.
- Build the fake `fetch` with `fetchFrom` (`api/__tests__/fetchFrom.ts`)
  and the MSW handlers in `api/generated/endpoints.msw.ts`. The handlers
  are typed from the schema, so a fake that drifts from the backend fails
  the type check.
- Do not start an MSW server or worker. It patches the global `fetch`, so
  a test passes even when code skips the injected client.
- `mountWithApi` provides `FakeStreams` for the event streams. Pass your
  own to see which streams are open, and to send a signal.
- Give each handler its data. Orval fills missing data with random values,
  and a test must not depend on them. For a response that breaks the
  schema on purpose, write a plain `http` handler.

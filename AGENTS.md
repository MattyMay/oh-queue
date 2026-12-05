# oh-queue

Monorepo: a FastAPI + Postgres backend in `apps/backend/`, a Vue 3 + Vite
frontend in `apps/frontend/`, Playwright e2e tests in `e2e/`, and the repo
tooling in `scripts/`. Read the `AGENTS.md` of a package before you work in it.
This file covers what spans the whole repo.

## What belongs in an AGENTS.md

An `AGENTS.md` states the decisions that hold for every feature: each rule and
its reason, and the few commands that start the work. A change to one is a
design decision. Make it in a commit of its own.

Test each sentence before you add it. Keep it only when every answer is yes:

- Is it true no matter which features exist? If not, it is a fact about the
  code.
- Would it stay true after a refactor that keeps the behavior? State what must
  hold, not the helper, file, or example that holds it today. Name only what
  takes a design decision to rename: a layer, a package, a contract file, or a
  root command.
- Must an agent know it before it writes code? A rule that a check holds does
  not go in an `AGENTS.md`. Keep one only when it shapes a design, so that to
  learn it from a failed check costs a rewrite.
- Would a reviewer refuse a change that breaks it, even when every check passes?
  If not, it is not a rule.

Put everything else next to the code:

- A fact about the code, such as what a function, fixture, or script does, goes
  in its interface doc. A fact about how a tool behaves goes in a comment in the
  file that sets it up, such as a compose file or a config.
- A lesson from a bug goes in a comment where the bug was. When the mistake can
  happen again elsewhere, add a helper or a check that prevents it. When agents
  must find a helper, a check whose failure message names it shows them.
- A rule that a check holds goes in the check: the reason in its interface doc,
  and how to fix the problem in its failure message. The message does not point
  at an `AGENTS.md`, because the text of an `AGENTS.md` moves, and a pointer to
  it goes stale.

A feature or a bug fix does not change an `AGENTS.md`. When one seems to need a
change, it makes a decision. Make the decision first, in its own commit.

## Run the stack

```bash
docker compose up
```

The frontend is at http://localhost:5173, and the API docs at
http://localhost:5173/api/docs. The Vite dev server proxies `/api` to the
backend, so the browser talks to one origin. Do not add CORS.

- Source edits reload, except in the `calendar-sync` container. After you change
  code it runs, restart it: `docker compose restart calendar-sync`.
- A backend dependency change (`apps/backend/pyproject.toml`) needs
  `docker compose up --build`. The packages live in the image.
- A frontend dependency change (`apps/frontend/package-lock.json`) needs
  `docker compose restart frontend`. The packages live in a volume that a
  rebuild does not replace.
- The backend container applies the migrations when it starts.

The production stack is `docker-compose.prod.yml`. Its header says how to run
it. There, nginx serves the app and proxies `/api`, so it also has one origin.

Do not name a root script `install`. npm runs a script with that name on every
`npm install`. The setup script is `npm run setup`.

## Checks

Run every check before a change is done:

```bash
npm run check-static    # the checks that do not run code; no stack needed
npm run check           # every check; needs `docker compose up`
npm run check -- backend:test frontend   # only the named checks
```

A name matches at any depth, so `format` runs every check named `format`. A
failed check in the summary shows the command that runs it again. `npm run fix`
fixes what it can, such as the format of the code and of markdown. Prettier
wraps markdown at 80 columns, so that nobody wraps it by hand. The `markdown`
check holds this.

- **Add a check** to the package it belongs to: a `check:<name>` script in its
  `package.json`, or an entry in `apps/backend/check.config.json`. The runner
  and CI find it. No workflow change is needed.
- **Tag a check `runs-code`** when it needs the database, the stack, or the app
  itself. `check-static` skips those. In `check.config.json`, an entry becomes
  `{"command": "...", "tags": ["runs-code"]}`. In a `package.json`, the
  `checkRunner` field holds the tags.
- **Add a package** with a `check` script that runs `check-runner`, and one
  `check:<package>` line in the root `package.json`:
  `check-runner --cwd <package>`. Then add a job for it in CI. Each package
  installs different tools, so each job is written by hand. The `ci-jobs` check
  holds this.

`scripts/` runs before anything is installed, so it uses only Node's built-in
modules. Node.js runs its TypeScript as it is. Use only syntax that Node can
strip: no `enum`, no `namespace`, no constructor parameter properties.

## Review

A review of a change ends. Fix what blocks, and then stop:

- A bug blocks. So does a change that breaks a rule in an `AGENTS.md`, or that
  does not do what its issue asks.
- A judgement call does not block, such as a better name or clearer words. Fix
  it when the fix is cheap, or when you agree. Otherwise, leave it.
- When the only fix for a judgement call breaks another rule, leave the
  judgement call.
- Review a change once. Review its fixes only against the findings they fix, not
  again for new findings.
- When reviews find the same kind of problem twice, add a check for it. Then no
  review has to find it again.

## The API contract

`apps/backend/openapi.json` is the contract between the apps. Two files are
built from it: the frontend client in `apps/frontend/src/api/generated/`, and
the backend's link functions in `apps/backend/app/schemas/endpoints.py`. After
you change a route, a schema, or a route's docstring, write all three again, and
commit them with the change:

```bash
npm run generate
```

## Signing in

Users sign in with Google. Only addresses in `ALLOWED_EMAIL_DOMAIN` get in. The
session is a JWT in an httpOnly cookie, signed with `SECRET_KEY`. The backend
builds the OAuth callback URL from `BACKEND_URL`, not from the request: behind
the proxy, the request names a host that only the compose network can reach.

To sign in while you develop or test, set the cookie `dev_user=<email address>`.
The backend takes the request as that user, and adds them on first sight. It
works only with `DEV_AUTH` on, which `docker-compose.yml` does. A real session
outranks the cookie.

The cookie signs in each address in `DEV_SUPERUSERS` as a super user.

The app refuses to start with `DEV_AUTH` on, with `DEV_SUPERUSERS` set, or with
the development `SECRET_KEY`, where cookies are secure. Give a new setting that
is safe only in development the same guard, in `create_app`.

Sample data and super users, in the running stack:

```bash
docker compose exec backend python -m scripts.seed      # empty database only
docker compose exec backend python -m scripts.superuser grant <email>
```

`scripts/seed.py` names the sample users that you can sign in as.

## Settings

Settings live in `.env` at the repo root (see `.env.example`). The Postgres
settings are shared by `docker-compose.yml` and the backend. Do not write
credentials anywhere else. `docker-compose.yml` is for development only.

In production, `.env` comes from `.env.prod.example`. The production stack gives
the backend only the settings that `docker-compose.prod.yml` names. Every other
setting takes its default from the code, which suits development: for example,
the URLs point at localhost. When you add a setting that production must set,
name it in `docker-compose.prod.yml` as required, and add it to
`.env.prod.example`. Keep each setting that is safe only in development out of
both files.

## Code style

Applies to all code in this repo: both apps, `e2e/`, and `scripts/`.

- **Top-down order.** Define functions in top-down order. Put the entry point
  first, then the functions it calls, in call order. The reader meets each
  function before its helpers. If the language needs a definition first, that
  rule wins.
- **Inject dependencies, never monkeypatch.** A unit that talks to the outside —
  the database, an OAuth provider, the network — takes it as a dependency. A
  test passes its own. Use the seam the framework gives you:
  `app.dependency_overrides` on a FastAPI dependency in the backend,
  `provide`/`inject` in the frontend. Do not reach into a module and replace an
  attribute (`monkeypatch.setattr`, `vi.stubGlobal`, `vi.mock`); a test that
  needs one is telling you the code has no seam. Add the seam.

  Time is the one exception. A test can fake the clock with `vi.useFakeTimers`,
  `vi.advanceTimersByTimeAsync`, and `vi.setSystemTime` in the frontend, and
  with `time-machine` in the backend. Do not inject a clock. Obey these rules:

  - Fake only time. `vi.mock`, `vi.stubGlobal`, and `vi.spyOn` on a module
    export stay forbidden.
  - Restore the real clock after each test (`vi.useRealTimers()` in
    `afterEach`).
  - Advance time with the async functions (`advanceTimersByTimeAsync`,
    `runAllTimersAsync`). TanStack Query uses timers too, and the sync functions
    can run a timer before a promise settles.

- **Do not write tautological tests.** A test must be able to fail when the
  behavior is wrong. Derive the expected value independently of the code under
  test. Do not compute it with that code, or with a copy of its logic. Do not
  assert only what a fake returns, or what the type checker already proves.
  Before you keep a test, break the code it covers. If the test still passes, it
  tests nothing.
- **Do not test the wording of the UI.** Words change, and a test must not fail
  when they do. Find an element by its role, its state, or its place in the
  page: `[role="alert"]`, `aria-expanded`, `checked`, or whether a component
  shows. If only the words tell two states apart, match one key word, ignoring
  case, in the element that holds it: `toMatch(/member/i)`. Never compare a
  whole label or sentence. Data that the test gives, such as a course name or a
  user's email, is not wording. Assert it exactly. In Playwright,
  `getByRole(..., { name })` already matches part of the name and ignores case.
  Give it only the key word.
- **Test each behavior once, where it is stated.** A test states one behavior of
  one interface: a route, a public method or function, or a command. Its name
  says which behavior. Do not add a test that states a behavior another test
  already states for the same interface. A check in `check.config.json` or a
  `check:*` script states behavior too. A test that only runs a behavior on its
  way to another does not count, because its setup can change. The same behavior
  of a different interface is a different behavior, even when the same code runs
  it. Do not test a private function directly; test the interface that uses it.
  To find what no test states yet, break the code and see which tests fail. Do
  not use that to decide that a test is not needed.
- **Do not test a case the design rules out.** Test what a caller can cause: bad
  input, a missing or deleted record, a refused user, a conflict. Do not test an
  input or a state that cannot arise, because something outside the code under
  test prevents it, such as the type checker or the framework. A rule the app
  declares, such as a schema limit or a database constraint, is behavior: test
  it. If you cannot name what prevents a case, test it. A rare case is not an
  impossible one.
- **Do not swallow exceptions.** A failure must be loud. Do not catch an
  exception and then ignore it, or turn it into `None`, `null`, or an empty
  value. Before an operation that can fail in an expected way, check the
  condition and return early. For example, check that a response is JSON before
  you parse it. Then a parse error is a real failure, and it throws. Catch an
  exception only when it is an expected result and no check can come first.
  Catch the narrowest type, and give it one clear meaning. For example, a
  session token that does not verify means "signed out".

## Writing style

Applies to code comments, commit messages, PR descriptions, and docs everywhere
in this repo.

- **Comments.** Only two kinds are acceptable:
  - Interface docs: a JSDoc block on a TypeScript function, a docstring on a
    Python function, and so on. State what the interface does. Use the idiomatic
    tag/format for the language to describe parameters and return values.
  - A note on something genuinely odd — for example, a workaround for an
    upstream bug. Link the issue.
  - Do not add any other comment. Do not restate what the code already says.
- **Keep interface docs true.** After you change a function, or move or rename
  it, read its interface doc again. Make the summary, parameters, return value,
  and errors agree with what the function does now.
- **Docs stay on their side of a seam.** An interface doc states what its
  function does. It does not say why or how a caller uses it. The caller shows
  that in its own code, or rarely in a comment.
- **Prose.** Write comments, commit messages, and docs in
  [ASD-STE100 Simplified English](https://www.asd-ste100.org/): short sentences,
  one idea per sentence, plain words. Keep it concise. Do not over-specify.
- **No breadcrumbs.** Do not mention removed code in any durable artifact (code,
  comments, docs). The only place a removal belongs is the commit message that
  removes it, or a comment on a change the removal forces elsewhere.

## Adding a feature

A feature usually touches each package. Read the package's `AGENTS.md` for each
step.

1. Backend: a model and its migration, a service, routes, and schemas. Tests for
   each layer you change.
2. `npm run generate`, for the contract, the client, and the links.
3. Frontend: views and components that use the generated composables. Tests next
   to them.
4. e2e: a test of the flow. For a new page or state of a page, a scan in
   `tests/accessibility.spec.ts`.

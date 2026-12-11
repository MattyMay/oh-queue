# Frontend tests find elements as a user does

A frontend unit test finds an element as a user or a screen reader finds it: by
its role and a key word of its name, by a key word of its label, or by its
state. The test uses the queries of `@testing-library/dom` on the mounted
component, and acts on the page with `@testing-library/user-event`. Vue Test
Utils still mounts the component. The e2e tests find elements in the same way,
with the queries of Playwright.

A test ID is acceptable only when nothing else tells two elements apart: they
have no role, label, or state of their own, and only their wording differs.

A query by role fails when the element is not accessible. So each unit test also
checks a part of the accessibility of the page.

## Considered Options

- **CSS selectors on hooks that only the tests use.** Examples are
  `data-testid`, `data-action`, an id, or a class. The test then depends on how
  the component is built, and not on what the user sees. A refactor that keeps
  the behavior can break it. A test can also pass when a button has no name.
- **`@testing-library/vue`.** Its `render` replaces the mount of Vue Test Utils.
  The tests already mount through one helper that gives each component its
  plugins and its fakes. The queries alone are enough.
- **Queries by the whole text of an element.** A test must not fail when the
  wording changes.

## Consequences

- A test that fills a form and submits it must mount the component in the
  document. A browser does not submit a form that is not in the document, and
  jsdom does the same.
- A test of an interaction goes through the same events as a user: a type, a
  click, or a key. It does not call a handler or set a value directly.
- Some text has no role and no state, such as a count in a sentence. A test can
  find it only by a test ID, until the page gives it a role.

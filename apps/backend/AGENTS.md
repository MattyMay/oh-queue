# backend

FastAPI + SQLAlchemy 2.0 (async) + Alembic, managed with
[uv](https://docs.astral.sh/uv/).

## Commands

```bash
uv sync                             # install the dependencies
uv run pytest                       # tests (needs Postgres)
uv run ruff check . --fix           # lint
uv run ruff format .                # format
uv run pyright                      # type check, strict
npx check-runner                    # every check, in parallel
```

The tests and the `migrations` check need Postgres: `docker compose up -d
db` from the repo root.

## Where things go

To add an endpoint: add a method to a service in `services/`, add the
request and response schemas in `schemas/`, and write the route in a module
under `api/routes/`, one module for each resource. Mount a new module in
`api/router.py`, and register a new model module in
`app/models/__init__.py`. `tests/test_wiring.py` fails when you forget
either.

Route function names must be unique across the app. Each operation in the
schema takes the name of its route function, and the frontend client
takes its names from those.

Put a test in the directory of the layer it calls: `tests/api/`,
`tests/services/`, `tests/models/`, `tests/db/`, or `tests/core/`. A test
that sends requests through `client` belongs in `tests/api/`, even when it
also reads the database.

## Layers

Each layer imports only the layers below it:

```
main → api → schemas → services → models → db → core
```

- **`api/`** speaks HTTP. A route reads the request, calls a service, and
  builds the `*Public` schema from what the service returns. It does not
  import `sqlalchemy`, `app.models`, or `app.db`. Only `api/deps.py` sees
  the database session: it builds the services from it.
- **`schemas/`** is the shape of the API. A `*Public` schema has an `of`
  classmethod that builds it from a service's type, with its constructor.
  Then Pyright checks each field. Do not set `from_attributes`, and do not
  build a schema with `model_validate`: Pyright cannot check either.
  `tests/test_wiring.py` fails when a schema sets `from_attributes`. A
  schema imports service types and `core/`, not models or the database.
- **`services/`** is what the app does. A service is a class that takes its
  dependencies, such as the session and the settings, in its constructor.
  It does not import `fastapi`, `starlette`, or `app.schemas`.
- **`core/`** holds what every layer shares, such as `Role`.

A service returns its own types, not models. Each one is a
`@dataclass(frozen=True, slots=True, kw_only=True)` in the service's
module, with the model's plain name: `services.courses.Course`. Inside a
service, write the model as `models.Course`. A new field on a model
reaches the API only when you add it to the dataclass and to the schema.

A service refuses a request with an error from `services/errors.py`.
`api/errors.py` gives each error its status. A route catches a service
error only when the answer is not JSON, such as a redirect.

The `layers` check (`uv run lint-imports`) holds these rules. Its
contracts are in `[tool.importlinter]` in `pyproject.toml`.

## Transactions

A request is one transaction. `get_db` in `api/deps.py` commits it after
the route returns, and rolls it back when the route raises. A refused
request therefore changes nothing. Keep `scope="function"` on `get_db`.
With the default scope, FastAPI commits after it sends the response, so a
commit that fails still answers 200.

A service does not commit and does not roll back. Then services compose:
one service can call another, and a route can call two, in one
transaction.

- **Flush when you need the database's answer**, such as a new id, or a
  constraint that must refuse a change while the service can still raise.
- **Let a unique constraint refuse a duplicate.** A check before the
  insert is not enough: two requests can both pass it. Use `db.add` for a
  row that cannot repeat another, such as one with only a generated key.
  When a caller can cause a duplicate, insert like this:

  ```python
  row = await db.scalar(
      insert(models.Queue)  # from sqlalchemy.dialects.postgresql
      .values(course_id=course_id, name=name)
      .on_conflict_do_nothing(
          index_elements=[models.Queue.course_id, func.lower(models.Queue.name)]
      )
      .returning(models.Queue)
  )
  ```

  Give the columns or expressions of one unique index. The statement
  returns the new row as a model in the session, or `None` for a
  duplicate. Raise `ConflictError` when a duplicate is an error. Read the
  row that is there when it is not, as `find_or_add_row` does.
- **Catch a duplicate on update.** `UPDATE` has no `ON CONFLICT`. When a
  caller can change a row so that it repeats another, such as a rename,
  run the update in a savepoint (`db.begin_nested()`). Catch the
  `IntegrityError` of that unique index only, and raise `ConflictError`.
- **Change state with a conditional update.** Two users can act on one
  row at once, such as two staff members who help the same student. Do
  not read the state, check it in Python, and then write it. Put the
  check in the statement:

  ```python
  row = await db.scalar(
      update(models.QueueEntry)
      .where(models.QueueEntry.id == entry_id, models.QueueEntry.status == "waiting")
      .values(status="helping", helper_id=actor.id)
      .returning(models.QueueEntry)
  )
  ```

  No row back means that another request changed the row first: raise
  `ConflictError`. A rule over many rows, such as "one open entry for each
  student in a queue", is a partial unique index. Insert against it with
  `on_conflict_do_nothing`, and give `index_where` as literal SQL text,
  such as `text("status != 'closed'")`. A bind parameter works for the
  first five runs on a connection. Then Postgres plans the statement once
  for every value, cannot match the parameter to the index's predicate,
  and fails.
- **Keep a write that a failure must not undo.** Raising rolls back the
  whole request. When the service must keep a record of a failure, such
  as a calendar's sync error, return the failure as a value. The route
  then returns an error response, and does not raise.
- **Signal a change with `announce_queue_change`.** A client that
  watches a queue (`GET /queues/{id}/changes`) gets only a signal that
  the queue changed. It then reads the queue again through the usual
  routes, which check its role. A signal carries no data, so it cannot
  leak what a role must not see. `announce_queue_change` sends Postgres
  `NOTIFY` in the request's transaction. Postgres delivers it only when
  the transaction commits, and drops it when it rolls back.
- **Listen once for each process.** `QueueChanges` in `app/db/changes.py`
  holds one listening connection for each backend process, and passes
  each signal to the streams open in that process. Every process gets
  every signal. Do not open a connection for each stream: a full lab
  would use up the Postgres connections.
- **Do not hold a transaction open.** A streaming route checks access in
  a dependency, as `watch_queue` does. A refusal then still answers with
  its status, and the request's session closes before the stream starts.
  Do not read the database inside the stream.

Code outside a request, such as a script, opens its own transaction with
`new_transaction()`. Work whose pieces are independent, such as syncing
each calendar, opens one transaction for each piece, so that one failure
does not undo the others.

## Check permissions

Services check permissions, not routes. A service method that acts for
someone takes an `actor` first: the signed-in user, or `SYSTEM`.

- Each action on a resource, reads included, is checked by its rule (see
  "Links and locations"). Put every check of the actor in the rule, such
  as course membership or "the entry's own student". Then the rule's
  link and its refusal agree. A check of the request's input, such as
  whether a new helper is staff, stays in the service method.
  `AccessService.require_superuser` is for an action that only scripts
  take, with no route.
- `AccessService` gives the actor's role. It does not load the rows that
  services act on.
- A super user has the admin role in every course, with no membership.
- A service that acts on another service's resource loads it through that
  service's `load(actor, id, action)`, which checks the action's rule. For
  example, `ScheduleService` takes `QueueService` and calls
  `QueueService.load(actor, queue_id, QueueAction.add_schedule)`. Do not
  call `db.get(models.Queue, ...)` outside `QueueService`. Then no method
  can forget the check. A new resource whose rows other services need
  gets its own `load`.
- Routes call the methods that return the service's own types, such as
  `get`, not `load`.
- `SYSTEM` is the app itself, acting for an operator at the command line.
  It passes every check. Scripts act as it. The API layer must not import
  it.

Declare every answer a route can give, from `api/responses.py`, such as
`responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND}`. A route that reads
the session takes `CurrentUser` and declares `UNAUTHORIZED`.

Scripts act through services, never through models or SQL. The `layers`
check holds them to that.

## Models and migrations

```bash
npm run migration -- "<describe the change>"   # from the repo root
```

- Register a new model in `app/models/__init__.py` before you generate.
  Autogenerate sees only the models imported there.
- Upgrade the database to head before you generate a migration.
  Autogenerate compares the models with the database, not with the
  migration files, so a database behind head gives a migration that
  repeats older changes.
- Read each generated migration. Autogenerate writes a rename as a drop
  and an add, and it does not see a new value in a Postgres enum. Add an
  enum value by hand, with `ALTER TYPE ... ADD VALUE`.
- When a migration changes a column's type, make sure the old values
  convert.

The tests build their tables from the models, so they cannot see a bad
migration. The `migrations` check does: it runs every migration on an
empty database, and compares the result with the models.

Store times like this:

- An instant is `DateTime(timezone=True)`, in UTC. Get the current one
  with `datetime.now(UTC)`, never a naive `datetime.now()`.
- A wall time, such as when a schedule starts, has no zone. It is in the
  course's time zone. Name the column or its docstring so that a reader
  knows.

Name each table in singular snake_case, after what one row is, such as
`course_member`. Do not use a word that Postgres reserves: raw SQL does not
quote it, so `SELECT * FROM user` reads the current database role. Add a
word instead: the table for `User` is `user_account`. The `tables` check
holds these rules.

Declare each relationship with `relationship` from `app/db/base.py`. It
sets `lazy="raise"`, because an async session cannot run SQL when code
reads an attribute. Load a relationship in the query that needs it:
`selectinload` for a collection, `joinedload` for a single object. Set
another `lazy` on the model only when every query needs the relationship
and it is small.

A queue takes its open times from schedules or from a calendar, never
both. The database holds it to that, through `queue.hours_source`. A
service that adds the first row of a source sets it, and a service that
deletes the last row clears it. A new source of open times follows the
same pattern.

A calendar's URL is a secret: it can read the whole calendar. Do not
return it from the API, and do not put it in an error message or a log.

## Response bodies

- A route that answers 2xx with JSON returns a named `*Public` schema. The
  frontend checks a body at runtime only against a named schema. A `dict`,
  a plain value, or a union in the return type gets none.
- A route that returns one of several shapes returns a `RootModel` union
  with a `*Public` name, such as `QueueForRolePublic`. Give the shapes a
  field that tells them apart, and set it as the discriminator.
- A route that returns a list returns an object, with the items in its
  `data` field, such as `CoursesWithRolePublic`. The object can take more
  fields later, such as a page cursor, without breaking callers.
- A route that redirects declares it, so the schema shows no body:
  `status_code=status.HTTP_303_SEE_OTHER, response_class=RedirectResponse`.

Name each schema with its resource and a suffix from `SUFFIXES` in
`scripts/schema_names.py`, such as `QueueCreate` or `QueuePublic`. The
suffix says how a route may use the schema. A `PUT` or `PATCH` body is an
`Update` schema, never a `Create` schema, because an update changes a
resource that exists. A `Create` schema may sit inside it, for a new
nested resource. Before you add more exceptions like that one, think
about a route for the nested resource instead. To allow a new kind of
schema, add its suffix to `SUFFIXES`.

The `schema` check holds every rule in this section.

## Links and locations

- Each resource has a `GET` route. A route that answers 201 declares
  `CREATED`, and sets `Location` from the new resource's link:
  `response.headers["Location"] = endpoints.read_entry(entry_id=...).href`.
- Every resource and every list carries `links`: a `*LinksPublic` schema
  with one field for each link, built in its `of`. A link is a relation:
  a name, a request, and why the reader gets it. `self` and the link to
  the parent, such as a queue's `course`, are always set. Some links
  depend on a fact, such as a next page. Others depend on an action.
- An action is something a reader may do to a resource. Give each
  resource an enum of actions in its service module, based on `Action`
  (`services/rules.py`). Each member's value is its rule: who may take
  the action, and in which states. See `QueueAction` in
  `services/queues.py`. Give each member a rule of its own, not a shared
  one: two members with the same rule object are one member.
- Give each resource a `read` action, and check it in `get`. Make one
  action for each distinct rule. A read of what a resource holds, such
  as a queue's entries, uses the resource's `read`. Its link is always
  set. It gets an action of its own only when its rule is stricter, such
  as `read_calendar`.
- A service's type holds `allowed_actions`: the actions the reader may
  take now.
- The same rule refuses the request and sets the link: 403 for the wrong
  reader, and its `refusal`, usually 409, for the wrong state. Do not
  check an action a second way. Give an action's link with
  `AllowedActions(resource.allowed_actions).link(...)`
  (`schemas/link.py`). It takes only that resource's actions. The link
  is null when the reader may not take it. The frontend shows an action
  only when its link is set.
- Use `AllowedActions` only for a link that the server can refuse to
  this reader now, with 403, 409, or 404. Set a link always when the
  reader can always follow it: `self`, the parent, and a read of what
  the resource holds under the resource's `read`, such as a queue's
  `entries`. Set a link on a fact with a plain condition when no reader
  is refused, such as `next` when there is a next page. When a fact also
  decides a refusal, such as a queue without a calendar, put it in the
  rule.
- An action's link is on the resource that the action belongs to. For
  example, `join` is on the queue, not on its list of entries.
- Build every link with a function from `schemas/endpoints.py`, one for
  each operation, such as `endpoints.join_queue(queue_id=...)`. Pyright
  checks the name and the path parameters. `npm run generate` writes the
  file from the OpenAPI schema. Do not edit it: the `schema` check fails
  when it is out of date. A link has no host, so it holds under any host
  that serves the app.
- One action, one route. Do not let a body field decide who may send a
  request. For example, a student leaves with `POST .../leave`, and staff
  close with `POST .../close`.

## Settings

Add a setting to `Settings` in `app/core/config.py`. Do not read
`os.environ`.

Pass the settings to what needs them, so that a test can change them:

- A route takes `AppSettings` from `api/deps.py`.
- A service takes `Settings` in its constructor.
- A function in `core/` takes `Settings` as a parameter, as
  `create_session_token` does.

Do not import the module-level `settings` anywhere else.
`tests/test_wiring.py` fails when a route or service module does.

## Tests

All I/O is async. Do not add a sync database call. `async def test_...`
needs no marker.

- The tests build their tables once for each run, in
  `<POSTGRES_DB>_test`. The `db` fixture empties every table before each
  test. The tests commit for real.
- The `client` fixture shares the `db` session with the app. So an API
  test cannot see whether a request committed. To test the request's
  transaction itself, give the app its own sessions, as
  `tests/api/test_transactions.py` does.
- Setup that calls a service and must commit its work wraps the call in
  `transaction(db)`. Otherwise a request that rolls back takes the setup
  with it.
- `tests/build.py` builds services with their dependencies, wired the way
  `api/deps.py` wires them.
- Give each outside dependency a fake through `app.dependency_overrides`,
  as `conftest.py` does for Google and the calendar feeds.
- The test client reads a whole response before it returns. To test a
  stream, give the route a fake `QueueChanges` whose signals end, as
  `tests/api/test_queues.py` does. Test the real listener with the
  `queue_changes` fixture.
- To test a race, hold a row in an open transaction on `other_db`, start
  the service call as a task, and wait until it blocks. Poll `pg_locks`,
  not `pg_stat_activity`: Postgres takes a snapshot of
  `pg_stat_activity` once for each transaction, so the second read in a
  transaction does not change. See
  `test_grant_finds_a_user_another_transaction_adds_at_once`.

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

The tests and the `migrations` check need Postgres: `docker compose up -d db`
from the repo root.

## Where things go

To add an endpoint: add a method to a service in `services/`, add the request
and response schemas in `schemas/`, and write the route in a module under
`api/routes/`, one module for each resource. Mount a new module in
`api/router.py`, and register a new model module in `app/models/__init__.py`.

Route function names must be unique across the app. Each operation in the schema
takes the name of its route function, and the frontend client takes its names
from those.

Put a test in the directory of the layer it calls: `tests/api/`,
`tests/services/`, `tests/models/`, `tests/db/`, or `tests/core/`. A test that
sends requests through `client` belongs in `tests/api/`, even when it also reads
the database.

## Layers

Each layer imports only the layers below it:

```
main → api → schemas → services → models → db → core
```

- **`api/`** speaks HTTP. A route reads the request, calls a service, and builds
  the `*Public` schema from what the service returns. Only `api/deps.py` sees
  the database session: it builds the services from it.
- **`schemas/`** is the shape of the API. A `*Public` schema has an `of`
  classmethod that builds it from a service's type, with its constructor. Then
  Pyright checks each field. Do not set `from_attributes`, and do not build a
  schema with `model_validate`: Pyright cannot check either.
- **`services/`** is what the app does. A service is a class that takes its
  dependencies, such as the session and the settings, in its constructor.
- **`core/`** holds what every layer shares, such as `Role`.

A service returns its own types, not models. Each one is a
`@dataclass(frozen=True, slots=True, kw_only=True)` in the service's module,
with the model's plain name: `services.courses.Course`. Inside a service, write
the model as `models.Course`. A new field on a model reaches the API only when
you add it to the dataclass and to the schema.

A service refuses a request with an error from `services/errors.py`.
`api/errors.py` gives each error its status. A route catches a service error
only when the answer is not JSON, such as a redirect.

## Transactions

A request is one transaction. `get_db` in `api/deps.py` commits it after the
route returns, and rolls it back when the route raises. A refused request
therefore changes nothing.

A service does not commit and does not roll back. Then services compose: one
service can call another, and a route can call two, in one transaction.

- **Flush when you need the database's answer**, such as a new id, or a
  constraint that must refuse a change while the service can still raise.
- **Let a unique index refuse a duplicate.** A check before the write is not
  enough: two requests can both pass it. When a caller can cause a duplicate,
  such as with a new name or a rename, make the change in a savepoint, and name
  the unique index that may refuse it. Do not repeat the index's columns or
  predicate in a statement.
- **Change state with a conditional update.** Two users can act on one row at
  once, such as two staff members who help the same student. Do not read the
  state, check it in Python, and then write it. Put the check in the statement:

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
  student in a queue", is a partial unique index. Let it refuse a duplicate, as
  above.

- **Keep a write that a failure must not undo.** Raising rolls back the whole
  request. When the service must keep a record of a failure, such as a
  calendar's sync error, return the failure as a value. The route then returns
  an error response, and does not raise.
- **Send only a signal down a stream.** A client that watches a resource gets
  only a signal that it changed. It then reads the resource again through the
  usual routes, which check its role. A signal carries no data, so it cannot
  leak what a role must not see.
- **Listen once for each process.** Streams share one database listener in each
  process. Do not open a connection for each stream: a full lab would use up the
  Postgres connections.
- **Do not hold a transaction open.** A streaming route checks access in a
  dependency. A refusal then still answers with its status, and the request's
  session closes before the stream starts. Do not read the database inside the
  stream.

Code outside a request, such as a script, opens its own transaction. Work whose
pieces are independent, such as syncing each calendar, opens one transaction for
each piece, so that one failure does not undo the others.

## Check permissions

Services check permissions, not routes. A service method that acts for someone
takes an `actor` first: the signed-in user, or `SYSTEM`.

- Each action on a resource, reads included, is checked by its rule (see "Links
  and locations"). Put every check of the actor in the rule, such as course
  membership or "the entry's own student". Then the rule's link and its refusal
  agree. A check of the request's input, such as whether a new helper is staff,
  stays in the service method.
- A super user has the admin role in every course, with no membership.
- A service that acts on another service's resource loads it through that
  service's `load(actor, id, action)`, which checks the action's rule. Do not
  read another service's rows from the database directly. Then no method can
  forget the check. A new resource whose rows other services need gets its own
  `load`.
- Every service checks the actions on its own resource in the same shape, so
  that a reader who knows one service can read the others. Copy the shape of an
  existing service.
- Routes call the methods that return the service's own types, such as `get`,
  not `load`.
- `SYSTEM` is the app itself, acting for an operator at the command line. It
  passes every check. Scripts act as it. The API layer must not import it.

Declare every answer a route can give, from `api/responses.py`, such as
`responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND}`. A route that reads the
session takes `CurrentUser` and declares `UNAUTHORIZED`.

Scripts act through services, never through models or SQL.

## Secrets

A secret, such as a calendar's URL, gives access to what it names. Do not put
one in a response, an error message, or a log. FastAPI's 422 answer repeats the
request's input to the user who sent it. That is allowed, because that user
already has the secret.

## Models and migrations

```bash
npm run migration -- "<describe the change>"   # from the repo root
```

- Upgrade the database to head before you generate a migration. Autogenerate
  compares the models with the database, not with the migration files, so a
  database behind head gives a migration that repeats older changes.
- Read each generated migration. Autogenerate writes a rename as a drop and an
  add, and it does not see a new value in a Postgres enum. Add an enum value by
  hand, with `ALTER TYPE ... ADD VALUE`.
- When a migration changes a column's type, make sure the old values convert.
- Keep each migration compatible with the code of the previous deployment. A
  rollback deploys older code, but the database stays at the new schema, so the
  old code must still run on it. When a change breaks the old code, split it
  over two deployments. First stop using the old form, then remove it in a later
  deployment. For example, stop reading a column in one deployment and drop it
  in the next. A new `NOT NULL` column needs a server default, because the old
  code does not set it.

Store times like this:

- An instant is `DateTime(timezone=True)`, in UTC. Get the current one with
  `datetime.now(UTC)`, never a naive `datetime.now()`.
- A wall time, such as when a schedule starts, has no zone. It is in the
  course's time zone. Name the column or its docstring so that a reader knows.

## Response bodies

- A route that returns one of several shapes returns a `RootModel` union. Give
  the shapes a field that tells them apart, and set it as the discriminator.
- A route that redirects declares it, so the schema shows no body:
  `status_code=status.HTTP_303_SEE_OTHER, response_class=RedirectResponse`.

Before you let a schema of one kind sit inside another, such as a `Create`
inside an `Update`, think about a route for the nested resource instead.

## Links and locations

- Each resource has a `GET` route. A route that answers 201 declares `CREATED`,
  and sets `Location` from the new resource's link:
  `response.headers["Location"] = endpoints.read_entry(entry_id=...).href`.
- Every resource and every list carries `links`: a `*LinksPublic` schema with
  one field for each link, built in its `of`. A link is a relation: a name, a
  request, and why the reader gets it. `self` and the link to the parent, such
  as a queue's `course`, are always set. Some links depend on a fact, such as a
  next page. Others depend on an action.
- An action is something a reader may do to a resource. Give each resource an
  enum of actions in its service module, based on `Action`. Each member's value
  is its rule: who may take the action, and in which states.
- Give each resource a `read` action, and check it in `get`. Make one action for
  each distinct rule. A read of what a resource holds, such as a queue's
  entries, uses the resource's `read`. Its link is always set. It gets an action
  of its own only when its rule is stricter, such as `read_calendar`.
- A service's type holds `allowed_actions`: the actions the reader may take now.
- The same rule refuses the request and sets the link: 403 for the wrong reader,
  and its `refusal`, usually 409, for the wrong state. Do not check an action a
  second way. The frontend shows an action only when its link is set.
- Make a link depend on an action only when the server can refuse it to this
  reader now, with 403, 409, or 404. Set a link always when the reader can
  always follow it: `self`, the parent, and a read of what the resource holds
  under the resource's `read`, such as a queue's `entries`. Set a link on a fact
  with a plain condition when no reader is refused, such as `next` when there is
  a next page. When a fact also decides a refusal, such as a queue without a
  calendar, put it in the rule.
- An action's link is on the resource that the action belongs to. For example,
  `join` is on the queue, not on its list of entries.
- Build every link with a function from `schemas/endpoints.py`, one for each
  operation. Pyright checks the name and the path parameters. A link has no
  host, so it holds under any host that serves the app.
- One action, one route. Do not let a body field decide who may send a request.
  For example, a student leaves with `POST .../leave`, and staff close with
  `POST .../close`.

## Settings

Add a setting to `Settings` in `app/core/config.py`. Do not read `os.environ`.

Pass the settings to what needs them, so that a test can change them:

- A route takes `AppSettings` from `api/deps.py`.
- A service takes `Settings` in its constructor.
- A function in `core/` takes `Settings` as a parameter.

Do not import the module-level `settings` anywhere else.

## Tests

All I/O is async. Do not add a sync database call. `async def test_...` needs no
marker.

- The tests run on a database of their own, and they commit for real. The
  fixtures in `conftest.py` say what each one gives a test.
- The test client reads a whole response before it returns. To test a stream,
  give the route a fake listener whose signals end.
- To test a race, hold a row in an open transaction on a second session, start
  the service call as a task, and wait until it blocks.

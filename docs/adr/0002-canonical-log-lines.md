# Each unit of work writes one canonical log line

The backend writes one log line for each unit of work, when the work ends. Code
adds fields to the line while the work runs. One line holds all that we know
about the work, so one search answers a question such as "what happened to this
request at 3:42?". At this scale, `docker compose logs` and `jq` are enough, and
we need no log service.

There are three kinds of unit:

- **`request`**: an HTTP request. The line is written even when the app fails
  with an unexpected error.
- **`stream`**: an event stream. Its opening is a `request` line, written when
  the response starts. A `stream` line follows when the stream ends. Both have
  the same `request_id`. A refused stream writes only the `request` line.
- **`job`**: one run of a background job that repeats, such as the calendar
  sync. A one-off command, such as a migration, a seed, or a grant, writes no
  line.

## The line

Each line is one JSON object on stdout, at level INFO. Keys are flat and in
`snake_case`.

Every line has:

- `ts`: the time, in ISO 8601 UTC.
- `version`: the deployed version, from the `APP_VERSION` setting.
- `kind`: `request`, `stream`, or `job`.
- `duration_ms`, `db_queries`, and `db_ms`: the time of the work, the number of
  database queries, and the time spent in them.

A `request` line also has:

- `request_id`: nginx makes it, and the backend makes one when nginx did not.
  The response returns it in the `X-Request-ID` header. The frontend shows it in
  an error alert, so that a user can report it.
- `method`, `route`, and `status`. `route` is the route template, such as
  `/api/v1/queues/{queue_id}`, not the path. Each path parameter is a field of
  its own.
- `user_id` (null when signed out) and `superuser`.
- `role`: the role that a course access check found.
- `course_id`, `queue_id`, and `entry_id`: the services add the ids of the
  records they load. The key for an id is the same as the name of its path
  parameter.
- `entry_event` and `outcome`: when the request makes an entry event.
- `error`: the class name of the error, and not its message.

A `stream` line also has `stream_seconds`, `events_sent`, and `end`:
`client_closed`, `server_shutdown`, or `error`.

A `job` line also has `job`, the name of the job, and the counts of its work.
The calendar sync gives `calendars`, `calendars_failed`, and
`failed_queue_ids`.

The code accepts only declared fields, each with a type. A new field is a change
that a reviewer sees.

## What is never logged

These logs hold data about students. Never log:

- an email address or a name,
- the description of an entry, or the text of a chat message,
- a calendar URL, which is a secret,
- a query string or a request body.

The IP address and the user agent stay in the nginx access log only.
`request_id` joins the two logs when you need both.

## Around the line

- A traceback is a separate record at level ERROR. The canonical line stays one
  line.
- The uvicorn access log is off. The canonical line replaces it.
- The line is JSON in development too. There is one format, and the tests read
  it.
- Production rotates the logs, so that they do not grow without limit.
- Tests capture the records that the app emits and assert their fields.

## Considered Options

- **Log statements where the code runs, at many levels.** Each module writes
  its own lines. One request then gives many lines that you must join, and each
  line holds only part of the facts.
- **logfmt.** It is easier to read raw. But null values and values with spaces
  are awkward, and tools read JSON with no setup.
- **A readable format in development.** It is a second code path, and no test
  runs it. `jq` makes JSON readable.
- **Log the error message.** Messages are for users, and they can hold names or
  email addresses. Every service message would then have to keep personal data
  out, and that rule is easy to break. The class, the route, and the ids are
  usually enough.
- **Log the IP address and the user agent on our line.** nginx already logs
  them. Two copies of personal data need two retention rules.
- **A line for each calendar that fails to sync.** The error is already stored
  on the calendar, where admins see it. The run line lists the queues that
  failed.
- **A log level from the status, such as WARNING for a 404.** A level that
  depends on the result makes "one line, always" harder to read. `status` and
  `error` already tell how the work ended.

## Consequences

- To find who a `user_id` is, you must query the database.
- A field that a service adds must be in the declared set. A new kind of fact
  needs a reviewed change to that set.
- Production must set `APP_VERSION`. Development defaults it to `dev`.
- Without nginx, as in development, there is no IP address or user agent in any
  log.
- A stream that runs for hours writes its second line only when it ends. If the
  process dies, that line is lost.
- The entry history stays in the database. The logs are not an audit trail.

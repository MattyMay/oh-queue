# oh-queue

oh-queue is an office hours queue system developed for the EECS department at
the University of Michigan.

## Requirements

- [Node.js](https://nodejs.org/) 22.18 or newer
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Docker](https://docs.docker.com/get-docker/) with Compose

## Development

### Setup

With Docker running, run this once after you clone the repo:

```bash
npm run setup
```

It creates `.env` from `.env.example`, installs the dependencies of every
package, downloads the browsers for the end-to-end tests, and builds the
development Docker images. It may ask for your password to install system
libraries that the browsers need.

You can run it again at any time. It never changes a line of your existing
`.env`. It only adds, at the end, each setting from `.env.example` that your
`.env` does not have.

### Run the dev stack

This starts the database, the backend, the frontend, and a process that syncs
queue calendars. It also applies any new database migrations. The backend and
the frontend reload when you change their code.

```bash
docker compose up
docker compose down       # stop
docker compose down -v    # stop, and delete the database
```

- App: http://localhost:5173
- API docs: http://localhost:5173/api/docs

You don't need a sign-in provider for development. To sign in, set a `dev_user`
cookie to any email address. For example, run this in the browser console on the
app's page, then reload:

```js
document.cookie = "dev_user=student@example.edu; path=/";
```

To become someone else, set the cookie to another address. A new address gets a
new user.

The comments in [docker-compose.yml](docker-compose.yml) say which changes need
a restart or a rebuild.

### Generate sample data

A new database is empty. While the stack is running, add sample courses, queues,
and users:

```bash
docker compose exec backend python -m scripts.seed
```

Then sign in as one of the sample users:

| Email                 | Role                                      |
| --------------------- | ----------------------------------------- |
| `admin@example.edu`   | Super user                                |
| `staff@example.edu`   | Staff in one course, and admin in another |
| `student@example.edu` | Student                                   |

The seed doesn't run when the database already has a course. To start over, run
`docker compose down -v`, which deletes the whole database, then start the stack
and seed again.

A super user can create and delete courses, and has the admin role in every
course. To make any other address a super user:

```bash
docker compose exec backend python -m scripts.superuser grant <email>
```

Use `revoke` in place of `grant` to undo it.

To make an address a super user each time it signs in with the `dev_user`
cookie, also after you delete the database, add it to `DEV_SUPERUSERS` in
`.env`.

### Test and run static analysis

To run the full QA suite that is run during CI:

```bash
npm run check
```

If you'd like to run only the static analysis checks:

```bash
npm run check-static
```

To run only some checks, name a package or a single check:

```bash
npm run check -- frontend
npm run check -- backend:test
```

When a check fails, the summary shows the command that runs it again. Some
failures, such as formatting, can be fixed for you:

```bash
npm run fix
```

After you change the backend's API, update the API schema and the code generated
from it, and commit the results with your change. `npm run fix` does this too.

```bash
npm run generate
```

## Releases

Each release is a tag on `main`, named for its date: `version-YYYY-MM-DD`. For
example, `version-2026-12-14` is the release of December 14, 2026.

Currently, only the most recent version is supported.

## Production

The production stack runs on one host with Docker. nginx serves the app over
HTTPS on port 443, and redirects port 80 to it. The database runs in the stack
too.

Before you start, you need:

- A domain name that points to the host, and a TLS certificate for it.
- An OpenID Connect provider to sign users in, with oh-queue registered as a web
  application.

### Deploy for the first time

Clone the repo on the host, check out the latest release, and create `.env`:

```bash
git checkout <tag>
cp .env.prod.example .env
```

Fill in `.env`. Its comments describe each setting. Set `APP_VERSION` to the
release's tag. Then build and start the stack:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Make yourself a super user, so that you can create courses:

```bash
docker compose -f docker-compose.prod.yml exec backend python -m scripts.superuser grant <email>
```

To show users' photos from your institution, see
[Provide a photo source](docs/photo-sources.md).

### Deploy a new release

Check out the new tag, and set `APP_VERSION` in `.env` to match:

```bash
git fetch --tags
git checkout <tag>
```

Then run the same `up` command again. It applies any new database migrations
before the app starts.

To roll back, do the same with the previous tag. The database keeps its newer
migrations.

The comments in [docker-compose.prod.yml](docker-compose.prod.yml) say how to
read the logs and how to reload a renewed certificate.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md).

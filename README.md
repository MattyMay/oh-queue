# oh-queue

## Requirements

- [Node.js](https://nodejs.org/) 22.18 or newer
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Docker](https://docs.docker.com/get-docker/) with Compose

## Set up

Once, after you clone:

```bash
npm run setup
```

It checks the tools, writes the `.env` files, installs the dependencies,
and builds the dev images. You can run it again at any time.

## Run the development stack

```bash
docker compose up
```

- App: http://localhost:5173
- API docs: http://localhost:5173/api/docs

Source edits reload. To sign in without Google, set the cookie
`dev_user=<email address>` on `localhost:5173`.

```bash
docker compose down       # stop
docker compose down -v    # stop, and delete the database
```

After a dependency change, run `docker compose up --build` for the backend,
or `docker compose restart frontend` for the frontend.

## Check

```bash
npm run check-static    # lint, format, types, generated files; no stack needed
npm run check           # every check, tests included; start the stack first
npm run fix             # write generated files, fix lint, format
```

After you change an API route, run `npm run generate` and commit the
result.

## More

Each package's conventions, commands, and layout are in its `AGENTS.md`:
[repo](AGENTS.md), [backend](apps/backend/AGENTS.md),
[frontend](apps/frontend/AGENTS.md), [e2e](e2e/AGENTS.md). The repo file
also covers debugging and signing in.

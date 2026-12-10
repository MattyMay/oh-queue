# oh-queue

<!-- TODO: one or two sentences on what oh-queue is and who uses it. -->

## Requirements

- [Node.js](https://nodejs.org/) 22.18 or newer
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Docker](https://docs.docker.com/get-docker/) with Compose

## Set up

<!-- TODO: what setup does. -->

```bash
npm run setup
```

## Run

<!-- TODO: what starts, and how to sign in. -->

```bash
docker compose up
docker compose down       # stop
docker compose down -v    # stop, and delete the database
```

- App: http://localhost:5173
- API docs: http://localhost:5173/api/docs

## Sample data

<!-- TODO: when to seed, and what a super user can do. -->

```bash
docker compose exec backend python -m scripts.seed
docker compose exec backend python -m scripts.superuser grant <email>
```

## Check

<!-- TODO: when to run which check. -->

```bash
npm run check-static
npm run check
npm run fix
npm run generate
```

## Deploy

<!-- TODO: where production runs, and how a release is tagged. -->

```bash
cp .env.prod.example .env
docker compose -f docker-compose.prod.yml up -d --build
```

## Contribute

<!-- TODO: how to contribute, and links to the AGENTS.md files and docs/adr/. -->

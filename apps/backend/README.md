# backend

FastAPI + SQLAlchemy 2.0 (async) + Alembic, managed with
[uv](https://docs.astral.sh/uv/).

## Local development

```bash
cp .env.example .env          # adjust POSTGRES_* if needed
uv sync                       # create .venv and install deps
uv run alembic upgrade head   # apply migrations (needs a running Postgres)
uv run fastapi dev app/main.py
```

The API is served at http://localhost:8000, interactive docs at
http://localhost:8000/docs.

> Need a database? From the repo root: `docker compose up -d db`.

## Migrations

```bash
uv run alembic revision --autogenerate -m "add tickets table"
uv run alembic upgrade head
```

Register new model modules in `app/models/__init__.py` so autogenerate can see
them.

## Tests

```bash
uv run pytest
```

Docker must run. The tests start their own Postgres server, from
`docker-compose.test.yml`, and leave it running for the next run.

## Layout

```
app/
  main.py            # app factory + middleware
  core/config.py     # settings (pydantic-settings)
  db/                # engine, session, declarative Base
  models/            # SQLAlchemy models
  schemas/           # Pydantic request/response models
  api/               # routers (routes/ holds the endpoint modules)
alembic/             # migration environment + versions/
tests/
```

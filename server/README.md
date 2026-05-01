# omni-brain

The cloud backend behind the OMNI companion app and pebble. Owns the user's
rolling conversation thread, runs the agent loop, and pushes replies back to
connected clients.

Scope today is **S1 — skeleton only**. Endpoints exist; the agent, audio, and
integrations slot in over S3–S7.

## Layout

```
server/
  app/
    main.py              FastAPI entry + CORS
    config.py            settings (reads repo-root .env, then server/.env)
    db.py                async SQLAlchemy engine + session
    models.py            User, Device, Message
    auth/                email+password, JWT, HTTP+WS deps
    api/                 health, messages (REST)
    ws/                  chat (WebSocket), hub (per-user connection registry)
  migrations/            alembic (Postgres)
  tests/                 pytest (sqlite in-memory)
  Dockerfile             python:3.12-slim, runs alembic + uvicorn
  fly.toml               omni-brain.fly.dev
```

## Local dev

```bash
cd server
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'

# Tests — hermetic, use sqlite in-memory, no Postgres required
.venv/bin/pytest

# Run against local Postgres
export DATABASE_URL=postgresql+asyncpg://omni:omni@localhost:5432/omni_brain
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

## Deploy to Fly.io

One-time setup:

```bash
cd server
flyctl launch --no-deploy --name omni-brain --region iad
flyctl postgres create --name omni-brain-db --region iad
flyctl postgres attach omni-brain-db --app omni-brain

flyctl secrets set \
    JWT_SIGNING_KEY="$(openssl rand -hex 32)" \
    --app omni-brain
```

Deploy:

```bash
flyctl deploy --app omni-brain
```

Smoke test:

```bash
curl https://omni-brain.fly.dev/healthz
curl -X POST https://omni-brain.fly.dev/auth/signup \
    -H 'content-type: application/json' \
    -d '{"email":"me@example.com","password":"hunter2hunter2"}'
```

## API surface (S1)

- `GET /healthz` — liveness
- `POST /auth/signup` `{email, password, name?}` → `{token, user}`
- `POST /auth/login` `{email, password}` → `{token, user}`
- `GET /messages?limit=50&before=<iso>` — thread history (oldest first)
- `WS /ws/chat?token=<jwt>` — send `{type:"message", content:"..."}`, receive
  `{type:"ready"}` on connect and `{type:"message", id, role, content, created_at}`
  events. In S1 the assistant is an echo; S3 replaces it with an agent turn.

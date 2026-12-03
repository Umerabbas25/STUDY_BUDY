# StudyBud

A production-shaped social learning platform built with Django 6, Django REST
Framework, PostgreSQL, Celery, Redis, and Groq-hosted models
(`openai/gpt-oss-20b`).

Students create study rooms by topic, hold threaded discussions, follow topics
and each other, and ask an AI assistant for summaries, reply suggestions, and
help with the material.

---

## Stack

| Layer | Technology |
| --- | --- |
| Web | Django 6.0, server-rendered templates + vanilla JS |
| API | Django REST Framework, SimpleJWT, drf-spectacular |
| Database | PostgreSQL (the only supported database) |
| Background jobs | Celery worker + Redis broker |
| Job results | `django-celery-results` (PostgreSQL) |
| Cache | Redis (`django.core.cache.backends.redis.RedisCache`) |
| AI | Groq API (`openai/gpt-oss-20b`) called **only** inside Celery tasks |
| Static files | WhiteNoise (hashed manifest in production) |
| Server | Gunicorn |
| Tests | pytest, pytest-django, pytest-cov |
| Deployment | Docker + Docker Compose, or Render + Neon (free) |

---

## Architecture highlights

### AI calls never block a request

```
Browser ──POST /api/rooms/12/summarize/──▶ Django view
                                             │  cache hit? ──yes──▶ 200 + summary
                                             │  no
                                             ▼
                                       Celery task (.delay)
                                             │
                                             ▼
                                       202 { task_id, status_url }
Browser ──GET /api/tasks/<id>/ (poll)──▶ task state: STARTED / SUCCESS / FAILURE
                                             │
                                             ▼
                                     Groq API → result → cache (Redis)
```

* `POST /api/rooms/<id>/summarize/` returns `202` immediately.
* The browser polls `/api/tasks/<task_id>/` until the job finishes.
* Task ids are scoped to the user who created them.
* Summaries are cached for 15 minutes under a key that includes the last
  message id, so an unchanged conversation is never re-summarized.
* Provider failures are translated into safe, actionable messages (for
  example, an invalid API key returns a `401` explanation instead of a stack
  trace).

The same pattern powers smart replies (`POST /api/messages/<id>/suggest-reply/`)
and the AI assistant (`POST /api/ai-chat/`). A missing or invalid
`GROQ_API_KEY` does not break the request: the job fails with a clear message
that the UI displays, and the rest of the app keeps working.

### Room creation

* The create/edit room form lists existing topics and includes an **Other —
  type a new topic** option. Typed topics are matched case-insensitively, so
  duplicate topics are reused instead of created again.

### API hardening

* JWT authentication (`/api/token/`) plus session auth for the web UI.
* Object-level permissions: only a room host can edit/delete a room; only a
  message owner can delete a message.
* Scoped throttling: separate rates for anonymous users, authenticated users,
  AI endpoints, authentication endpoints, and task polling (a high limit, so
  the browser can poll every 800 ms without tripping the AI quota).
* Pagination on every list endpoint with a capped `?page_size=` (max 100).
* Search and ordering filters on rooms/topics/users.
* OpenAPI 3 schema and Swagger UI at `/api/docs/`.

### Caching

* Home-page topic list and site statistics are cached for 2 minutes and
  invalidated when a room is created, updated, or deleted.
* AI summaries are cached in Redis.
* Task ownership records are cached with a 1-hour TTL.

---

## Quick start with Docker

Requirements: Docker Desktop (or Docker Engine + Compose v2).

```bash
cp .env.example .env
# edit .env: set SECRET_KEY, DB_PASSWORD, and GROQ_API_KEY
docker compose up --build
```

Open <http://localhost:8000>. The stack starts:

| Service | Purpose |
| --- | --- |
| `web` | Gunicorn + Django, runs migrations and `collectstatic` on boot |
| `worker` | Celery worker executing AI jobs |
| `db` | PostgreSQL 18 |
| `redis` | Redis 7 (broker + cache, AOF enabled) |

Compose runs with `DEBUG=False` regardless of the local `.env` value; export
`DOCKER_DEBUG=True` if you need Django debug mode inside the stack.

On first boot, the `web` service seeds the demo users, topics, rooms, and
messages from `fixtures/legacy_data.json` into the empty database. Seeded
accounts use the password `pass1234` (for example `sara_ux`). Set
`LOAD_FIXTURES=0` in `.env` to start with an empty database, then create an
admin with `docker compose exec web python manage.py createsuperuser`.

Useful commands:

```bash
docker compose logs -f web worker
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py shell
docker compose down            # stop
docker compose down -v         # stop and delete database/cache volumes
```

Health probe: `GET /health/` returns `200 {"status": "ok"}` when the database
and cache are reachable, `503` otherwise.

---

## Local development (without Docker)

PostgreSQL and Redis must be running locally (Redis can be started with
`docker run -d -p 6379:6379 redis:7-alpine`).

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt

cp .env.example .env            # set DB_* and GROQ_API_KEY
python manage.py migrate

# terminal 1 — web
python manage.py runserver

# terminal 2 — worker (required for AI endpoints)
celery -A studybud worker -l info --pool=solo   # --pool=solo on Windows
```

If Redis is not running, leave `REDIS_URL` empty. The project then falls back
to an in-memory cache and eager Celery execution, so AI requests still work in
a single process — convenient for a quick look, not for production.

### Environment variables

| Variable | Default | Notes |
| --- | --- | --- |
| `SECRET_KEY` | dev-only value | Required in production |
| `DEBUG` | `True` | Set `False` in production |
| `ALLOWED_HOSTS` | localhost + testserver | Comma separated |
| `CSRF_TRUSTED_ORIGINS` | empty | Comma separated origins |
| `DATABASE_URL` | empty | Hosted PostgreSQL URL; takes priority over `DB_*` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | `studybud`, `studybud`, empty | PostgreSQL credentials |
| `DB_HOST`, `DB_PORT` | `127.0.0.1`, `5432` | `db`/`5432` in Compose |
| `REDIS_URL` | empty | Enables Redis cache + Celery |
| `CELERY_BROKER_URL` | `REDIS_URL` | Broker URL |
| `CELERY_TASK_ALWAYS_EAGER` | auto | Force synchronous execution |
| `GROQ_API_KEY` | empty | Required for AI features |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | A chat model available to your Groq key; older model names may return `model_not_found` |
| `THROTTLE_ANON/USER/AI/AUTH` | see `.env.example` | DRF rate strings |
| `THROTTLE_TASK` | `12000/hour` | Polling limit for async job status |
| `LOAD_FIXTURES` | `0` (local) / `1` (Compose) | Seed demo data when the DB is empty |

---

## API

Interactive docs: <http://localhost:8000/api/docs/>  
ReDoc: <http://localhost:8000/api/redoc/>  
Raw schema: <http://localhost:8000/api/schema/>

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/register/` | — | Create an account |
| `POST` | `/api/token/` | — | Obtain JWT pair (rate limited) |
| `POST` | `/api/token/refresh/` | — | Refresh a JWT |
| `GET` | `/api/rooms/` | — | Paginated rooms (`?search=`, `?topic=`, `?page_size=`) |
| `POST` | `/api/rooms/` | ✔ | Create a room |
| `PATCH/DELETE` | `/api/rooms/<id>/` | host | Edit/delete a room |
| `GET` | `/api/rooms/<id>/messages/` | — | Threaded messages |
| `POST` | `/api/rooms/<id>/summarize/` | ✔ | Queue a summary (202) |
| `POST` | `/api/messages/<id>/suggest-reply/` | ✔ | Queue reply suggestions (202) |
| `POST` | `/api/ai-chat/` | ✔ | Queue an assistant question (202) |
| `GET` | `/api/tasks/<task_id>/` | ✔ | Poll an async AI job |
| `POST` | `/api/users/<id>/follow/` | ✔ | Toggle a user follow |
| `GET` | `/api/search/?q=` | — | Search rooms, topics, users |

Example:

```bash
curl -X POST http://localhost:8000/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "sara_ux", "password": "pass1234"}'

curl -X POST http://localhost:8000/api/rooms/12/summarize/ \
  -H "Authorization: Bearer <access>"
# → 202 {"task_id": "...", "status": "queued", "status_url": "/api/tasks/.../"}

curl http://localhost:8000/api/tasks/<task_id>/ \
  -H "Authorization: Bearer <access>"
# → {"status": "SUCCESS", "result": {"summary": "...", ...}}
```

---

## Tests and coverage

```bash
python -m pytest
```

The suite runs against a real PostgreSQL test database (it reads `DATABASE_URL`
or `DB_*` from `.env`) and uses eager Celery with mocked provider calls, so no
Redis or worker is required. Coverage is enforced at 70% (currently ~88%).

```bash
python -m pytest --cov=base --cov-report=html
```

---

## Project layout

```
studybud/
  settings.py        environment-driven settings
  celery.py          Celery app (autodiscovers base.tasks)
  urls.py            admin, API docs, API, HTML routes
base/
  models.py          Topics, Room, Messages, Follow, TopicFollow
  views.py           server-rendered pages + /health/
  tasks.py           all LLM calls (summaries, replies, chat)
  ai_views.py        async AI endpoints + task status polling
  api_views.py       DRF viewsets, permissions, throttles
  pagination.py      capped page-number pagination
  permissions.py     host/owner object permissions
  serializers.py     API representations
  cache_utils.py     home-page cache invalidation
templates/           shared layout, navbar, icons, partials
static/              design system, app JS, favicon
tests/               pytest suite + test settings
Dockerfile           Gunicorn image
docker-compose.yml   web + worker + PostgreSQL + Redis
entrypoint.sh        collectstatic + migrate + optional demo seed, then exec
```

---

## Free deployment (Render + Neon)

The repository ships a [`render.yaml`](render.yaml) Blueprint that runs the
existing Docker image as a **free** Render web service, backed by a **free**
Neon PostgreSQL database. No credit card is required for either account.

Celery runs in eager mode there (`CELERY_BROKER_URL=memory://`), because free
Render compute cannot run a background worker. AI requests therefore execute
inside the HTTP request; the Groq call is still isolated in a task function
and completes well within gunicorn's 60-second timeout. The service runs one
gunicorn process with four threads so the in-memory cache (task ownership and
summaries) stays consistent while requests keep flowing. On any paid host, set
a Redis broker and run the worker as usual to restore fully asynchronous jobs.

### 1. Create the database (Neon)

1. Sign up at <https://neon.com> (GitHub login works).
2. Create a project, then copy the **connection string** from *Connect*.
3. Keep `?sslmode=require` in the URL.

Neon's free tier is permanent and scales to zero after 5 minutes of inactivity
(the first query then wakes it, adding a second or two).

To run host commands (`manage.py`, pytest) against the hosted database, put the
same **direct** (non-pooled) URL in your local `.env` as `DATABASE_URL`. Docker
Compose ignores `DATABASE_URL` and keeps using its local `db` container, so the
two environments can coexist.

### 2. Deploy the web service (Render)

1. Sign up at <https://render.com> with GitHub.
2. Choose **New → Blueprint**, connect this repository, and apply
   `render.yaml`.
3. When Render asks for the secret values, paste:
   * `DATABASE_URL` — the Neon connection string
   * `GROQ_API_KEY` — your Groq key
4. Wait for the build. The container runs `collectstatic`, `migrate`, and (on
   the first boot, when `LOAD_FIXTURES=1`) seeds the demo content.

Render assigns a URL such as `https://studybud-xxxx.onrender.com`. The settings
automatically trust `RENDER_EXTERNAL_HOSTNAME`, so `ALLOWED_HOSTS` and
`CSRF_TRUSTED_ORIGINS` need no manual editing.

Free web services sleep after 15 minutes of inactivity and take about a minute
to wake; the first request after a nap may be slow. Everything else — rooms,
messages, follows, the REST API, docs, and all three AI tools — works normally.

### 3. Verify the deployment

```bash
curl https://YOUR-SERVICE.onrender.com/health/
# → {"status": "ok"}

curl -X POST https://YOUR-SERVICE.onrender.com/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "sara_ux", "password": "pass1234"}'
```

Then open `/`, `/login/`, `/api/docs/`, and try a room summary, smart replies,
and the AI assistant. Demo login: `sara_ux` / `pass1234`.

### Manual environment variables

If you deploy the Docker image somewhere else, set at minimum:

```env
DEBUG=False
SECRET_KEY=<long random string>
ALLOWED_HOSTS=your-host.example.com
CSRF_TRUSTED_ORIGINS=https://your-host.example.com
DATABASE_URL=postgresql://user:pass@host/db?sslmode=require
GROQ_API_KEY=<key>
GROQ_MODEL=openai/gpt-oss-20b
# Only when no Celery worker is running:
CELERY_BROKER_URL=memory://
CELERY_TASK_ALWAYS_EAGER=True
```

## Deployment notes

* Build with `docker compose build` and run `docker compose up -d`.
* Set `DEBUG=False`, a strong `SECRET_KEY`, real `ALLOWED_HOSTS`, and
  `CSRF_TRUSTED_ORIGINS` for the public domain.
* Terminate TLS at a reverse proxy and set `SECURE_SSL_REDIRECT=True`,
  `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, and
  `SECURE_HSTS_SECONDS=31536000` once HTTPS is confirmed.
* Scale workers independently: `docker compose up -d --scale worker=3`.
* Back up the `postgres_data` volume; task results live there too.
* Monitor `/health/` and the Celery queue depth. `django-celery-results`
  stores job history in the admin.

### Legacy SQLite data

The original SQLite data was exported to `fixtures/legacy_data.json` and
loaded into PostgreSQL. To reproduce on a fresh database:

```bash
python manage.py migrate
python manage.py loaddata fixtures/legacy_data.json
```

Seeded accounts use the password `pass1234` (for example `sara_ux`,
`markus_js`, `dev_omar`).

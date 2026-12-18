# IncidentDesk

[![Verify](https://github.com/arham2129/incidentdesk/actions/workflows/verify.yml/badge.svg)](https://github.com/arham2129/incidentdesk/actions/workflows/verify.yml) · [Mobile view](docs/mobile.png) · [OpenAPI](docs/openapi.yml) · [Tests](core/test_incidents.py)

Coordinate incident response in Django. Teams share live updates, escalate overdue incidents and publish advisories without exposing internal notes.

[Watch the 18-second dashboard walkthrough](docs/tour.mp4) · Captioned MP4 using project screenshots

![IncidentDesk dashboard with fictional demo data](docs/desktop.png)

## Run the demo

From a clone with Docker Compose v2, run

```sh
docker compose up --build
```

Open [localhost:8423](http://127.0.0.1:8423/) and sign in with **demo** / **demo-local**. Setup migrates PostgreSQL and seeds fictional records on first start. Use a fresh browser profile for each application if running several at once, as localhost cookies can be shared across ports.

## Walk through an incident

1. Open two signed-in windows. Report a P1 incident with a private title and an optional public advisory. The reporter becomes the initial owner.
2. Assign a teammate, add an internal update and move the incident to Monitoring. The other window refreshes via WebSocket. An active draft stays in place and shows an update notice.
3. Open **Public status** in a signed-out browser. Only explicitly published messages for active incidents appear. Resolve the incident and reload the public page. The advisory disappears and the internal timeline becomes read-only.

## Boundaries and escalation

```mermaid
flowchart LR
  Responder --> DRF --> PostgreSQL
  DRF -->|on commit| Channels --> Redis --> Teammates
  Beat --> Worker -->|lock overdue rows| PostgreSQL
  Worker --> Email
```

```mermaid
erDiagram
  ORGANIZATION ||--o{ TEAM : contains
  TEAM }o--o{ USER : includes
  TEAM ||--o{ INCIDENT : handles
  USER o|--o{ INCIDENT : owns
  INCIDENT ||--o{ UPDATE : logs
```

Team membership gates both reads and writes. [The update endpoint](core/views.py) checks reassignment against the same team and locks the incident before changing its state. WebSocket messages contain only a refresh signal. The next HTTP request checks membership again. Without Redis, notifications stay in one process.

| Severity | Resolution target |
| --- | --- |
| P1 | 15 minutes |
| P2 | 1 hour |
| P3 | 4 hours |

[The minute sweep](core/tasks.py) skips locked records, promotes unresolved overdue incidents to P1, appends one escalation entry and queues an email. Email delivery is best effort. The console backend prints mail to worker logs by default. Add test addresses to team members in Django admin to see messages. The public status URL is intentionally accessible to anyone with the link.

## Optional integrations

Create organizations and manage team membership through Django admin. New accounts start without team access. For GitHub OAuth, register the callback `http://127.0.0.1:8423/accounts/github/login/callback/`, then set `GITHUB_ID` and `GITHUB_SECRET`. Set `SENTRY_DSN` to enable error reporting. Keep credentials outside Git. Local tests use sessions, JWT and Django's in-memory email backend. They do not contact these third-party services.

## API and local development

[Swagger UI](http://127.0.0.1:8423/docs/) loads assets from a CDN. The [schema](docs/openapi.yml) also works offline. The browser uses Django sessions and CSRF protection. API clients can POST a JSON username and password to `/api/token/`, send the access token as `Authorization: Bearer <token>`, and exchange the refresh token at `/api/refresh/`.

For development without containers, use Python 3.12 in a virtual environment and a local PostgreSQL database named `incidentdesk`. Set `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` and optionally `PGDATABASE`. The test role needs permission to create a disposable database. Run from the repository root.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python -m pytest -q
python -m daphne -b 127.0.0.1 -p 8423 core.asgi:application
```

Without a broker, tasks run inline and scheduled work needs a manual trigger. Run `python manage.py shell -c "from core.tasks import maintain; maintain()"` or start the Compose stack. Compose runs a single Celery worker with embedded Beat. Keep one scheduler when scaling workers. Tests run with local defaults and real PostgreSQL. The [workflow](.github/workflows/verify.yml) also checks migrations, the API contract, Compose startup and Celery connectivity.

Use `python manage.py createsuperuser` for local administration at `/admin/`. To stop the container stack while preserving data, run `docker compose down`.

## Scope

An independent portfolio project. The Compose profile is for loopback use with disposable data. Before hosting, remove demo seeding, replace demo secrets and database credentials, configure allowed hosts and HTTPS, isolate internal services, serve static files separately and run Django's deployment checks. No live customer data or production deployment is implied.

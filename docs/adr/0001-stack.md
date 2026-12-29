# ADR 0001: Technology Stack & Pinned Versions

- **Status:** Accepted
- **Date:** 2026-12-29
- **Phase:** 0 (Foundation)

## Context

Fjellbo must run locally with one command, run deterministically in CI against both PostgreSQL and SQLite, and deploy to a free PythonAnywhere account (Python 3.13, single WSGI worker, 512 MiB disk limit, SQLite without WAL, no Node on the server).

## Decision

| Layer | Technology | Pinned Version (Lockfile) | Notes |
|---|---|---|---|
| Python runtime | CPython | 3.13.12 (via `uv`) | Matches PythonAnywhere ceiling; `requires-python = ">=3.13,<3.14"` |
| Backend framework | Django | 6.1.4 | WSGI-safe, migrations, SQLite `transaction_mode: IMMEDIATE` |
| API & OpenAPI | django-ninja | 1.8.0 | Generates `/api/openapi.json`; compatible with Django 6.1 |
| PostgreSQL driver | psycopg[binary] | 3.3.11 | Used in local PG and CI PostgreSQL matrix |
| Backend tests | pytest + pytest-django + pytest-cov | 9.2.0 / 4.14.0 / 7.1.0 | Unit and API tests only |
| Backend lint & types | Ruff + mypy + django-stubs | 0.17.8 / 1.20.2 / 6.1.4 | Ruff `TID251` bans direct `datetime.now()` / `timezone.now()` |
| Frontend runtime | React + React DOM | 19.2.x | Pinned in `frontend/package-lock.json` |
| Language & bundler | TypeScript + Vite | 5.9.x / 7.3.x | Dev proxy `/api` → Django; production bundle in `frontend/dist/` |
| Styling | Tailwind CSS (`@tailwindcss/vite`) | 4.1.x | Bundled locally, zero runtime CDN calls |
| Client data & routing | TanStack Query + React Router | 5.90.x / 7.13.x | Real loading/error/stale states and URL-backed filters |
| Frontend tests & lint | Vitest + Testing Library + ESLint | 4.0.x / 16.3.x / 9.39.x | Strict TypeScript, `no-explicit-any: error` |
| Task runner | `just` | 1.60.0 | Single canonical `just check` used locally and in CI |

## Consequences

- `backend/uv.lock` and `frontend/package-lock.json` are committed and updated only with owner approval for new dependencies.
- Additional UI libraries (`dnd-kit`, headless accessible dialog/combobox primitives) will be added and pinned when introduced in Phases 2–5.

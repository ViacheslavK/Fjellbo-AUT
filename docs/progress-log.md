# Progress Log

Append a short entry after every session. Assume the next agent has no memory of this session.

## 2026-12-29 — Phase 0 (Foundation)

- Initialized git repository on `main` with `docs/BUILD_PLAN.md`; created working branch `chore/0-foundation`.
- Installed `just` 1.60.0 and Python 3.13.12 (`uv`).
- Scaffolded `backend/` (Django 6.1.4 + django-ninja 1.8.0, 7 domain app stubs, `config/clock.py`, JSON structured logging + `X-Request-ID`, SQLite `BEGIN IMMEDIATE` + 20 s timeout without WAL, `TESTKIT_ENABLED` token guard, `GET /api/health`, SPA fallback, `export_openapi` command).
- Scaffolded `frontend/` (React 19 + TypeScript 5.9 + Vite 7 + Tailwind v4 + TanStack Query + React Router + Vitest + ESLint) with a minimal SPA shell calling `/api/health`.
- Created `AGENTS.md`, `CLAUDE.md`, `CODEOWNERS`, `justfile`, `scripts/dev.py`, `scripts/secret_scan.py`, `deploy/compose.yaml`, `deploy/pythonanywhere.md`, `.github/workflows/ci.yml`, `.github/workflows/protected-files.yml`, and `docs/*`.
- Verified `just check` (Ruff, mypy strict, 14 pytest tests, OpenAPI drift check, ESLint, `tsc --noEmit`, 2 Vitest tests, secret scan) and `just build-frontend` all green on **both SQLite and local PostgreSQL 18** (`GET /api/health` returned `db_engine: "postgresql"`).
- Committed Phase 0 foundation on branch `chore/0-foundation` and stopped at the Phase 0 gate awaiting owner approval (and GitHub remote creation to verify CI matrix + `protected-files` workflow).

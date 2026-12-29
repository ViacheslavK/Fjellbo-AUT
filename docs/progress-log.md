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

## 2026-12-29 — Phase 1 (Domain core)

- Merged Phase 0 PR #1 into `main`; created branch `feat/1-domain-core`.
- Added domain models and initial migrations for `accounts` (`UserProfile`, `AccountToken`), `cabins` (`Cabin`, `CabinBlockedNight`), and `bookings` (`Booking`, `BookedNight` with DB unique `(cabin, date)` constraint).
- Implemented pure integer-cent pricing (`apps/bookings/services/pricing.py`) and refund (`apps/bookings/services/refunds.py`) services with zero DB/clock dependencies.
- Implemented booking state machine, lazy expiry, `manage.py tick`, hold creation, and locked-price option updates (`apps/bookings/services/state_machine.py`, `holds.py`).
- Added unit, boundary, state-machine, and multi-threaded concurrent PostgreSQL hold tests (`test_pricing.py`, `test_refunds.py`, `test_state_machine.py`, `test_holds.py`); achieved 100% statement and 100% branch coverage on pricing and refunds.
- Added `domain-quality` CI job (`mutmut==3.10.0` + 95% branch coverage + 80% mutation score gate).

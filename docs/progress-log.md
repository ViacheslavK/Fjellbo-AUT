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

## 2026-12-29 — Phase 2 (Guest journey)

- Merged Phase 1 PR #2 into `main`; created branch `feat/2-guest-journey`.
- Implemented F8 Accounts & Dev Mailbox (`apps/accounts/services/auth.py`, `api.py`, `CapturedEmail`) with email normalization, password policy, exact 18+ Oslo age check, 24h verification, 5-failure 15m lockout, 30m password reset ending other sessions, favourites, and Q-007 demo-mode 403.
- Implemented Search, availability, ratings, suggestions, and cabin detail APIs (`apps/cabins/services/search.py`, `api.py`).
- Implemented F1 Booking, isolated fake payment card iframe (`/payments/card-frame` + `postMessage`), all 5 test cards, 3-D Secure (`123456`, 3 attempts), `Idempotency-Key` replay/422 mismatch, slow-payment hold-expiry guard, F5 Cancel with `CANCEL` confirmation and tier-change 409, and printable receipt (`apps/payments/`, `apps/bookings/api.py`).
- Implemented deterministic seed dataset (60 cabins, 25 users, 200 bookings, multilingual reviews with RTL/emoji/long words, 6 bundled SVG cabin illustrations) and gated testkit endpoints (`/api/testkit/reset`, all 8 isolated scenarios, `/api/testkit/mailbox`).
- Built responsive (360px–1920px), keyboard-operable frontend SPA for Search, Cabin Detail, Checkout (server-synced 15:00 countdown + iframe + native `<dialog>` 3DS), My Bookings + Booking Detail (native `<dialog>` F5 Cancel), Login/Register/Verify/Reset, and Dev Mailbox.
- Added backend API tests (`test_accounts_api.py`, `test_search_api.py`, `test_booking_payment_cancel_api.py`, `test_testkit_api.py`) and frontend Vitest tests (`SearchPage.test.tsx`, `HoldCountdown.test.tsx`); regenerated `docs/openapi.json`.

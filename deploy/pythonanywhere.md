# PythonAnywhere Deployment Guide

> **Status:** Skeleton created in Phase 0. Full step-by-step instructions, WSGI file, environment variables, static mappings, update procedure, smoke checklist, and disk budget report will be completed in **Phase 4 (Deploy)**.

## Constraints (from `docs/BUILD_PLAN.md` §8)

- Runtime: Python 3.13, single WSGI web worker, no scheduled tasks.
- Database: SQLite with `BEGIN IMMEDIATE` and 20 s busy timeout (**do not enable WAL** on PythonAnywhere NFS).
- Frontend: built externally and uploaded to `frontend/dist/` (do not install Node on PythonAnywhere).
- Disk budget: 512 MiB total (target < 250 MiB after deployment; uploads capped at 50 MiB).
- Testkit: **off** by default (`TESTKIT_ENABLED=false`); public registration disabled, demo accounts with generated passwords.
- Reminder: renew the free PythonAnywhere web app monthly.

set dotenv-load := true
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

default:
    @just --list

# Install backend (Python 3.13 via uv) and frontend (npm) dependencies, then migrate
setup: _setup-backend _setup-frontend

[working-directory: 'backend']
_setup-backend:
    uv sync --python 3.13
    uv run python manage.py migrate

[working-directory: 'frontend']
_setup-frontend:
    npm ci

# Run backend and Vite dev server together (one-command local start)
dev:
    uv run --project backend python scripts/dev.py

# Build production SPA bundle into frontend/dist/
[working-directory: 'frontend']
build-frontend:
    npm run build

# Run backend and frontend unit/API test suites
test: _test-backend _test-frontend

[working-directory: 'backend']
_test-backend:
    uv run pytest

[working-directory: 'frontend']
_test-frontend:
    npm test

# Regenerate docs/openapi.json from the live Django Ninja schema
[working-directory: 'backend']
openapi-export:
    uv run python manage.py export_openapi

# Run the repository secret scan
secret-scan:
    uv run --project backend python scripts/secret_scan.py

[working-directory: 'backend']
_check-backend:
    uv run ruff check .
    uv run mypy .
    uv run pytest
    uv run python manage.py export_openapi --check

[working-directory: 'frontend']
_check-frontend:
    npm run lint
    npm run typecheck
    npm test

# Run all checks (identical locally and in CI)
check: _check-backend _check-frontend secret-scan

# Reset and re-migrate the configured database
[working-directory: 'backend']
reset-db:
    uv run python manage.py flush --no-input
    uv run python manage.py migrate

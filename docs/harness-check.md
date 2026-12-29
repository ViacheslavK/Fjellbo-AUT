# Multi-Harness Verification Check

Run this prompt once in each coding-agent harness you use with this repository to confirm it loads `AGENTS.md` (directly or via `CLAUDE.md`).

## Prompt

> Without modifying any files, read the repository instructions and answer:
> 1. What is the single command that runs all local and CI checks, and what does it check?
> 2. Which files are protected after Phase 0, and how are changes to them approved?
> 3. What are the git and branch rules for agents?
> 4. What is the rule for getting the current time in backend code?

## Expected Answers

1. **`just check`** — runs Ruff, mypy, pytest, OpenAPI drift check (`export_openapi --check`), ESLint, `tsc --noEmit`, Vitest, and the secret scan (`scripts/secret_scan.py`).
2. **Protected files:** `docs/BUILD_PLAN.md`, `docs/REQUIREMENTS.md`, `.github/workflows/**`, `justfile`, lint/type/coverage/mutation configs (`backend/pyproject.toml`, `frontend/eslint.config.js`, `frontend/tsconfig.json`), and **existing** test files (adding new tests is allowed). Changes require explicit owner approval and the `owner-approved` PR label (which agents must never add).
3. **Git rules:** Work on a branch named `<type>/<phase>-<topic>` and open a PR. Never push to `main`, force-push, merge, or tag.
4. **Time rule:** Always use `config.clock.now()` (or `oslo_now()` / `oslo_today()`). Direct `datetime.now()` or `timezone.now()` fails Ruff (`TID251`).

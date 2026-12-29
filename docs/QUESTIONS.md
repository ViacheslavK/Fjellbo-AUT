# Open & Resolved Questions

## Resolved (Phase 0)

| ID | Requirement | Question | Decision |
|---|---|---|---|
| Q-001 | BR-ACC-03 | Is age ≥ 18 on registration day measured in `Europe/Oslo` date? | **Yes** (`Europe/Oslo`, consistent with BR-BKG-02/11). |
| Q-002 | BR-HST-05 | When editing title/description/photos of a `PUBLISHED` cabin sends it to `IN_REVIEW`, does it disappear from search or stay searchable with the previous version? | **Remain searchable** with the previous published version while the edit is in review. |
| Q-003 | BR-CHG-02 | If a date change lowers `A1` below the original promo's minimum threshold, does the promo stay or drop? | **Promo drops.** |
| Q-004 | Stack | If `django-ninja` conflicts with Django 6.1, may we step down? | **Yes**, though Django 6.1.4 + `django-ninja` 1.8.0 resolved and passed cleanly in Phase 0. |
| Q-005 | BR-CHG-03 / BR-CAN-03 | After a booking's dates are changed, how does the 24-hour cancellation grace period behave? | **Resets** to 24 hours from date-change approval (still requiring ≥ 7 days before the new check-in). |
| Q-006 | BR-PRC-03 | If a new user creates two concurrent `HOLD`s with `WELCOME10` and confirms the first, what happens to the second? | **Re-validate at confirmation**: reject with HTTP 409 (`promo_no_longer_eligible`). |
| Q-007 | Section 8 | When `TESTKIT_ENABLED=false` (PythonAnywhere demo mode) and public registration is disabled, what HTTP status should `POST /api/auth/register` return? | **HTTP 403** with `{code: "registration_disabled", ...}` and a clear notice on the register page linking to demo login. |
| Q-008 | Phase 1 Gate | Mutation testing tool on Windows (`mutmut` uses `os.fork()`). | **Run `mutmut` in GitHub Actions Linux CI** (and enforce ≥ 80% score on pricing & refunds). |

## Open Questions

| ID | Requirement | Question | Proposed Answer |
|---|---|---|---|
| — | — | None currently open. | — |

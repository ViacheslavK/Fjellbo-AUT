# Open & Resolved Questions

## Resolved (Phase 0)

| ID | Requirement | Question | Decision |
|---|---|---|---|
| Q-001 | BR-ACC-03 | Is age ≥ 18 on registration day measured in `Europe/Oslo` date? | **Yes** (`Europe/Oslo`, consistent with BR-BKG-02/11). |
| Q-002 | BR-HST-05 | When editing title/description/photos of a `PUBLISHED` cabin sends it to `IN_REVIEW`, does it disappear from search or stay searchable with the previous version? | **Remain searchable** with the previous published version while the edit is in review. |
| Q-003 | BR-CHG-02 | If a date change lowers `A1` below the original promo's minimum threshold, does the promo stay or drop? | **Promo drops.** |
| Q-004 | Stack | If `django-ninja` conflicts with Django 6.1, may we step down? | **Yes**, though Django 6.1.4 + `django-ninja` 1.8.0 resolved and passed cleanly in Phase 0. |

## Open Questions

| ID | Requirement | Question | Proposed Answer |
|---|---|---|---|
| Q-005 | BR-CHG-03 / BR-CAN-03 | Owner answered "No" to anchoring the 24-hour cancellation grace period to the original confirmation timestamp after a date change. Does "No" mean: (A) the 24-hour grace period **resets** upon date-change approval, or (B) the grace period **no longer applies** once a booking has been date-changed? | **(A) Resets** to 24 hours from date-change confirmation (still requiring ≥ 7 days before the new check-in). Confirm before Phase 5. |
| Q-006 | BR-PRC-03 | If a first-time user creates two concurrent `HOLD`s with `WELCOME10` and confirms the first one, should confirming the second one reject `WELCOME10` (re-checking first-booking eligibility at confirmation/capture time)? | **Yes**, re-validate `WELCOME10` eligibility at confirmation and return HTTP 409 / updated total if no longer eligible. Confirm before Phase 1. |
| Q-007 | Section 8 | When `TESTKIT_ENABLED=false` (PythonAnywhere demo mode) and public registration is disabled, what HTTP status should `POST /api/auth/register` return? | **HTTP 403** with `{code: "registration_disabled", ...}` and a clear notice on the register page linking to demo login. Confirm before Phase 2. |
| Q-008 | Phase 1 Gate | Mutation testing tool on Windows (`mutmut` uses `os.fork()` which is Unix-only). Run `mutmut` in Linux CI only, or use a cross-platform tool like `cosmic-ray`? | Deferred by owner — ask when starting Phase 1. |

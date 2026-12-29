# Changelog

Requirement and architecture changes approved by the owner are recorded here.

## 2026-12-29 — Phase 0 (Foundation)

- Initialized repository, canonical `AGENTS.md`, `CLAUDE.md`, `docs/REQUIREMENTS.md`, `docs/adr/0001-stack.md`, `justfile`, and CI workflows.
- Recorded owner clarifications in `docs/REQUIREMENTS.md` and `docs/QUESTIONS.md`:
  - `BR-ACC-03`: Age 18 check uses `Europe/Oslo` date.
  - `BR-HST-05`: Published cabins remain searchable with their published version while an edit to title/description/photos is `IN_REVIEW`.
  - `BR-CHG-02`: Original promo drops if date-change recalculation lowers `A1` below the promo minimum.

## 2026-12-29 — Phase 1 (Domain core)

- Recorded owner decisions in `docs/QUESTIONS.md`:
  - `Q-005` (`BR-CHG-03` / `BR-CAN-03`): 24-hour cancellation grace period resets on date-change approval (still requiring ≥ 7 days before new check-in).
  - `Q-006` (`BR-PRC-03`): Re-validate `WELCOME10` eligibility at booking confirmation (HTTP 409 if another booking was already confirmed).
  - `Q-008`: Run `mutmut==3.10.0` in Linux GitHub Actions CI (`domain-quality` job) enforcing ≥ 95% branch coverage and ≥ 80% mutation score on pricing and refunds.

# Fjellbo Requirements

> Authoritative source of truth for business rules, copied from `docs/BUILD_PLAN.md` §5 in Phase 0.
> Requirement IDs are stable. Any rule change requires owner approval and an entry in `docs/CHANGELOG.md`.

## Accounts

- **BR-ACC-01** Email is unique, case-insensitive, trimmed.
- **BR-ACC-02** Password is 10–64 characters with at least one letter and one digit.
- **BR-ACC-03** Users must be at least 18 on the day of registration (measured by the `Europe/Oslo` date). Someone turning 18 that day is accepted.
- **BR-ACC-04** An unverified user can browse and save favourites but cannot book or host. Verification links last 24 hours and work once.
- **BR-ACC-05** Five consecutive failed logins lock the account for 15 minutes. The fifth failure triggers the lock. A successful login resets the counter.
- **BR-ACC-06** Password reset always shows the same message whether or not the email exists. Reset links last 30 minutes and work once. A reset ends all other sessions.

## Search and availability

- **BR-SRC-01** Filters: destination text, dates, guests, price range, cabin type, amenities (all must match), instant book, pets allowed. Filters live in the URL and survive reload and back.
- **BR-SRC-02** Sorting: recommended, price ascending, price descending, rating. Ties break by cabin ID ascending.
- **BR-SRC-03** With dates selected, only cabins free for **every** night are shown, with the total stay price.
- **BR-SRC-04** Results load 12 at a time with infinite scroll and a result count. An empty result offers "clear filters".
- **BR-SRC-05** Checkout day is not a booked night: one guest may arrive the day another leaves.

## Booking

- **BR-BKG-01** Stay length is 2–21 nights. A host may set a higher minimum of up to 7.
- **BR-BKG-02** Check-in is from tomorrow to 365 days ahead, inclusive, by the Europe/Oslo date.
- **BR-BKG-03** Counted guests (age 2+) are 1 to cabin capacity (1–12). Up to 2 infants (under 2) are free and not counted. At least one guest must be an adult.
- **BR-BKG-04** Up to 2 pets, only if the cabin allows pets.
- **BR-BKG-05** Continuing to guest details creates a **15-minute hold** that blocks the nights. The UI shows a countdown. At exactly 15:00 the hold is expired.
- **BR-BKG-06** A guest can have at most 3 active holds and requests in total.
- **BR-BKG-07** If two users try to hold overlapping nights, exactly one succeeds. The other gets HTTP 409 and a message offering to pick other dates.
- **BR-BKG-08** Hosts cannot book their own cabins.
- **BR-BKG-09** Leaving checkout and returning within the hold restores all entered data, except payment data.

Booking states:

| From | Event | To |
|---|---|---|
| — | guest details opened | `HOLD` |
| `HOLD` | 15 minutes pass, or guest abandons | `EXPIRED` |
| `HOLD` | payment succeeds, instant-book cabin | `CONFIRMED` |
| `HOLD` | payment authorised, request-only cabin | `REQUESTED` |
| `REQUESTED` | host approves | `CONFIRMED` (payment captured) |
| `REQUESTED` | host declines | `DECLINED` (authorisation released) |
| `REQUESTED` | 24 hours pass, or check-in time arrives first | `EXPIRED` (authorisation released) |
| `REQUESTED` | guest withdraws | `CANCELLED` (authorisation released) |
| `CONFIRMED` | guest, host or admin cancels before check-in time | `CANCELLED` |
| `CONFIRMED` | checkout time passes | `COMPLETED` |

- **BR-BKG-10** Any other transition returns HTTP 409 and changes nothing. `HOLD`, `REQUESTED`, `CONFIRMED` and `COMPLETED` block nights; the rest do not.
- **BR-BKG-11** Check-in time is 15:00 and checkout time 11:00, Europe/Oslo.

## Pricing

Computed in this order, in cents:

- **BR-PRC-01** Each night starts from the cabin's base price (€20.00–€2,000.00). Friday and Saturday nights add 20%. Nights from 15 June to 15 August inclusive add 30%. Surcharges **add up** (a peak Saturday is +50%). Round each night half-up.
- **BR-PRC-02** Length discount on the sum of nights: 7–13 nights 10%, 14 or more 15%.
- **BR-PRC-03** One promo code per booking, applied to accommodation **after** the length discount (`A1`). `WELCOME10`: 10% off, first booking only (no earlier `CONFIRMED` or `COMPLETED` booking), `A1` at least €200.00. `FJELL50`: €50.00 off, `A1` at least €300.00. Codes are case-insensitive and trimmed.
- **BR-PRC-04** Extras: sauna €25.00 per stay; firewood €12.00 per bundle, 0–10; breakfast €14.00 per counted guest per night; pet €30.00 per pet per stay.
- **BR-PRC-05** The cabin's cleaning fee (€0.00–€300.00) is charged once.
- **BR-PRC-06** Service fee is 8% of (accommodation after all discounts + cleaning + extras), rounded half-up.
- **BR-PRC-07** Price is locked when the hold is created. Later changes by the host do not affect it. Changing extras or promo during the hold recalculates from the locked base price.

Worked examples (cleaning fee is €60.00 in all four):

| | Input | Nights sum | Length disc. | Promo | Extras | Service fee | **Total** |
|---|---|---|---|---|---|---|---|
| E1 | base €120.00, Mon 2027-03-01, 3 nights | 360.00 | 0 | – | 0 | 33.60 | **453.60** |
| E2 | base €120.00, Thu 2027-03-04, 7 nights, `WELCOME10` | 888.00 | 88.80 | 79.92 | 0 | 62.34 | **841.62** |
| E3 | base €99.95, Sun 2027-06-13, 4 nights, 3 guests, breakfast | 459.78 | 0 | – | 168.00 | 55.02 | **742.80** |
| E4 | base €150.00, Sat 2027-08-14, 14 nights, `FJELL50`, sauna, 3 firewood | 2310.00 | 346.50 | 50.00 | 61.00 | 162.76 | **2197.26** |

## Payment (built-in fake provider)

- **BR-PAY-01** The card form is a separate page in an **iframe** that returns a token by `postMessage`. Card numbers never reach the booking API, the database or logs. Only the fictional cards below are accepted, and the form says "Test payments only".
- **BR-PAY-02** `4000 0000 0000 0001` succeeds; `…0002` is declined; `…0003` has insufficient funds; `…0004` needs 3-D Secure (code `123456`, three attempts, then declined); `…0005` responds after 8 seconds, then succeeds.
- **BR-PAY-03** A failed payment keeps the hold and allows another attempt until it expires.
- **BR-PAY-04** Payment requests need an `Idempotency-Key`. Same key and body returns the original result; same key with a different body returns HTTP 422.
- **BR-PAY-05** If the hold expires while a payment is processing, nothing is charged and the user is told.

## Cancellation and refunds

Time is measured to check-in time (BR-BKG-11).

- **BR-CAN-01** Guest cancels at least 14 days (336 h) before: 100% of accommodation and extras. At least 7 days (168 h) but less than 14: 50%, rounded half-up. Less than 7 days: 0%.
- **BR-CAN-02** Cleaning fee is always refunded in full. Service fee is not refunded.
- **BR-CAN-03** Grace period: cancelling within 24 hours of confirmation, at least 7 days before check-in, refunds everything including the service fee.
- **BR-CAN-04** Host or admin cancellation refunds everything.
- **BR-CAN-05** The guest sees the exact refund before confirming and must type `CANCEL`. If the refund tier changes while the dialog is open, submission is refused and the new amount is shown.

50% refunds for the examples, no grace: E1 €240.00, E2 €419.64, E3 €373.89, E4 €1,047.25.

## Date changes

- **BR-CHG-01** Only `CONFIRMED` bookings, at least 7 days before check-in, with one open change request at a time.
- **BR-CHG-02** New dates are re-priced from the locked base price and original promo. The length discount is recalculated. If the recalculated `A1` drops below the promo's minimum threshold, the promo drops off. New dates are blocked while the request is open; old ones stay blocked.
- **BR-CHG-03** A higher price must be paid within 24 hours of host approval, or the change lapses and the original booking stands. A lower price is refunded.

## Hosting

- **BR-HST-01** Wizard steps: basics, location, amenities, photos, pricing and rules, preview. Autosave runs 1 second after the last edit and shows its status. A draft resumes on the last step.
- **BR-HST-02** Title 10–80 characters. Description 50–2,000 characters, with bold, italic and lists. HTML is sanitised on the server.
- **BR-HST-03** 3–10 photos, JPEG/PNG/WebP, up to 2 MB each, checked by content rather than extension. Reorder by mouse **and** keyboard. The first is the cover.
- **BR-HST-04** Cabin states: `DRAFT → IN_REVIEW → PUBLISHED` or `REJECTED → IN_REVIEW`; `PUBLISHED ↔ PAUSED`. Rejection needs a reason of 20–500 characters.
- **BR-HST-05** Editing title, description or photos of a published cabin sends the edit to review while the previously published version remains searchable until re-approved. Price edits do not trigger review.
- **BR-HST-06** The host calendar supports range selection to block or unblock nights. Booked nights cannot be blocked.

## Messages, disputes, reviews

- **BR-MSG-01** Each booking from `REQUESTED` onwards has a guest–host conversation. New messages appear within 5 seconds without reload. Messages are 1–1,000 characters.
- **BR-DSP-01** A dispute can be opened from check-in time until 72 hours after checkout, once per booking. It accepts one attachment (image or PDF, 2 MB).
- **BR-DSP-02** Admin decides full, partial (€0.01 up to the amount paid and not yet refunded) or no refund, with a mandatory note.
- **BR-REV-01** Each side may review within 14 days of completion: 1–5 stars and 20–1,000 characters. Reviews are published when both exist or the window closes. They cannot be edited.
- **BR-REV-02** A cabin's rating is the mean of published guest reviews to one decimal, half-up. With none, show "New".

## Admin console (custom UI, not Django admin)

- **BR-ADM-01** Tables of users, cabins, bookings and disputes with server-side sort, filter, pagination (25/50/100), column visibility and saved views.
- **BR-ADM-02** Bulk approve cabins with a per-row result: some may fail while others succeed.
- **BR-ADM-03** CSV export respects active filters. Values starting with `=`, `+`, `-` or `@` are escaped.
- **BR-ADM-04** Every admin action is written to an append-only audit log.
- **BR-ADM-05** Dashboard shows bookings per week, occupancy and revenue, each with a table alternative.

## Access and UI

- **BR-SEC-01** Users can reach only their own bookings, messages, drafts, disputes and files. Other people's objects return **404**, not 403. Admin API calls by non-admins return 403.
- **BR-SEC-02** User-generated text is rendered as text or sanitised HTML everywhere, including the admin console and CSV.
- **BR-UI-01** Works from 360 px to 1920 px. Navigation and filters change to drawers on small screens.
- **BR-UI-02** WCAG 2.2 AA target: keyboard operable, visible focus, labels, announced errors, focus returned after dialogs.
- **BR-UI-03** Light and dark theme, remembered per user.
- **BR-UI-04** Every data view has loading, empty, error-with-retry and success states.
- **BR-UI-05** English and Norwegian Bokmål. Dates and money follow the locale. Currency is always EUR.
- **BR-UI-06** Form errors appear next to fields and in a linked summary. Server errors map to the same fields.

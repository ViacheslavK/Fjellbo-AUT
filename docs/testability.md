# Testability & Selector Policy

## Selector Policy

1. Prefer semantic HTML, ARIA roles, accessible names (`getByRole`, `getByLabel`, `getByText`).
2. Add `data-testid` **only** where no stable role or accessible name exists.
3. Every `data-testid` added to the frontend must be listed in the table below with its justification.

## `data-testid` Registry

| `data-testid` | Component / Screen | Reason |
|---|---|---|
| *(none yet)* | — | Phase 0 shell uses semantic roles (`status`, `alert`, `button`, `heading`) only. |

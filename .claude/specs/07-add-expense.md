# Spec: Add Expense

## Overview
A signed-in user can see their spending on the profile page, but the only
expenses in the app are the seeded samples, so a new account stays empty. This
step replaces the `/expenses/add` stub with a form that records an amount,
category, date and optional description for the signed-in user. It is the first
step that lets users write their own expense data, and Steps 8 and 9 (edit and
delete) build on it.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 2: Registration
- Step 3: Login / Logout (`session["user_id"]`)
- Step 4: Profile page design
- Step 5: Backend routes for profile page (`database/queries.py`)
- Step 6: Date filter for profile page (`expenses.date` filtered as `YYYY-MM-DD`)

## Routes
No new URLs. The existing stub is implemented:
- `GET /expenses/add` — show the empty form, with the date set to today —
  logged-in only
- `POST /expenses/add` — validate and save the expense, then redirect to
  `/profile?added=1` — logged-in only

Form fields:

| Field | Required | Rule |
|---|---|---|
| `amount` | yes | a finite number that is greater than 0 after rounding to 2 decimals, and at most 1,000,000,000 |
| `category` | yes | one of Food, Transport, Bills, Health, Entertainment, Shopping, Other |
| `date` | yes | a valid `YYYY-MM-DD` date, not after today |
| `description` | no | trimmed, at most 200 characters; blank is stored as `NULL` |

## Database changes
No database changes. The `expenses` table in `database/db.py` already has every
column needed (`user_id`, `amount`, `category`, `date`, `description`).

## Templates
- **Create:** `templates/add_expense.html` — the form, with a label for each
  field, an error message area, a submit button and a link back to the profile
- **Modify:**
  - `templates/base.html` — "Add expense" nav link for signed-in users, marked
    active on this page in the same way as "Analytics"
  - `templates/profile.html` — show "Expense added." when `added` is in the
    query string

## Files to change
- `app.py` — replace the stub with the `GET` and `POST` handling
- `database/db.py` — add `create_expense(user_id, amount, category, spent_on, description)`
  and the list of allowed categories
- `templates/base.html` — nav link
- `templates/profile.html` — success message
- `static/css/profile.css` — success message style
- `static/css/style.css` — fit the signed-in navbar on narrow screens (the
  "Spendly" wordmark is visually hidden there)
- `CLAUDE.md` — mark `/expenses/add` as implemented

## Files to create
- `templates/add_expense.html`
- `static/css/expenses.css`
- `tests/test_add_expense.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (auth is unchanged in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles and no JavaScript
- The insert goes in `database/db.py`; `database/queries.py` stays read-only
- Take `user_id` from the session only, never from the form
- Signed-out visitors are redirected to `/login` for both `GET` and `POST`
- If the session's user no longer exists, clear the session and redirect to
  `/login`, as `/profile` does
- Check every rule on the server; HTML input attributes are only a convenience
- Reject `nan` and `inf` amounts, which `float()` accepts
- Store the date as the `.isoformat()` result, never the raw string
- On a validation error, re-render the form with a message and the submitted
  values, return status 400 and save nothing. Never return a 500
- Redirect after a successful `POST`, so a page refresh does not save twice
- Use `url_for()` for the form action and every link
- Reuse the existing `.form-group`, `.form-input`, `.btn-submit` and error styles
- Do not implement the edit or delete stubs

## Definition of done
- [ ] Signed out, visiting `/expenses/add` redirects to `/login`
- [ ] Signed in, the page shows the form with today's date filled in
- [ ] Submitting a valid expense lands on the profile page with "Expense added."
- [ ] The new expense appears in the transaction list, and the total, count and
      category breakdown include it
- [ ] Refreshing the profile page afterwards does not add it again
- [ ] An expense with no description shows "—" in the list
- [ ] A blank, zero, negative or non-numeric amount shows a message and saves
      nothing
- [ ] An unknown category, an invalid date or a future date shows a message and
      saves nothing
- [ ] After an error, the submitted values are still in the form
- [ ] An expense added by one user does not appear for another
- [ ] The "Add expense" nav link shows only when signed in
- [ ] The form is usable at a narrow (mobile) window width
- [ ] `pytest` passes

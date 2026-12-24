# Spec: Date Filter for Profile Page

## Overview
The profile page shows totals, recent transactions and a category breakdown for
all of a user's expenses at once. This step adds a date filter so a signed-in
user can see their spending for a chosen period, using quick presets ("This
month", "Last 3 months", "All time") or a custom From and To date. It builds on
the live queries added in Step 5 and changes only what the page reads, not what
is stored.

## Depends on
- Step 1: Database setup (`expenses.date` stored as `YYYY-MM-DD`)
- Step 2: Registration
- Step 3: Login / Logout (`session["user_id"]`)
- Step 4: Profile page design
- Step 5: Backend routes for profile page (`database/queries.py`)

## Routes
No new routes. One existing route changes:
- `GET /profile?from=YYYY-MM-DD&to=YYYY-MM-DD` — show the profile page for the
  chosen period — logged-in only

Both parameters are optional:

| Parameters | Period shown |
|---|---|
| neither, or both blank | all time (same as today) |
| `from` only | that date onwards |
| `to` only | up to and including that date |
| both | the range, including both ends |

## Database changes
No database changes. `expenses.date` is `TEXT` in ISO format, so string
comparison orders dates correctly.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a filter bar between the account card and the summary stats:
    - three preset links: "This month", "Last 3 months", "All time"
    - a `method="get"` form with "From" and "To" `<input type="date">` fields,
      each with a `<label>`, and an "Apply" button
  - Keep the applied dates filled in the inputs
  - Mark the active preset with a CSS class and `aria-current="true"`
  - Show the validation message when the dates are invalid
  - Show an empty-state message in both the transactions and category sections
    when there is nothing to list
  - Head the transaction list "Recent transactions" when unfiltered and
    "Transactions" when filtered

## Files to change
- `app.py` — read and validate `from` and `to`, build the preset ranges, pass
  the range to the query helpers
- `database/queries.py` — add optional `date_from` and `date_to` arguments to
  `get_summary_stats`, `get_recent_transactions` and `get_category_breakdown`
- `templates/profile.html` — filter bar and empty states
- `static/css/profile.css` — filter bar styles, including narrow screens
- `CLAUDE.md` — note the date filter on the `GET /profile` row

## Files to create
- `tests/test_date_filter.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only, including the date bounds
- Passwords hashed with werkzeug (auth is unchanged in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles
- No JavaScript: presets are links and the custom range is a plain GET form
- All DB logic stays in `database/queries.py`
- Use `url_for()` for the form action and preset links
- The filter applies to summary stats, the transaction list and the category
  breakdown. The account card never changes
- The new query arguments default to `None`, so existing calls and tests behave
  as before
- Unfiltered, the list stays limited to the 10 newest expenses. With either
  date set, it shows every expense in the period, so the rows match the stats
- Presets are computed from today's date and end today:
  - "This month": the 1st of the current month to today
  - "Last 3 months": the 1st of the month two months back to today, correct
    across a year boundary
  - "All time": `/profile` with no parameters
- Parse dates with `date.fromisoformat` and pass the `.isoformat()` result to
  the queries, never the raw string
- If a date is invalid, or `from` is after `to`, show a message, show all-time
  data and return status 400. Never return a 500
- Signed-out visitors are still redirected to `/login`
- Do not implement any stub route

## Definition of done
- [ ] `/profile` with no parameters shows the same figures as before
- [ ] "This month" shows only expenses dated from the 1st of this month to today
- [ ] "Last 3 months" includes the two previous months and nothing older
- [ ] "All time" clears the filter
- [ ] Setting From and To to the date of one seed expense shows only that day's
      expenses, and the total, count, top category and breakdown match them
- [ ] Setting only From, or only To, filters from that side
- [ ] A range with no expenses shows ₹0.00, 0 transactions, "—" as top category
      and both empty-state messages
- [ ] A From date after the To date shows a message, not an error page
- [ ] Editing the URL to `?from=abc` shows a message, not an error page
- [ ] The applied dates stay in the inputs after the page reloads
- [ ] A filtered period with more than 10 expenses lists all of them
- [ ] The filter bar is usable at a narrow (mobile) window width
- [ ] `pytest` passes

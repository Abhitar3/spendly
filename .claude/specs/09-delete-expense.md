# Spec: Delete Expense

## Overview
Step 9 lets a logged-in user permanently delete one of their own expenses,
completing add, edit and delete for expenses. It replaces the stub at
`/expenses/<id>/delete`. Because deletion cannot be undone, the GET request only
shows a confirmation page with the expense's details, and the row is removed
only when that page's form is submitted with POST. A link, prefetch or crawler
can therefore never delete data, and no JavaScript is needed.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 3: Login / Logout (`session["user_id"]`)
- Step 5: Profile page renders transactions (the Delete link lives there)
- Step 7: Add Expense (`expenses.css` and the form page layout)
- Step 8: Edit Expense (`get_expense_by_id`, the Actions column and the
  ownership pattern this step follows)

## Routes
- `GET /expenses/<int:id>/delete` — show a confirmation page for the expense;
  changes nothing — logged-in only
- `POST /expenses/<int:id>/delete` — delete the expense and redirect to
  `/profile?deleted=1` — logged-in only

Both replace the existing GET-only stub; the path is not new.

## Database changes
No database changes. `expenses` already has `id` and `user_id`, and no other
table references it.

## Templates
- **Create:** `templates/delete_expense.html`
  - Extends `base.html` and loads `css/expenses.css`
  - Heading and a short warning that deletion cannot be undone
  - Shows the expense's date, category, amount (₹, two decimals with thousands
    separators) and description (`—` if empty)
  - Form with `method="post"` and
    `action="{{ url_for('delete_expense', id=expense.id) }}"`
  - "Delete expense" submit button and a Cancel link to `url_for('profile')`
- **Modify:** `templates/profile.html`
  - Add a "Delete" link beside "Edit" in each row's `.profile-actions` cell,
    built with `url_for('delete_expense', id=item.id)`, with an `aria-label`
    that identifies the expense in the same way as the Edit link
  - Show an "Expense deleted." status message when `deleted` is in
    `request.args`, matching the added and updated messages

## Files to change
- `app.py` — import the new helper; replace the stub with a GET + POST
  `delete_expense` route and remove the now-empty placeholder section comment
- `database/db.py` — add `delete_expense_by_id(expense_id, user_id)`, which
  deletes `WHERE id = ? AND user_id = ?` and returns the number of rows removed
- `templates/profile.html` — Delete link and success message
- `static/css/expenses.css` — styles for the confirmation details and the
  destructive button
- `static/css/profile.css` — spacing between the Edit and Delete links, on
  desktop and mobile layouts
- `CLAUDE.md` — mark both delete routes as implemented in the route table

## Files to create
- `templates/delete_expense.html`
- `tests/test_delete_expense.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` via `get_db()`
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values (use `--danger` and
  `--danger-light` for destructive styling)
- All templates extend `base.html`
- DB logic goes in `database/db.py`, never in the route
- Name the helper `delete_expense_by_id` so it does not collide with the
  `delete_expense` route function
- Only POST may delete; GET must never modify the database
- Unauthenticated GET and POST redirect to `/login`
- Look the expense up with `get_expense_by_id(id, session["user_id"])` and
  `abort(404)` if it returns `None`, for both methods
- `abort(404)` if the delete removes no rows
- The `DELETE` statement must include `user_id = ?` as a second ownership guard
- After deleting, redirect to `url_for("profile", deleted=1)`
- Use `url_for()` for every internal link
- No inline styles and no inline `<script>` or `onclick` confirm dialogs
- Full CSRF protection is out of scope, as for the other forms; rely on the
  existing `SESSION_COOKIE_SAMESITE = "Lax"` setting

## Definition of done
- [ ] Each row in the profile transaction table has Edit and Delete links
- [ ] Clicking Delete shows a confirmation page with that expense's date,
      category, amount and description, and the expense still exists
- [ ] Cancel returns to `/profile` with the expense unchanged
- [ ] Confirming redirects to `/profile`, shows "Expense deleted." and the
      expense is gone from the list
- [ ] Total spent, transaction count, top category and the category breakdown
      reflect the deletion
- [ ] Deleting the only expense leaves the profile page showing its empty states
- [ ] GET or POST while logged out redirects to `/login` and deletes nothing
- [ ] GET or POST for a non-existent id returns 404
- [ ] GET or POST for another user's expense returns 404 and the row remains
- [ ] Submitting the same deletion a second time returns 404
- [ ] The confirmation page is usable on a narrow (mobile) screen
- [ ] `pytest` passes, including `tests/test_delete_expense.py`

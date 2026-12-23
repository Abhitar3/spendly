# Spec: Registration

## Overview
Visitors can already open the registration page, but submitting the form fails
because `/register` only accepts `GET`. This step makes the form work: it
validates the input, stores a new user with a hashed password, and sends the
user to the sign-in page with a confirmation message. It builds on the `users`
table from Step 1 and provides the accounts that login (Step 3) will
authenticate. Registration does not sign the user in.

## Depends on
- Step 1: Database setup (`users` table, `get_db()`, `init_db()`)

## Routes
No new paths. One existing route changes:
- `GET /register` — show the registration form — public (unchanged)
- `POST /register` — validate the form and create the account — public (new method)

`GET /login` also gains a success message when reached as
`/login?registered=1`. `POST /login` stays unimplemented (Step 3).

## Database changes
No database changes. `users` already has `name`, `email` (unique),
`password_hash` and `created_at`.

One new helper in `database/db.py`:
- `create_user(name, email, password)` — hashes the password, inserts the row
  and returns the new id. Returns `None` if the email is already registered
  (catch `sqlite3.IntegrityError`). Closes its connection.

## Templates
- **Create:** none
- **Modify:**
  - `templates/register.html` — replace the hardcoded `action="/register"` with
    `url_for('register')`; refill `name` and `email` after an error (never the
    password); add `minlength="8"` to the password field
  - `templates/login.html` — show "Account created. Please sign in." when
    `registered` is in the query string

## Files to change
- `app.py`
- `database/db.py`
- `templates/register.html`
- `templates/login.html`
- `static/css/style.css` — add an `.auth-success` class

## Files to create
None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- All DB logic stays in `database/db.py`, never in the route
- Use `url_for()` for every internal link and form action
- Validate on the server, not only in the browser:
  - `name`: strip whitespace; required
  - `email`: strip whitespace and lowercase; required; must contain `@`
  - `password`: at least 8 characters; do not strip
- Read fields with `request.form.get(..., "")` so a missing field shows an
  error instead of crashing
- On a validation error or duplicate email, re-render `register.html` with a
  message in `error` and status 400
- On success, redirect to `url_for('login', registered=1)`
- Do not add sessions, `flash()` or a secret key (Step 3)
- Do not implement any stub route

## Definition of done
- [ ] `GET /register` shows the form as before
- [ ] Submitting a valid form lands on `/login?registered=1` with the success message
- [ ] The new row is in `users` with a lowercase email and a hashed password
- [ ] Registering `demo@spendly.com` shows an "already registered" error and adds no row
- [ ] Registering `DEMO@spendly.com` is rejected the same way
- [ ] A password under 8 characters is rejected by the server, even with the browser check removed
- [ ] A blank or whitespace-only name is rejected
- [ ] After an error, name and email stay filled in and the password is empty
- [ ] Visiting `/login` directly shows no success message
- [ ] The app starts without errors on port 5001

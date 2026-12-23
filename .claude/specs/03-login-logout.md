# Spec: Login and Logout

## Overview
Visitors can create an account and open the sign-in page, but submitting the
sign-in form fails because `/login` only accepts `GET`, and `/logout` is still a
stub. This step lets a user sign in with email and password, keeps them signed in
with Flask's session, and lets them sign out. It introduces the logged-in state
that the profile page (Step 4) and the expense routes (Steps 7 to 9) build on.

## Depends on
- Step 1: Database setup (`users` table, `get_db()`, `seed_db()`)
- Step 2: Registration (`create_user()`, lowercase emails, the `.auth-success`
  message on `/login`)

## Routes
No new paths. Two existing routes change:
- `GET /login` — show the sign-in form, or redirect to `/` if already signed
  in — public (changed)
- `POST /login` — check the credentials and start a session — public (new method)
- `GET /logout` — clear the session and redirect to `/` — public, harmless when
  signed out (replaces the stub)

## Database changes
No database changes. `users` already has `email` (unique) and `password_hash`.

One new helper in `database/db.py`:
- `verify_user(email, password)` — looks the user up by email and checks the
  password with `check_password_hash`. Returns the user row on success, `None`
  for an unknown email or a wrong password. Closes its connection.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html` — replace the hardcoded `action="/login"` with
    `url_for('login')`; refill `email` after an error (never the password)
  - `templates/base.html` — when `session.user_id` is set, the navbar shows the
    user's name and a "Sign out" link in place of "Sign in" and "Get started"

## Files to change
- `app.py`
- `database/db.py`
- `templates/login.html`
- `templates/base.html`
- `static/css/style.css` — style the signed-in name in the navbar
- `CLAUDE.md` — mark `/logout` as implemented in the route table

## Files to create
None.

## New dependencies
No new dependencies. `session` is part of Flask and `check_password_hash` is part
of werkzeug.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- All DB logic stays in `database/db.py`, never in the route
- Use `url_for()` for every internal link, redirect and form action
- Set `app.secret_key` from the `SECRET_KEY` environment variable, with a
  clearly named development-only fallback
- Strip and lowercase `email`; do not strip `password`
- Read fields with `request.form.get(..., "")` so a missing field shows an
  error instead of crashing
- Do not apply the 8-character rule at login (the demo password is `demo123`)
- On any failure, re-render `login.html` with status 401 and the same message,
  "Invalid email or password.", so it does not reveal which emails exist
- On success, call `session.clear()`, store only `user_id` and `user_name`, and
  redirect to `url_for('landing')` (`/profile` is still a stub)
- Logout calls `session.clear()` and redirects to `url_for('landing')`
- The "Sign out" link must stay visible on narrow screens. `style.css` hides
  `.nav-links a:not(.nav-cta)` on mobile, so give it the `nav-cta` class
- Do not implement any other stub route, and do not add login-required guards

## Definition of done
- [ ] Signing in as `demo@spendly.com` / `demo123` lands on `/` with the name and
      "Sign out" in the navbar
- [ ] Signing in as `DEMO@spendly.com` works the same way
- [ ] A newly registered account can sign in
- [ ] A wrong password and an unknown email show the same error
- [ ] After an error, the email stays filled in and the password is empty
- [ ] The user stays signed in when moving between `/`, `/terms` and `/privacy`
- [ ] Visiting `/login` while signed in redirects to `/`
- [ ] "Sign out" returns to `/` and the navbar shows "Sign in" and "Get started"
- [ ] Visiting `/logout` while signed out redirects to `/` without an error
- [ ] "Sign out" is visible at a narrow (mobile) window width
- [ ] The app starts without errors on port 5001

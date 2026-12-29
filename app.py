import math
import os
from datetime import date

from flask import Flask, abort, redirect, render_template, request, session, url_for

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    delete_expense_by_id,
    init_db,
    seed_db,
    update_expense,
    verify_user,
)
from database.queries import (
    get_category_breakdown,
    get_expense_by_id,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

app = Flask(__name__)
# Set SECRET_KEY in production; the fallback is for local development only
app.secret_key = os.environ.get("SECRET_KEY") or "dev-only-insecure-key"
# Keeps the session cookie off cross-site POSTs; not a full CSRF defence
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Set SESSION_COOKIE_SECURE=1 wherever the app is served over HTTPS
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE") == "1"

with app.app_context():
    init_db()
    # The demo account has a public password: set SEED_DEMO=0 in production
    if os.environ.get("SEED_DEMO", "1") == "1":
        seed_db()


# ------------------------------------------------------------------ #
# Date filter helpers                                                 #
# ------------------------------------------------------------------ #

def _months_back(today, months):
    """Return the 1st of the month that many months before today's month."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(year, month + 1, 1)


def _preset_ranges(today):
    """Return (label, date_from, date_to) for each preset on the profile page."""
    end = today.isoformat()
    return [
        ("This month", today.replace(day=1).isoformat(), end),
        ("Last 3 months", _months_back(today, 2).isoformat(), end),
        ("All time", None, None),
    ]


def _parse_date_range(args):
    """Return (date_from, date_to, error); any error discards both dates."""
    bounds = []
    for key in ("from", "to"):
        value = args.get(key, "").strip()
        try:
            bounds.append(date.fromisoformat(value).isoformat() if value else None)
        except ValueError:
            return None, None, "Enter dates as YYYY-MM-DD."

    date_from, date_to = bounds
    if date_from and date_to and date_from > date_to:
        return None, None, "The From date must be on or before the To date."
    return date_from, date_to, None


# ------------------------------------------------------------------ #
# Expense form helpers                                                #
# ------------------------------------------------------------------ #

MAX_AMOUNT = 1_000_000_000  # keeps totals from overflowing to inf
MAX_DESCRIPTION = 200


def _parse_expense(form):
    """Return (fields, error); fields holds create_expense's keyword arguments."""
    try:
        amount = round(float(form.get("amount", "")), 2)
    except ValueError:
        amount = None
    if amount is None or not math.isfinite(amount) or amount <= 0:
        return None, "Enter an amount greater than 0."
    if amount > MAX_AMOUNT:
        return None, f"Amount must be {MAX_AMOUNT:,} or less."

    category = form.get("category", "")
    if category not in CATEGORIES:
        return None, "Choose a category."

    try:
        spent_on = date.fromisoformat(form.get("date", "").strip())
    except ValueError:
        return None, "Enter a valid date as YYYY-MM-DD."
    if spent_on > date.today():
        return None, "The date cannot be in the future."

    description = form.get("description", "").strip()
    if len(description) > MAX_DESCRIPTION:
        return None, f"Description must be {MAX_DESCRIPTION} characters or fewer."

    fields = {
        "amount": amount,
        "category": category,
        "spent_on": spent_on.isoformat(),
        "description": description or None,
    }
    return fields, None


# ------------------------------------------------------------------ #
# Session helpers                                                     #
# ------------------------------------------------------------------ #

def _current_user():
    """Return the signed-in user, or None, clearing a stale session."""
    user_id = session.get("user_id")
    if not user_id:
        return None

    user = get_user_by_id(user_id)
    if user is None:
        # Stale cookie: clear it, or /login would bounce back to /
        session.clear()
    return user


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name:
        error = "Please enter your name."
    elif "@" not in email:
        error = "Please enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif create_user(name, email, password) is None:
        error = "That email is already registered."
    else:
        return redirect(url_for("login", registered=1))

    return render_template("register.html", error=error, name=name, email=email), 400


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("landing"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = verify_user(email, password)
    if user is None:
        error = "Invalid email or password."
        return render_template("login.html", error=error, email=email), 401

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("landing"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/profile")
def profile():
    user = _current_user()
    if user is None:
        return redirect(url_for("login"))
    user_id = session["user_id"]
    user["initials"] = "".join(part[0] for part in user["name"].split()[:2]).upper()

    date_from, date_to, error = _parse_date_range(request.args)
    is_filtered = bool(date_from or date_to)

    stats = get_summary_stats(user_id, date_from, date_to)

    transactions = get_recent_transactions(
        user_id,
        limit=None if is_filtered else 10,
        date_from=date_from,
        date_to=date_to,
    )

    categories = get_category_breakdown(user_id, date_from, date_to)

    presets = [
        {
            "label": label,
            # "from" is a Python keyword; url_for drops the None values
            "url": url_for("profile", **{"from": start, "to": end}),
            "active": (start, end) == (date_from, date_to),
        }
        for label, start, end in _preset_ranges(date.today())
    ]

    page = render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
        presets=presets,
        date_from=date_from,
        date_to=date_to,
        is_filtered=is_filtered,
        error=error,
    )
    return page, 400 if error else 200


@app.route("/analytics")
def analytics():
    if _current_user() is None:
        return redirect(url_for("login"))

    return render_template("analytics.html")


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if _current_user() is None:
        return redirect(url_for("login"))

    today = date.today().isoformat()
    values, error = {"date": today}, None

    if request.method == "POST":
        fields, error = _parse_expense(request.form)
        if error is None:
            create_expense(session["user_id"], **fields)
            return redirect(url_for("profile", added=1))
        values = request.form

    page = render_template(
        "add_expense.html",
        categories=CATEGORIES,
        max_amount=MAX_AMOUNT,
        max_description=MAX_DESCRIPTION,
        today=today,
        values=values,
        error=error,
    )
    return page, 400 if error else 200


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    if _current_user() is None:
        return redirect(url_for("login"))

    expense = get_expense_by_id(id, session["user_id"])
    if expense is None:
        abort(404)

    values = {**expense, "description": expense["description"] or ""}
    error = None

    if request.method == "POST":
        fields, error = _parse_expense(request.form)
        if error is None:
            if not update_expense(id, session["user_id"], **fields):
                abort(404)
            return redirect(url_for("profile", updated=1))
        values = request.form

    page = render_template(
        "edit_expense.html",
        expense=expense,
        categories=CATEGORIES,
        max_amount=MAX_AMOUNT,
        max_description=MAX_DESCRIPTION,
        today=date.today().isoformat(),
        values=values,
        error=error,
    )
    return page, 400 if error else 200


@app.route("/expenses/<int:id>/delete", methods=["GET", "POST"])
def delete_expense(id):
    if _current_user() is None:
        return redirect(url_for("login"))

    expense = get_expense_by_id(id, session["user_id"])
    if expense is None:
        abort(404)

    # Test for POST, not "not GET": Flask also routes HEAD here
    if request.method == "POST":
        if not delete_expense_by_id(id, session["user_id"]):
            abort(404)
        return redirect(url_for("profile", deleted=1))

    spent_on = date.fromisoformat(expense["date"])
    return render_template(
        "delete_expense.html",
        expense=expense,
        display_date=f"{spent_on.day} {spent_on:%b %Y}",
    )


if __name__ == "__main__":
    app.run(debug=True, port=5001)

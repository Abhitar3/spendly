import os

from flask import Flask, redirect, render_template, request, session, url_for

from database.db import create_user, get_db, init_db, seed_db, verify_user

app = Flask(__name__)
# Set SECRET_KEY in production; the fallback is for local development only
app.secret_key = os.environ.get("SECRET_KEY") or "dev-only-insecure-key"

with app.app_context():
    init_db()
    seed_db()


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
    if not session.get("user_id"):
        return redirect(url_for("login"))

    # Hardcoded sample data until the page is connected to the database
    user = {
        "initials": "DU",
        "name": "Demo User",
        "email": "demo@spendly.com",
        "member_since": "December 2026",
    }
    stats = {"total": 281.89, "count": 8, "top_category": "Bills"}
    transactions = [
        {"date": "23 Dec 2026", "description": "Groceries",
         "category": "Food", "amount": 32.75},
        {"date": "19 Dec 2026", "description": "Gift wrap",
         "category": "Other", "amount": 10.00},
        {"date": "16 Dec 2026", "description": "New shoes",
         "category": "Shopping", "amount": 60.45},
        {"date": "13 Dec 2026", "description": "Movie ticket",
         "category": "Entertainment", "amount": 15.99},
        {"date": "10 Dec 2026", "description": "Pharmacy",
         "category": "Health", "amount": 25.00},
        {"date": "7 Dec 2026", "description": "Electricity bill",
         "category": "Bills", "amount": 85.20},
        {"date": "4 Dec 2026", "description": "Monthly bus pass top-up",
         "category": "Transport", "amount": 40.00},
        {"date": "1 Dec 2026", "description": "Lunch at cafe",
         "category": "Food", "amount": 12.50},
    ]
    categories = [
        {"name": "Bills", "amount": 85.20},
        {"name": "Shopping", "amount": 60.45},
        {"name": "Food", "amount": 45.25},
        {"name": "Transport", "amount": 40.00},
        {"name": "Health", "amount": 25.00},
        {"name": "Entertainment", "amount": 15.99},
        {"name": "Other", "amount": 10.00},
    ]

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
    )


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)

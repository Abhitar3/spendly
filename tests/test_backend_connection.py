"""Tests for Step 5: the profile page reads from the database."""

from datetime import date

import pytest

from database.db import create_user, get_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

CATEGORIES = [
    "Bills",
    "Shopping",
    "Food",
    "Transport",
    "Health",
    "Entertainment",
    "Other",
]


def run_sql(sql, params=()):
    conn = get_db()
    try:
        with conn:
            return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def add_expense(user_id, amount, category="Food", day="2026-03-05", description="x"):
    run_sql(
        "INSERT INTO expenses (user_id, amount, category, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, day, description),
    )


def login(client, email="demo@spendly.com", password="demo123"):
    response = client.post("/login", data={"email": email, "password": password})
    assert response.status_code == 302


def profile_html(client):
    response = client.get("/profile")
    assert response.status_code == 200
    return response.get_data(as_text=True)


@pytest.fixture
def demo_id(app):
    return run_sql("SELECT id FROM users WHERE email = ?", ("demo@spendly.com",))[0][0]


@pytest.fixture
def new_id(app):
    return create_user("Asha Rao", "asha@example.com", "password123")


# ------------------------------------------------------------------ #
# User                                                                #
# ------------------------------------------------------------------ #

def test_user_found(new_id):
    run_sql(
        "UPDATE users SET created_at = ? WHERE id = ?",
        ("2026-01-15 10:00:00", new_id),
    )
    assert get_user_by_id(new_id) == {
        "name": "Asha Rao",
        "email": "asha@example.com",
        "member_since": "January 2026",
    }


def test_user_missing(app):
    assert get_user_by_id(9999) is None


def test_user_signed_out_redirects(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_user_stale_session_is_cleared(client):
    with client.session_transaction() as session:
        session["user_id"] = 9999

    response = client.get("/profile")
    assert response.headers["Location"].endswith("/login")
    assert client.get("/login").status_code == 200


# ------------------------------------------------------------------ #
# Transaction history                                                 #
# ------------------------------------------------------------------ #

def test_transactions_order_and_format(new_id):
    add_expense(new_id, 1, day="2026-03-03", description="older")
    add_expense(new_id, 2, day="2026-03-07", description="first of day")
    add_expense(new_id, 3, day="2026-03-07", description="second of day")

    rows = get_recent_transactions(new_id)

    assert [row["description"] for row in rows] == [
        "second of day",
        "first of day",
        "older",
    ]
    older_id = run_sql(
        "SELECT id FROM expenses WHERE description = ?", ("older",)
    )[0][0]
    assert rows[-1] == {
        "id": older_id,
        "date": "3 Mar 2026",
        "description": "older",
        "category": "Food",
        "amount": 1,
    }


def test_transactions_limit(new_id):
    for day in range(1, 13):
        add_expense(new_id, day, day=date(2026, 3, day).isoformat())

    assert [row["amount"] for row in get_recent_transactions(new_id)] == list(
        range(12, 2, -1)
    )
    assert len(get_recent_transactions(new_id, limit=3)) == 3


@pytest.mark.parametrize("description", [None, ""])
def test_transactions_missing_description(new_id, description):
    add_expense(new_id, 5, description=description)
    assert get_recent_transactions(new_id)[0]["description"] == "—"


def test_transactions_empty(new_id):
    assert get_recent_transactions(new_id) == []


def test_transactions_only_own(new_id, demo_id):
    add_expense(new_id, 5, description="mine")
    assert [row["description"] for row in get_recent_transactions(new_id)] == ["mine"]
    assert len(get_recent_transactions(demo_id)) == 8


# ------------------------------------------------------------------ #
# Summary stats                                                       #
# ------------------------------------------------------------------ #

def test_stats_seeded(demo_id):
    assert get_summary_stats(demo_id) == {
        "total_spent": 281.89,
        "transaction_count": 8,
        "top_category": "Bills",
    }


def test_stats_empty(new_id):
    assert get_summary_stats(new_id) == {
        "total_spent": 0,
        "transaction_count": 0,
        "top_category": "—",
    }


def test_stats_counts_everything_and_only_own(new_id):
    for _ in range(12):
        add_expense(new_id, 10, category="Health")

    stats = get_summary_stats(new_id)

    assert stats["total_spent"] == 120
    assert stats["transaction_count"] == 12
    assert stats["top_category"] == "Health"


# ------------------------------------------------------------------ #
# Category breakdown                                                  #
# ------------------------------------------------------------------ #

def test_categories_seeded(demo_id):
    rows = get_category_breakdown(demo_id)

    assert [row["name"] for row in rows] == CATEGORIES
    assert rows[0]["amount"] == pytest.approx(85.20)
    assert [row["pct"] for row in rows] == [30, 21, 16, 14, 9, 6, 4]
    assert all(isinstance(row["pct"], int) for row in rows)


def test_categories_remainder_goes_to_largest(new_id):
    for category in ("Food", "Bills", "Other"):
        add_expense(new_id, 10, category=category)

    rows = get_category_breakdown(new_id)

    assert [(row["name"], row["pct"]) for row in rows] == [
        ("Bills", 34),
        ("Food", 33),
        ("Other", 33),
    ]


def test_categories_empty(new_id):
    assert get_category_breakdown(new_id) == []


# ------------------------------------------------------------------ #
# Whole page                                                          #
# ------------------------------------------------------------------ #

def test_page_seeded_user(client):
    login(client)
    html = profile_html(client)

    # Assert the card markup: the navbar also shows the user's name
    assert '<h1 class="profile-name">Demo User</h1>' in html
    assert '<p class="profile-meta">demo@spendly.com</p>' in html
    assert "₹281.89" in html
    assert '<span class="profile-stat-value">8</span>' in html
    assert '<span class="profile-stat-value">Bills</span>' in html
    assert "₹85.20 (30%)" in html
    assert html.count('class="profile-description"') == 8
    assert html.count("<progress") == 7


def test_page_newest_first(client, demo_id):
    add_expense(demo_id, 1, day="2000-01-01", description="Oldest entry")
    add_expense(demo_id, 1, day="2999-01-01", description="Newest entry")
    login(client)
    html = profile_html(client)

    assert html.index("Newest entry") < html.index("Oldest entry")


def test_page_new_user(client, new_id):
    login(client, "asha@example.com", "password123")
    html = profile_html(client)

    assert '<h1 class="profile-name">Asha Rao</h1>' in html
    assert ">AR</div>" in html
    assert "₹0.00" in html
    assert '<span class="profile-stat-value">0</span>' in html
    assert '<span class="profile-stat-value">—</span>' in html
    assert "<progress" not in html
    assert "demo@spendly.com" not in html
    assert "Electricity bill" not in html

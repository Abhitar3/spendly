"""Tests for Step 8: editing an expense.

Spec: .claude/specs/08-edit-expense.md
"""

import pytest

from database.db import update_expense
from database.queries import get_expense_by_id
from test_add_expense import (  # noqa: F401  (freeze_today, signed_in: fixtures)
    EMAIL,
    PASSWORD,
    TOMORROW,
    field_value,
    freeze_today,
    parse,
    signed_in,
)
from test_backend_connection import (  # noqa: F401  (demo_id, new_id: fixtures)
    add_expense,
    demo_id,
    login,
    new_id,
    run_sql,
)

CHANGES = {
    "amount": "99.5",
    "category": "Bills",
    "date": "2026-03-11",
    "description": "Internet",
}


def url(expense_id):
    return f"/expenses/{expense_id}/edit"


def row(expense_id):
    found = run_sql(
        "SELECT user_id, amount, category, date, description, created_at "
        "FROM expenses WHERE id = ?",
        (expense_id,),
    )
    return dict(found[0])


def insert(user_id, description="Team lunch"):
    add_expense(user_id, 50, day="2026-03-10", description=description)
    return run_sql("SELECT MAX(id) FROM expenses")[0][0]


@pytest.fixture
def own_id(new_id):
    return insert(new_id)


@pytest.fixture
def foreign_id(demo_id):
    return insert(demo_id, "Not yours")


# ------------------------------------------------------------------ #
# Query helpers                                                       #
# ------------------------------------------------------------------ #

def test_get_own_expense(new_id, own_id):
    assert get_expense_by_id(own_id, new_id) == {
        "id": own_id,
        "amount": 50,
        "category": "Food",
        "date": "2026-03-10",
        "description": "Team lunch",
    }


def test_get_foreign_or_missing_expense(new_id, foreign_id):
    assert get_expense_by_id(foreign_id, new_id) is None
    assert get_expense_by_id(9999, new_id) is None


def test_update_own_expense(new_id, own_id):
    before = row(own_id)

    assert update_expense(own_id, new_id, 99.0, "Bills", "2026-03-11", None) == 1
    assert row(own_id) == {
        **before,
        "amount": 99.0,
        "category": "Bills",
        "date": "2026-03-11",
        "description": None,
    }


def test_update_foreign_expense_changes_nothing(new_id, foreign_id):
    before = row(foreign_id)

    assert update_expense(foreign_id, new_id, 99.0, "Bills", "2026-03-11", None) == 0
    assert row(foreign_id) == before


# ------------------------------------------------------------------ #
# Access                                                              #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("method", ["get", "post"])
def test_signed_out_redirects_to_login(client, own_id, method):
    before = row(own_id)

    response = getattr(client, method)(url(own_id), data=CHANGES)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert row(own_id) == before


@pytest.mark.parametrize("method", ["get", "post"])
def test_foreign_expense_is_404(signed_in, foreign_id, method):
    before = row(foreign_id)

    response = getattr(signed_in, method)(url(foreign_id), data=CHANGES)

    assert response.status_code == 404
    assert row(foreign_id) == before


@pytest.mark.parametrize("expense_id", [9999, 2**63, 10**30])
@pytest.mark.parametrize("method", ["get", "post"])
def test_unknown_expense_is_404(signed_in, expense_id, method):
    response = getattr(signed_in, method)(url(expense_id), data=CHANGES)

    assert response.status_code == 404


# ------------------------------------------------------------------ #
# Form                                                                #
# ------------------------------------------------------------------ #

def test_form_is_prefilled(signed_in, own_id):
    response = signed_in.get(url(own_id))
    page = parse(response.get_data(as_text=True))

    assert response.status_code == 200
    assert field_value(page, "amount") == "50.0"
    assert field_value(page, "category") == "Food"
    assert field_value(page, "date") == "2026-03-10"
    assert field_value(page, "description") == "Team lunch"
    assert f'action="{url(own_id)}"' in response.get_data(as_text=True)


def test_missing_description_prefills_empty(signed_in, new_id):
    expense_id = insert(new_id, description=None)

    page = parse(signed_in.get(url(expense_id)).get_data(as_text=True))

    assert field_value(page, "description") == ""


# ------------------------------------------------------------------ #
# Saving                                                              #
# ------------------------------------------------------------------ #

def test_save_updates_the_row(signed_in, own_id):
    count = run_sql("SELECT COUNT(*) FROM expenses")[0][0]
    before = row(own_id)

    response = signed_in.post(url(own_id), data=CHANGES)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile?updated=1")
    assert row(own_id) == {**before, **CHANGES, "amount": 99.5}
    assert run_sql("SELECT COUNT(*) FROM expenses")[0][0] == count

    html = signed_in.get(response.headers["Location"]).get_data(as_text=True)
    assert "Expense updated." in html
    assert "Internet" in html
    assert "₹99.50" in html


def test_blank_description_is_stored_as_null(signed_in, own_id):
    response = signed_in.post(url(own_id), data={**CHANGES, "description": "  "})

    assert response.status_code == 302
    assert row(own_id)["description"] is None


@pytest.mark.parametrize(
    "field, value",
    [
        ("amount", ""),
        ("amount", "0"),
        ("amount", "abc"),
        ("amount", "nan"),
        ("category", "Travel"),
        ("date", "11/03/2026"),
        ("date", TOMORROW),
        ("description", "x" * 201),
    ],
)
def test_invalid_input_changes_nothing(signed_in, own_id, field, value):
    before = row(own_id)

    response = signed_in.post(url(own_id), data={**CHANGES, field: value})
    html = response.get_data(as_text=True)
    page = parse(html)

    assert response.status_code == 400
    assert 'role="alert"' in html
    assert row(own_id) == before
    # The submitted values stay in the form, not the saved ones
    other = "amount" if field != "amount" else "description"
    assert field_value(page, other) == CHANGES[other]


# ------------------------------------------------------------------ #
# Profile page                                                        #
# ------------------------------------------------------------------ #

def test_each_row_links_to_its_own_expense(client, new_id):
    ids = [insert(new_id), insert(new_id)]
    login(client, EMAIL, PASSWORD)

    html = client.get("/profile").get_data(as_text=True)

    for expense_id in ids:
        assert html.count(f'href="{url(expense_id)}"') == 1
    assert "Expense updated." not in html

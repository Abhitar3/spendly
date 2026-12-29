"""Tests for Step 9: deleting an expense.

Spec: .claude/specs/09-delete-expense.md
"""

import re
from html import unescape

import pytest

import app as app_module
from database.db import delete_expense_by_id
from test_add_expense import (  # noqa: F401  (freeze_today, signed_in: fixtures)
    expense_count,
    freeze_today,
    get_html,
    listed_descriptions,
    parse,
    signed_in,
    stat_values,
)
from test_backend_connection import (  # noqa: F401  (demo_id, new_id: fixtures)
    add_expense,
    demo_id,
    login,
    new_id,
    run_sql,
)

SUCCESS = "Expense deleted."
DELETED_URL = "/profile?deleted=1"
UNKNOWN_IDS = [9999, 2**63, 10**30]


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

def url(expense_id):
    return f"/expenses/{expense_id}/delete"


def insert(user_id, amount=50, category="Food", day="2026-03-10",
           description="Team lunch"):
    add_expense(user_id, amount, category, day, description)
    return run_sql("SELECT MAX(id) FROM expenses")[0][0]


def exists(expense_id):
    query = "SELECT COUNT(*) FROM expenses WHERE id = ?"
    return run_sql(query, (expense_id,))[0][0] == 1


def all_rows():
    """Return every expense, to prove that nothing was changed."""
    return [tuple(row) for row in run_sql("SELECT * FROM expenses ORDER BY id")]


def main_html(html):
    """Return the page content, leaving out the navbar and footer."""
    return re.search(r"<main\b[^>]*>(.*)</main>", html, re.DOTALL).group(1)


def visible_text(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", main_html(html))).split())


def links_to(html, href):
    return [
        link for link in parse(html).links if link["attrs"].get("href") == href
    ]


@pytest.fixture
def own_id(new_id):
    return insert(new_id)


@pytest.fixture
def foreign_id(demo_id):
    return insert(demo_id, description="Not yours")


# ------------------------------------------------------------------ #
# Database helper                                                     #
# ------------------------------------------------------------------ #

def test_helper_removes_only_the_own_row(new_id, own_id):
    insert(new_id, description="Keep me")
    expected = [row for row in all_rows() if row[0] != own_id]

    assert delete_expense_by_id(own_id, new_id) == 1
    assert not exists(own_id), "The expense should be gone"
    assert all_rows() == expected, "Another expense was changed"


def test_helper_foreign_expense_removes_nothing(new_id, foreign_id):
    before = all_rows()

    assert delete_expense_by_id(foreign_id, new_id) == 0
    assert all_rows() == before


def test_helper_missing_id_removes_nothing(new_id, own_id):
    before = all_rows()

    assert delete_expense_by_id(9999, new_id) == 0
    assert all_rows() == before


def test_helper_second_call_removes_nothing(new_id, own_id):
    assert delete_expense_by_id(own_id, new_id) == 1
    before = all_rows()

    assert delete_expense_by_id(own_id, new_id) == 0
    assert all_rows() == before


# ------------------------------------------------------------------ #
# Access                                                              #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("method", ["GET", "POST"])
def test_signed_out_redirects_to_login(client, own_id, method):
    before = all_rows()

    response = client.open(url(own_id), method=method)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert all_rows() == before, "A signed-out request deleted data"


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_signed_out_unknown_id_redirects_to_login(client, method):
    before = expense_count()

    response = client.open(url(9999), method=method)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert expense_count() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_foreign_expense_is_404_and_remains(signed_in, foreign_id, method):
    before = all_rows()

    response = signed_in.open(url(foreign_id), method=method)

    assert response.status_code == 404
    assert "Not yours" not in response.get_data(as_text=True)
    assert exists(foreign_id), "Another user's expense was deleted"
    assert all_rows() == before


@pytest.mark.parametrize("expense_id", UNKNOWN_IDS)
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_unknown_expense_is_404(signed_in, own_id, expense_id, method):
    before = all_rows()

    response = signed_in.open(url(expense_id), method=method)

    assert response.status_code == 404
    assert all_rows() == before


# ------------------------------------------------------------------ #
# Confirmation page                                                   #
# ------------------------------------------------------------------ #

def test_confirmation_shows_the_expense_details(signed_in, new_id):
    expense_id = insert(
        new_id, 1234567.5, "Health", "2026-03-03", "Annual checkup"
    )

    html = get_html(signed_in, url(expense_id))
    text = visible_text(html)

    assert "3 Mar 2026" in text, "Expected the date as in the profile table"
    assert "03 Mar 2026" not in text
    assert "2026-03-03" not in text
    assert "Health" in text
    assert "₹1,234,567.50" in text
    assert "Annual checkup" in text


def test_confirmation_date_matches_the_profile_table(signed_in, new_id):
    expense_id = insert(new_id, day="2026-01-05")

    profile = visible_text(get_html(signed_in, "/profile"))
    confirmation = visible_text(get_html(signed_in, url(expense_id)))

    assert "5 Jan 2026" in profile
    assert "5 Jan 2026" in confirmation


def test_confirmation_amount_has_two_decimals(signed_in, new_id):
    expense_id = insert(new_id, 7)

    assert "₹7.00" in visible_text(get_html(signed_in, url(expense_id)))


@pytest.mark.parametrize("description", [None, ""])
def test_confirmation_empty_description_shows_dash(
    signed_in, new_id, description
):
    expense_id = insert(new_id, description=description)

    content = main_html(get_html(signed_in, url(expense_id)))

    # A whole element of its own, so a dash inside the warning does not count
    assert re.search(r">\s*(—|&mdash;)\s*<", content)
    assert "None" not in visible_text(get_html(signed_in, url(expense_id)))


def test_confirmation_has_heading_warning_and_stylesheet(signed_in, own_id):
    html = get_html(signed_in, url(own_id))

    assert re.search(r"<h[12]\b", main_html(html)), "Expected a heading"
    assert "undone" in visible_text(html).lower(), (
        "Expected a warning that deletion cannot be undone"
    )
    assert "css/expenses.css" in html


def test_confirmation_form_posts_to_the_delete_url(signed_in, own_id):
    page = parse(get_html(signed_in, url(own_id)))

    assert any(
        (form.get("method") or "").lower() == "post"
        and form.get("action") == url(own_id)
        for form in page.forms
    ), f"Expected a POST form pointing at {url(own_id)}"
    assert any(
        button["text"].strip() == "Delete expense"
        and button["attrs"].get("type", "submit") == "submit"
        for button in page.buttons
    ), "Expected a 'Delete expense' submit button"


def test_confirmation_cancel_returns_to_unchanged_profile(signed_in, own_id):
    before = all_rows()
    html = get_html(signed_in, url(own_id))

    cancel = [
        link
        for link in parse(html).links
        if link["text"].strip() == "Cancel" and not link["in_nav"]
    ]

    assert len(cancel) == 1, "Expected one Cancel link"
    assert cancel[0]["attrs"].get("href") == "/profile"
    profile = get_html(signed_in, "/profile")
    assert listed_descriptions(profile) == ["Team lunch"]
    assert SUCCESS not in profile
    assert all_rows() == before


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_safe_methods_delete_nothing(signed_in, own_id, method):
    before = all_rows()

    for _ in range(2):
        response = signed_in.open(url(own_id), method=method)
        assert response.status_code == 200

    assert exists(own_id), f"{method} must never delete"
    assert all_rows() == before


def test_confirmation_escapes_the_description(signed_in, new_id):
    payload = "<script>alert('x')</script>"
    expense_id = insert(new_id, description=payload)

    html = get_html(signed_in, url(expense_id))

    assert payload not in html
    assert "&lt;script&gt;" in html


def test_confirmation_has_no_inline_styles_or_javascript(signed_in, own_id):
    # base.html only loads external files, so the whole page can be checked
    html = get_html(signed_in, url(own_id))

    assert "<style" not in html
    assert not re.search(r"<[^>]*\s(style|on\w+)\s*=", html)
    assert all(
        "src=" in attrs for attrs in re.findall(r"<script\b([^>]*)>", html)
    ), "Expected no inline script"


# ------------------------------------------------------------------ #
# Deleting                                                            #
# ------------------------------------------------------------------ #

def test_post_redirects_and_removes_only_the_target(
    signed_in, new_id, own_id, foreign_id
):
    insert(new_id, description="Keep me")
    expected = [row for row in all_rows() if row[0] != own_id]
    count = expense_count()

    response = signed_in.post(url(own_id))

    assert response.status_code == 302
    assert response.headers["Location"].endswith(DELETED_URL)
    assert not exists(own_id)
    assert expense_count() == count - 1
    assert all_rows() == expected, "Another expense was changed"


def test_post_shows_success_message_and_drops_the_row(
    signed_in, new_id, own_id
):
    insert(new_id, description="Keep me")

    response = signed_in.post(url(own_id), follow_redirects=True)
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert response.request.path == "/profile"
    assert SUCCESS in html
    assert listed_descriptions(html) == ["Keep me"]


def test_repeat_post_is_404(signed_in, new_id, own_id):
    insert(new_id, description="Keep me")
    assert signed_in.post(url(own_id)).status_code == 302
    before = all_rows()

    response = signed_in.post(url(own_id))

    assert response.status_code == 404
    assert all_rows() == before


def test_confirmation_of_deleted_expense_is_404(signed_in, own_id):
    assert signed_in.post(url(own_id)).status_code == 302

    assert signed_in.get(url(own_id)).status_code == 404


def test_delete_removing_no_rows_is_404(
    signed_in, new_id, own_id, monkeypatch
):
    calls = []

    def nothing_removed(expense_id, user_id):
        calls.append((expense_id, user_id))
        return 0

    monkeypatch.setattr(app_module, "delete_expense_by_id", nothing_removed)

    response = signed_in.post(url(own_id))

    assert response.status_code == 404
    assert calls == [(own_id, new_id)]


# ------------------------------------------------------------------ #
# Profile page                                                        #
# ------------------------------------------------------------------ #

def test_totals_top_category_and_breakdown_update(signed_in, new_id):
    bills_id = insert(new_id, 300, "Bills", description="Rent share")
    insert(new_id, 100, "Food", description="Groceries")
    insert(new_id, 50, "Food", description="Snacks")
    before = get_html(signed_in, "/profile")
    assert stat_values(before) == ["₹450.00", "3", "Bills"]
    assert before.count("<progress") == 2

    assert signed_in.post(url(bills_id)).status_code == 302
    html = get_html(signed_in, "/profile")

    assert stat_values(html) == ["₹150.00", "2", "Food"]
    assert html.count("<progress") == 1
    assert "₹150.00 (100%)" in html
    assert "₹300.00" not in html
    assert "Rent share" not in html


def test_deleting_the_only_expense_shows_empty_states(signed_in, new_id):
    # The page of a user who never had an expense is the reference
    empty = get_html(signed_in, "/profile")
    expense_id = insert(new_id)

    assert signed_in.post(url(expense_id)).status_code == 302
    html = get_html(signed_in, "/profile")

    assert stat_values(html) == ["₹0.00", "0", "—"]
    assert "<progress" not in html
    assert listed_descriptions(html) == []
    assert links_to(html, url(expense_id)) == []
    assert html == empty, "Expected the same page as before any expense"


def test_each_row_has_one_delete_link(signed_in, new_id, foreign_id):
    ids = [
        insert(new_id, description="First"),
        insert(new_id, description="Second"),
    ]

    html = get_html(signed_in, "/profile")

    hrefs = [link["attrs"].get("href") or "" for link in parse(html).links]
    delete_hrefs = [h for h in hrefs if re.fullmatch(r"/expenses/\d+/delete", h)]
    assert sorted(delete_hrefs) == sorted(url(i) for i in ids)
    assert links_to(html, url(foreign_id)) == []
    for expense_id in ids:
        assert links_to(html, url(expense_id))[0]["text"].strip() == "Delete"


def test_delete_link_sits_beside_edit_in_the_actions_cell(signed_in, new_id):
    ids = [insert(new_id), insert(new_id)]

    html = get_html(signed_in, "/profile")
    cells = re.findall(
        r'<td[^>]*class="[^"]*profile-actions[^"]*"[^>]*>(.*?)</td>',
        html,
        re.DOTALL,
    )

    assert len(cells) == len(ids)
    for expense_id in ids:
        assert any(
            f'href="{url(expense_id)}"' in cell
            and f'href="/expenses/{expense_id}/edit"' in cell
            for cell in cells
        ), f"Expected Edit and Delete together for expense {expense_id}"


def test_delete_link_aria_label_matches_the_edit_one(signed_in, new_id):
    ids = [
        insert(new_id, description="First"),
        insert(new_id, 75, "Bills", "2026-03-11", "Second"),
    ]

    html = get_html(signed_in, "/profile")
    labels = []
    for expense_id in ids:
        edit = links_to(html, f"/expenses/{expense_id}/edit")[0]
        delete = links_to(html, url(expense_id))[0]
        edit_label = edit["attrs"].get("aria-label")
        delete_label = delete["attrs"].get("aria-label")

        assert edit_label and delete_label, "Both links need an aria-label"
        assert delete_label.lower() == edit_label.lower().replace(
            "edit", "delete", 1
        )
        labels.append(delete_label)

    assert len(set(labels)) == len(ids), "Labels should identify each expense"


@pytest.mark.parametrize("path", ["/profile", "/profile?added=1",
                                  "/profile?updated=1"])
def test_no_deleted_message_without_the_query_arg(signed_in, own_id, path):
    assert SUCCESS not in get_html(signed_in, path)


def test_deleted_query_arg_shows_the_message(signed_in):
    assert SUCCESS in get_html(signed_in, DELETED_URL)


def test_demo_user_can_delete_only_their_own(client, new_id, demo_id):
    other_id = insert(new_id, description="Asha only")
    demo_expense = insert(demo_id, description="Demo extra")
    login(client)

    assert client.post(url(other_id)).status_code == 404
    assert client.post(url(demo_expense)).status_code == 302
    assert exists(other_id)
    assert not exists(demo_expense)

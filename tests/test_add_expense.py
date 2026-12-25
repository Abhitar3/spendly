"""Tests for Step 7: adding an expense.

Spec: .claude/specs/07-add-expense.md

The app's idea of today is frozen for every test, so the date rules do not
depend on when the suite runs.
"""

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

import app as app_module
from test_backend_connection import (  # noqa: F401  (demo_id, new_id: fixtures)
    add_expense,
    demo_id,
    login,
    new_id,
    run_sql,
)

ROOT = Path(__file__).resolve().parent.parent
URL = "/expenses/add"
SUCCESS = "Expense added."
EMAIL = "asha@example.com"
PASSWORD = "password123"
TODAY = "2026-03-15"
TOMORROW = "2026-03-16"
CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]
VALID = {
    "amount": "50",
    "category": "Food",
    "date": "2026-03-10",
    "description": "Team lunch",
}


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

@pytest.fixture(autouse=True)
def freeze_today(monkeypatch):
    """Fix the date the app sees as today at TODAY."""
    fixed = date.fromisoformat(TODAY)

    class FrozenDate(date):
        @classmethod
        def today(cls):
            return cls(fixed.year, fixed.month, fixed.day)

    monkeypatch.setattr(app_module, "date", FrozenDate)


@pytest.fixture
def signed_in(client, new_id):
    """A client signed in as a new user who has no expenses."""
    login(client, EMAIL, PASSWORD)
    return client


class PageParser(HTMLParser):
    """Collect the form controls, labels, links, alerts and descriptions."""

    VOID = {"input", "br", "img", "meta", "link", "hr"}

    def __init__(self):
        super().__init__()
        self.forms = []
        self.controls = {}
        self.options = []
        self.labels = []
        self.links = []
        self.buttons = []
        self.alerts = []
        self.descriptions = []
        self._open = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        in_nav = any(name == "nav" for name, _ in self._open)
        entry = {"tag": tag, "attrs": attrs, "text": "", "in_nav": in_nav}
        if tag == "form":
            self.forms.append(attrs)
        elif tag in ("input", "select", "textarea"):
            self.controls[attrs.get("name")] = entry
        elif tag == "option":
            self.options.append(entry)
        elif tag == "label":
            self.labels.append(entry)
        elif tag == "a":
            self.links.append(entry)
        elif tag == "button":
            self.buttons.append(entry)
        if attrs.get("role") == "alert":
            self.alerts.append(entry)
        if "profile-description" in (attrs.get("class") or "").split():
            self.descriptions.append(entry)
        if tag not in self.VOID:
            self._open.append((tag, entry))

    def handle_endtag(self, tag):
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index][0] == tag:
                del self._open[index:]
                return

    def handle_data(self, data):
        for _, entry in self._open:
            entry["text"] += data


def parse(html):
    parser = PageParser()
    parser.feed(html)
    return parser


def field_value(page, name):
    """Return what the named control would submit, as rendered."""
    control = page.controls[name]
    if control["tag"] == "textarea":
        return control["text"]
    if control["tag"] == "select":
        for option in page.options:
            if "selected" in option["attrs"]:
                return option["attrs"].get("value", option["text"].strip())
        return ""
    return control["attrs"].get("value") or ""


def saved_rows():
    """Return every expense that does not come from the seed data."""
    return run_sql(
        "SELECT expenses.user_id, amount, category, date, description "
        "FROM expenses JOIN users ON users.id = expenses.user_id "
        "WHERE users.email != ? ORDER BY expenses.id",
        ("demo@spendly.com",),
    )


def expense_count():
    return run_sql("SELECT COUNT(*) FROM expenses")[0][0]


def post(client, **changes):
    return client.post(URL, data={**VALID, **changes})


def assert_saved(response):
    """Check the redirect and return the single new row."""
    assert response.status_code == 302, (
        f"Expected a redirect after saving, got {response.status_code}"
    )
    assert response.headers["Location"].endswith("/profile?added=1")
    rows = saved_rows()
    assert len(rows) == 1, f"Expected exactly one saved expense, got {len(rows)}"
    return rows[0]


def assert_rejected(response, count_before):
    """Check the 400 page with its message, and that nothing was saved."""
    assert response.status_code == 400, (
        f"Expected 400 for invalid input, got {response.status_code}"
    )
    page = parse(response.get_data(as_text=True))
    assert any(alert["text"].strip() for alert in page.alerts), (
        'Expected an error message with role="alert"'
    )
    assert "amount" in page.controls, "Expected the form to be shown again"
    assert expense_count() == count_before, "An invalid expense was saved"
    return page


def get_html(client, url):
    response = client.get(url)
    assert response.status_code == 200, f"{url} returned {response.status_code}"
    return response.get_data(as_text=True)


def stat_values(html):
    """Return [total spent, transaction count, top category] as displayed."""
    return re.findall(r'class="profile-stat-value">\s*(.*?)\s*</span>', html)


def listed_descriptions(html):
    return [entry["text"].strip() for entry in parse(html).descriptions]


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("method", ["GET", "POST"])
def test_add_expense_signed_out_redirects_to_login(client, method):
    before = expense_count()

    response = client.open(
        URL, method=method, data=VALID if method == "POST" else None
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert expense_count() == before, "A signed-out request saved an expense"


def test_add_expense_signed_out_invalid_post_redirects_to_login(client):
    before = expense_count()

    response = post(client, amount="abc")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert expense_count() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_add_expense_stale_session_is_cleared_and_redirected(client, method):
    with client.session_transaction() as session:
        session["user_id"] = 9999
    before = expense_count()

    response = client.open(
        URL, method=method, data=VALID if method == "POST" else None
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    with client.session_transaction() as session:
        assert "user_id" not in session, "Expected the stale session to be cleared"
    assert expense_count() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_add_expense_user_deleted_after_login_is_redirected(
    signed_in, new_id, method
):
    run_sql("DELETE FROM users WHERE id = ?", (new_id,))
    before = expense_count()

    response = signed_in.open(
        URL, method=method, data=VALID if method == "POST" else None
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    with signed_in.session_transaction() as session:
        assert "user_id" not in session, "Expected the stale session to be cleared"
    assert expense_count() == before


# ------------------------------------------------------------------ #
# The empty form                                                      #
# ------------------------------------------------------------------ #

def test_add_expense_form_defaults_to_today_and_empty_fields(signed_in):
    page = parse(get_html(signed_in, URL))

    assert field_value(page, "date") == TODAY
    assert field_value(page, "amount") == ""
    assert field_value(page, "description").strip() == ""
    assert not page.alerts, "No error expected on an empty form"


def test_add_expense_form_posts_to_itself_with_submit_button(signed_in):
    page = parse(get_html(signed_in, URL))

    assert any(
        (form.get("method") or "").lower() == "post" and form.get("action") == URL
        for form in page.forms
    ), f"Expected a POST form pointing at {URL}"
    assert any(
        button["attrs"].get("type", "submit") == "submit" for button in page.buttons
    ) or any(
        control["attrs"].get("type") == "submit"
        for control in page.controls.values()
    ), "Expected a submit button"


@pytest.mark.parametrize("name", ["amount", "category", "date", "description"])
def test_add_expense_form_field_has_a_label(signed_in, name):
    page = parse(get_html(signed_in, URL))

    field_id = page.controls[name]["attrs"].get("id")

    assert field_id, f"The {name} field needs an id for its label"
    assert any(
        label["attrs"].get("for") == field_id and label["text"].strip()
        for label in page.labels
    ), f"Expected a label for the {name} field"


def test_add_expense_form_offers_the_seven_categories(signed_in):
    page = parse(get_html(signed_in, URL))

    values = [
        option["attrs"].get("value", option["text"].strip())
        for option in page.options
    ]

    # An empty placeholder option is allowed
    assert sorted(value for value in values if value) == sorted(CATEGORIES)


def test_add_expense_form_links_back_to_profile(signed_in):
    page = parse(get_html(signed_in, URL))

    assert any(
        link["attrs"].get("href") == "/profile" and not link["in_nav"]
        for link in page.links
    ), "Expected a link back to the profile outside the navbar"


# ------------------------------------------------------------------ #
# Saving a valid expense                                              #
# ------------------------------------------------------------------ #

def test_add_expense_valid_saves_row_and_redirects(signed_in, new_id):
    row = assert_saved(post(signed_in))

    assert tuple(row) == (new_id, 50, "Food", "2026-03-10", "Team lunch")


@pytest.mark.parametrize("category", CATEGORIES)
def test_add_expense_each_category_is_accepted(signed_in, category):
    row = assert_saved(post(signed_in, category=category))

    assert row["category"] == category


def test_add_expense_success_message_shows_after_redirect(signed_in):
    response = signed_in.post(URL, data=VALID, follow_redirects=True)

    assert response.status_code == 200
    assert response.request.path == "/profile"
    assert SUCCESS in response.get_data(as_text=True)


def test_add_expense_plain_profile_has_no_success_message(signed_in):
    assert_saved(post(signed_in))

    assert SUCCESS not in get_html(signed_in, "/profile")


def test_add_expense_refreshing_profile_does_not_save_again(signed_in):
    response = post(signed_in)
    assert_saved(response)

    for _ in range(2):
        get_html(signed_in, response.headers["Location"])

    assert len(saved_rows()) == 1, "Refreshing the page saved the expense again"


def test_add_expense_appears_in_list_total_count_and_breakdown(signed_in, new_id):
    add_expense(new_id, 100, "Bills", "2026-03-01", "Power")

    # Not assert_saved: it expects one row, and "Power" is already there
    assert post(signed_in).status_code == 302
    html = get_html(signed_in, "/profile")

    assert listed_descriptions(html) == ["Team lunch", "Power"]
    assert stat_values(html) == ["₹150.00", "2", "Bills"]
    assert "₹100.00 (67%)" in html
    assert "₹50.00 (33%)" in html


@pytest.mark.parametrize(
    "submitted, stored",
    [
        ("12.344", 12.34),
        ("12.346", 12.35),
        ("0.006", 0.01),
        ("0.01", 0.01),
        ("7", 7.0),
    ],
)
def test_add_expense_amount_is_rounded_to_two_decimals(
    signed_in, submitted, stored
):
    row = assert_saved(post(signed_in, amount=submitted))

    assert row["amount"] == stored


def test_add_expense_maximum_amount_is_accepted(signed_in):
    row = assert_saved(post(signed_in, amount="1000000000"))

    assert row["amount"] == 1_000_000_000
    assert "₹1,000,000,000.00" in get_html(signed_in, "/profile")


def test_add_expense_description_is_trimmed(signed_in):
    row = assert_saved(post(signed_in, description="  \t Team lunch \n "))

    assert row["description"] == "Team lunch"


@pytest.mark.parametrize("description", ["", "   ", " \t\n "])
def test_add_expense_blank_description_is_stored_null(signed_in, description):
    row = assert_saved(post(signed_in, description=description))

    assert row["description"] is None
    assert listed_descriptions(get_html(signed_in, "/profile")) == ["—"]


def test_add_expense_omitted_description_is_stored_null(signed_in):
    data = {key: value for key, value in VALID.items() if key != "description"}

    row = assert_saved(signed_in.post(URL, data=data))

    assert row["description"] is None


@pytest.mark.parametrize(
    "description",
    ["x" * 200, "  " + "x" * 200 + "  "],
    ids=["exact", "padded"],
)
def test_add_expense_200_character_description_is_accepted(
    signed_in, description
):
    row = assert_saved(post(signed_in, description=description))

    assert row["description"] == "x" * 200


def test_add_expense_sql_in_description_is_stored_as_text(signed_in):
    text = "x'); DROP TABLE expenses; --"

    row = assert_saved(post(signed_in, description=text))

    assert row["description"] == text


def test_add_expense_today_is_accepted(signed_in):
    row = assert_saved(post(signed_in, date=TODAY))

    assert row["date"] == TODAY


def test_add_expense_posted_user_id_is_ignored(signed_in, new_id, demo_id):
    row = assert_saved(post(signed_in, user_id=str(demo_id)))

    assert row["user_id"] == new_id


# ------------------------------------------------------------------ #
# Rejected input                                                      #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "amount",
    [
        "",
        "   ",
        "0",
        "0.00",
        "-0",
        "-5",
        "-0.01",
        "0.004",
        "12abc",
        "$10",
        "12.3.4",
        "NaN",
        "Infinity",
        "1e999",
        "abc",
        "nan",
        "inf",
        "-inf",
        "1e308",
        "0.001",
        "1000000000.01",
    ],
)
def test_add_expense_invalid_amount_is_rejected(signed_in, amount):
    before = expense_count()

    assert_rejected(post(signed_in, amount=amount), before)


@pytest.mark.parametrize("category", ["Groceries", "food", "FOOD", "", "Food'; DROP TABLE expenses; --"])
def test_add_expense_invalid_category_is_rejected(signed_in, category):
    before = expense_count()

    assert_rejected(post(signed_in, category=category), before)


@pytest.mark.parametrize(
    "day",
    [
        "2026-02-30", "2025-02-29", "2026-13-01", "not-a-date", "",
        "15/01/2026", "01-15-2026", "2026-01-15T10:00:00", TOMORROW,
        "2027-03-15",
    ],
)
def test_add_expense_invalid_date_is_rejected(signed_in, day):
    before = expense_count()

    assert_rejected(post(signed_in, date=day), before)


def test_add_expense_201_character_description_is_rejected(signed_in):
    before = expense_count()

    assert_rejected(post(signed_in, description="x" * 201), before)


@pytest.mark.parametrize("missing", ["amount", "category", "date"])
def test_add_expense_missing_required_field_is_rejected(signed_in, missing):
    data = {key: value for key, value in VALID.items() if key != missing}
    before = expense_count()

    assert_rejected(signed_in.post(URL, data=data), before)


@pytest.mark.parametrize(
    "changes, kept",
    [
        ({"amount": "-5"}, ["amount", "category", "date", "description"]),
        ({"amount": "abc"}, ["category", "date", "description"]),
        ({"category": "Groceries"}, ["amount", "date", "description"]),
        ({"date": TOMORROW}, ["amount", "category", "date", "description"]),
        ({"description": "y" * 201}, ["amount", "category", "date", "description"]),
    ],
    ids=["amount", "non-numeric", "category", "date", "description"],
)
def test_add_expense_error_keeps_submitted_values(signed_in, changes, kept):
    data = {
        "amount": "42.50",
        "category": "Health",
        "date": "2026-02-20",
        "description": 'Meds <b> & "syrup"',
        **changes,
    }
    before = expense_count()

    page = assert_rejected(signed_in.post(URL, data=data), before)

    for name in kept:
        assert field_value(page, name) == data[name], f"Lost the {name} value"


# ------------------------------------------------------------------ #
# User isolation                                                      #
# ------------------------------------------------------------------ #

def test_add_expense_is_not_shown_to_another_user(signed_in):
    assert_saved(post(signed_in, amount="777", description="Asha only"))
    signed_in.get("/logout")
    login(signed_in)

    html = get_html(signed_in, "/profile")

    assert "Asha only" not in html
    assert "₹777.00" not in html
    assert stat_values(html)[:2] == ["₹281.89", "8"], "Demo totals changed"


# ------------------------------------------------------------------ #
# Navigation link                                                     #
# ------------------------------------------------------------------ #

def add_links(html):
    return [
        link
        for link in parse(html).links
        if link["in_nav"] and link["text"].strip() == "Add expense"
    ]


@pytest.mark.parametrize("url", ["/", "/login", "/register", "/terms", "/privacy"])
def test_nav_signed_out_has_no_add_expense_link(client, url):
    assert add_links(get_html(client, url)) == []


@pytest.mark.parametrize(
    "url", [URL, "/", "/profile", "/analytics", "/terms", "/privacy"]
)
def test_nav_signed_in_link_is_current_only_on_add_page(signed_in, url):
    links = add_links(get_html(signed_in, url))

    assert len(links) == 1, "Expected one 'Add expense' link in the navbar"
    assert links[0]["attrs"].get("href") == URL
    expected = "page" if url == URL else None
    assert links[0]["attrs"].get("aria-current") == expected


def test_nav_add_link_stays_current_on_error_page(signed_in):
    response = post(signed_in, amount="abc")

    links = add_links(response.get_data(as_text=True))

    assert len(links) == 1
    assert links[0]["attrs"].get("aria-current") == "page"


# ------------------------------------------------------------------ #
# Escaping, styling, dates and cookie                                 #
# ------------------------------------------------------------------ #

def test_add_expense_html_in_description_is_escaped_on_profile(signed_in):
    payload = "<script>alert('x')</script>"
    assert_saved(post(signed_in, description=payload))

    html = get_html(signed_in, "/profile")

    assert payload not in html
    assert "&lt;script&gt;" in html


def test_add_expense_error_page_escapes_submitted_values(signed_in):
    payload = '"><script>alert(1)</script>'

    response = post(signed_in, amount="0", description=payload)

    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert field_value(parse(html), "description") == payload


def test_add_expense_page_has_no_inline_styles_or_javascript(signed_in):
    html = get_html(signed_in, URL)

    assert "<style" not in html
    assert not re.search(r"<[^>]*\s(style|on\w+)=", html)
    assert all(
        "src=" in attrs for attrs in re.findall(r"<script\b([^>]*)>", html)
    ), "Expected no inline script"


def test_add_expense_stylesheet_uses_no_hex_colours():
    css = (ROOT / "static" / "css" / "expenses.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)

    assert not re.findall(r":[^;{}]*?(#[0-9a-fA-F]{3,8})\b", css)


@pytest.mark.parametrize("day", ["2020-01-15", "2024-02-29"])
def test_add_expense_past_date_is_accepted(signed_in, day):
    assert assert_saved(post(signed_in, date=day))["date"] == day


def test_add_expense_compact_date_is_never_stored_raw(signed_in):
    # The spec allows rejecting this, or storing it in isoformat() form
    response = post(signed_in, date="20260105")

    assert response.status_code in (302, 400)
    expected = ["2026-01-05"] if response.status_code == 302 else []
    assert [row["date"] for row in saved_rows()] == expected


def test_add_expense_non_ascii_description_is_stored_as_typed(signed_in):
    text = 'Caf\u00e9 \u20b9 \u98df\u4e8b " OR 1=1 --'

    assert assert_saved(post(signed_in, description=text))["description"] == text


def test_add_expense_past_expense_appears_under_date_filter(signed_in):
    assert_saved(post(signed_in, date="2024-03-09", description="Old receipt"))

    html = get_html(signed_in, "/profile?from=2024-03-09&to=2024-03-09")

    assert listed_descriptions(html) == ["Old receipt"]


@pytest.mark.parametrize("data", [{}, {"description": "y" * 5000}])
def test_add_expense_empty_or_oversized_post_is_rejected(signed_in, data):
    before = expense_count()

    assert_rejected(signed_in.post(URL, data=data), before)


def test_session_cookie_is_samesite_lax(client, new_id):
    response = client.post("/login", data={"email": EMAIL, "password": PASSWORD})

    assert "SameSite=Lax" in response.headers["Set-Cookie"]

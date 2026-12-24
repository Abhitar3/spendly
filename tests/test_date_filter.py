"""Tests for Step 6: the date filter on the profile page.

Spec: .claude/specs/06-date-filter-profile-page.md

Every expense used here has a fixed date and belongs to a freshly created user,
because the seed expenses move with today's date.
"""

import re
import sys
from datetime import date
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest

import app as app_module
from database.db import create_user
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)
from test_backend_connection import add_expense, login

EMAIL = "filter@example.com"
PASSWORD = "password123"

# (day, amount, category, description), oldest first
EXPENSES = [
    ("2025-10-31", 10, "Health", "exp-2025-10-31"),
    ("2025-11-01", 20, "Shopping", "exp-2025-11-01"),
    ("2025-12-31", 30, "Bills", "exp-2025-12-31"),
    ("2026-01-01", 40, "Transport", "exp-2026-01-01"),
    ("2026-01-15", 50, "Food", "exp-2026-01-15"),
    ("2026-01-16", 60, "Other", "exp-2026-01-16"),
    ("2026-03-10", 70, "Entertainment", "exp-2026-03-10"),
]
ALL_DAYS = [day for day, *_ in EXPENSES]

PRESET_LABELS = ["This month", "Last 3 months", "All time"]


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

@pytest.fixture
def user_id(app):
    """A new user with no expenses."""
    return create_user("Filter Tester", EMAIL, PASSWORD)


@pytest.fixture
def dated_user(user_id):
    """The new user, holding the fixed-date EXPENSES."""
    for day, amount, category, description in EXPENSES:
        add_expense(user_id, amount, category, day, description)
    return user_id


@pytest.fixture
def busy_user(user_id):
    """The new user, holding 12 expenses dated 1 to 12 March 2026."""
    for n in range(1, 13):
        day = date(2026, 3, n).isoformat()
        add_expense(user_id, n, "Food", day, f"exp-{day}")
    return user_id


@pytest.fixture
def signed_in(client, user_id):
    login(client, EMAIL, PASSWORD)
    return client


@pytest.fixture
def freeze_today(monkeypatch):
    """Return a function that fixes the date the app sees as today."""

    def freeze(iso_day):
        fixed = date.fromisoformat(iso_day)

        class FrozenDate(date):
            @classmethod
            def today(cls):
                return cls(fixed.year, fixed.month, fixed.day)

        monkeypatch.setattr(app_module, "date", FrozenDate)

    return freeze


class PageParser(HTMLParser):
    """Collect the links, inputs, labels, forms, headings and alerts."""

    VOID = {"input", "br", "img", "meta", "link", "hr"}

    def __init__(self):
        super().__init__()
        self.links = []
        self.inputs = {}
        self.labels = []
        self.forms = []
        self.headings = []
        self.alerts = []
        self.buttons = []
        self._open = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        entry = {"attrs": attrs, "text": ""}
        if tag == "input":
            self.inputs[attrs.get("name")] = attrs
        elif tag == "form":
            self.forms.append(attrs)
        if tag in self.VOID:
            return
        if tag == "a":
            self.links.append(entry)
        elif tag == "label":
            self.labels.append(entry)
        elif tag == "button":
            self.buttons.append(entry)
        elif tag == "h2":
            self.headings.append(entry)
        if attrs.get("role") == "alert":
            self.alerts.append(entry)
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


def get_page(client, query="", status=200):
    response = client.get("/profile" + query)
    assert response.status_code == status, (
        f"/profile{query} returned {response.status_code}, expected {status}"
    )
    return response.get_data(as_text=True)


def stat_values(html):
    """Return [total spent, transaction count, top category] as displayed."""
    return re.findall(r'class="profile-stat-value">\s*(.*?)\s*</span>', html)


def listed_days(html):
    """Return the days of the listed expenses, in page order."""
    return re.findall(r"exp-(\d{4}-\d{2}-\d{2})", html)


def heading_texts(html):
    return [heading["text"].strip() for heading in parse(html).headings]


def preset_links(html):
    links = {link["text"].strip(): link["attrs"] for link in parse(html).links}
    assert set(PRESET_LABELS) <= set(links), "Expected all three preset links"
    return {label: links[label] for label in PRESET_LABELS}


def active_presets(html):
    return [
        label
        for label, attrs in preset_links(html).items()
        if attrs.get("aria-current") == "true"
    ]


def input_value(html, name):
    return parse(html).inputs[name].get("value") or ""


def query_of(href):
    parts = urlsplit(href)
    assert parts.path == "/profile", f"Preset should point at /profile, got {href}"
    return {key: values[0] for key, values in parse_qs(parts.query).items()}


def assert_all_time_data(html):
    assert stat_values(html) == ["₹280.00", "7", "Entertainment"]
    assert listed_days(html) == ALL_DAYS[::-1]


# ------------------------------------------------------------------ #
# Preset helpers                                                      #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "today, months, expected",
    [
        (date(2026, 5, 20), 0, date(2026, 5, 1)),
        (date(2026, 5, 20), 2, date(2026, 3, 1)),
        (date(2026, 3, 31), 2, date(2026, 1, 1)),
        (date(2026, 1, 15), 2, date(2025, 11, 1)),
        (date(2026, 2, 28), 2, date(2025, 12, 1)),
        (date(2026, 1, 31), 1, date(2025, 12, 1)),
        (date(2026, 12, 31), 2, date(2026, 10, 1)),
        (date(2024, 2, 29), 2, date(2023, 12, 1)),
        (date(2026, 5, 20), 12, date(2025, 5, 1)),
    ],
)
def test_months_back_returns_first_of_target_month(today, months, expected):
    assert app_module._months_back(today, months) == expected


@pytest.mark.parametrize(
    "today, month_start, three_month_start",
    [
        (date(2026, 7, 19), "2026-07-01", "2026-05-01"),
        (date(2026, 1, 1), "2026-01-01", "2025-11-01"),
        (date(2026, 2, 14), "2026-02-01", "2025-12-01"),
        (date(2026, 12, 31), "2026-12-01", "2026-10-01"),
    ],
)
def test_preset_ranges_start_on_first_and_end_today(
    today, month_start, three_month_start
):
    assert app_module._preset_ranges(today) == [
        ("This month", month_start, today.isoformat()),
        ("Last 3 months", three_month_start, today.isoformat()),
        ("All time", None, None),
    ]


# ------------------------------------------------------------------ #
# Query helpers                                                       #
# ------------------------------------------------------------------ #

RANGE_CASES = [
    pytest.param(None, None, ALL_DAYS, 280, "Entertainment", id="all-time"),
    pytest.param(
        "2026-01-15", None, ALL_DAYS[4:], 180, "Entertainment", id="from-only"
    ),
    pytest.param(None, "2025-12-31", ALL_DAYS[:3], 60, "Bills", id="to-only"),
    pytest.param(
        "2025-12-31", "2026-01-01", ALL_DAYS[2:4], 70, "Transport",
        id="across-new-year",
    ),
    pytest.param(
        "2025-11-01", "2026-01-15", ALL_DAYS[1:5], 140, "Food",
        id="both-ends-inclusive",
    ),
    pytest.param("2026-01-15", "2026-01-15", ALL_DAYS[4:5], 50, "Food", id="same-day"),
    pytest.param("2026-02-01", "2026-02-28", [], 0, "—", id="empty"),
]


@pytest.mark.parametrize("date_from, date_to, days, total, top", RANGE_CASES)
def test_queries_apply_the_range(dated_user, date_from, date_to, days, total, top):
    bounds = {"date_from": date_from, "date_to": date_to}

    stats = get_summary_stats(dated_user, **bounds)
    rows = get_recent_transactions(dated_user, limit=None, **bounds)
    categories = get_category_breakdown(dated_user, **bounds)

    assert stats == {
        "total_spent": total,
        "transaction_count": len(days),
        "top_category": top,
    }
    assert [row["description"] for row in rows] == [
        f"exp-{day}" for day in reversed(days)
    ]
    assert sorted(item["name"] for item in categories) == sorted(
        category for day, _, category, _ in EXPENSES if day in days
    )
    assert sum(item["amount"] for item in categories) == total
    assert sum(item["pct"] for item in categories) == (100 if days else 0)


def test_queries_without_date_arguments_cover_all_time(dated_user):
    assert get_summary_stats(dated_user)["transaction_count"] == len(EXPENSES)
    assert len(get_recent_transactions(dated_user)) == len(EXPENSES)
    assert len(get_category_breakdown(dated_user)) == len(EXPENSES)


def test_recent_transactions_limit_defaults_to_ten_and_none_is_unlimited(busy_user):
    bounds = {"date_from": "2026-03-01", "date_to": "2026-03-31"}

    assert len(get_recent_transactions(busy_user)) == 10
    assert len(get_recent_transactions(busy_user, **bounds)) == 10
    assert len(get_recent_transactions(busy_user, limit=None)) == 12
    assert len(get_recent_transactions(busy_user, limit=None, **bounds)) == 12
    assert len(get_recent_transactions(busy_user, limit=3, **bounds)) == 3


def test_queries_exclude_other_users(dated_user):
    other = create_user("Other Person", "other@example.com", PASSWORD)
    add_expense(other, 999, "Bills", "2026-01-15", "not-mine")
    bounds = {"date_from": "2026-01-15", "date_to": "2026-01-15"}

    assert get_summary_stats(dated_user, **bounds) == {
        "total_spent": 50,
        "transaction_count": 1,
        "top_category": "Food",
    }
    assert [
        row["description"]
        for row in get_recent_transactions(dated_user, limit=None, **bounds)
    ] == ["exp-2026-01-15"]
    assert [
        item["name"] for item in get_category_breakdown(dated_user, **bounds)
    ] == ["Food"]


# ------------------------------------------------------------------ #
# Profile page: custom ranges                                         #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("query", ["", "?from=&to=", "?from=", "?to="])
def test_page_without_dates_shows_all_time(signed_in, dated_user, query):
    html = get_page(signed_in, query)

    assert_all_time_data(html)
    assert input_value(html, "from") == ""
    assert input_value(html, "to") == ""
    assert "Recent transactions" in heading_texts(html)
    assert "Transactions" not in heading_texts(html)
    assert active_presets(html) == ["All time"]
    assert not parse(html).alerts, "No validation message expected"


@pytest.mark.parametrize("date_from, date_to, days, total, top", RANGE_CASES[1:-1])
def test_page_filtered_shows_only_the_period(
    signed_in, dated_user, date_from, date_to, days, total, top
):
    query = f"?from={date_from or ''}&to={date_to or ''}"

    html = get_page(signed_in, query)

    assert stat_values(html) == [f"₹{total:,.2f}", str(len(days)), top]
    assert listed_days(html) == days[::-1]
    assert html.count("<progress") == len(days), "One bar per category in range"
    assert input_value(html, "from") == (date_from or "")
    assert input_value(html, "to") == (date_to or "")
    assert "Transactions" in heading_texts(html)
    assert "Recent transactions" not in heading_texts(html)
    assert not parse(html).alerts, "No validation message expected"


def test_page_breakdown_matches_the_period(signed_in, dated_user):
    html = get_page(signed_in, "?from=2025-12-31&to=2026-01-01")

    assert "₹40.00 (57%)" in html
    assert "₹30.00 (43%)" in html
    assert "₹70.00 (" not in html, "Out-of-range category should not be listed"


def test_page_empty_range_shows_zeroes_and_empty_states(signed_in, dated_user):
    html = get_page(signed_in, "?from=2026-02-01&to=2026-02-28")

    assert stat_values(html) == ["₹0.00", "0", "—"]
    assert listed_days(html) == []
    assert "No transactions to show." in html
    assert "No spending to show." in html
    assert "<progress" not in html
    assert input_value(html, "from") == "2026-02-01"
    assert input_value(html, "to") == "2026-02-28"


def test_page_user_without_expenses_shows_empty_states(signed_in):
    html = get_page(signed_in)

    assert stat_values(html) == ["₹0.00", "0", "—"]
    assert "No transactions to show." in html
    assert "No spending to show." in html


def test_page_with_expenses_has_no_empty_state(signed_in, dated_user):
    html = get_page(signed_in)

    assert "No transactions to show." not in html
    assert "No spending to show." not in html


def test_page_unfiltered_lists_ten_newest_but_counts_all(signed_in, busy_user):
    html = get_page(signed_in)

    assert listed_days(html) == [f"2026-03-{n:02d}" for n in range(12, 2, -1)]
    assert stat_values(html)[:2] == ["₹78.00", "12"]


@pytest.mark.parametrize(
    "query",
    ["?from=2026-03-01", "?to=2026-03-31", "?from=2026-03-01&to=2026-03-31"],
)
def test_page_filtered_lists_more_than_ten(signed_in, busy_user, query):
    html = get_page(signed_in, query)

    assert listed_days(html) == [f"2026-03-{n:02d}" for n in range(12, 0, -1)]
    assert stat_values(html)[:2] == ["₹78.00", "12"]


def test_page_filtered_excludes_other_users(signed_in, dated_user):
    other = create_user("Other Person", "other@example.com", PASSWORD)
    add_expense(other, 999, "Bills", "2026-01-15", "not-mine")

    html = get_page(signed_in, "?from=2026-01-15&to=2026-01-15")

    assert stat_values(html) == ["₹50.00", "1", "Food"]
    assert "not-mine" not in html
    assert "999.00" not in html


def test_page_account_card_does_not_change_with_filter(signed_in, dated_user):
    card = re.compile(r"<h1.*?Member since [^<]*", re.DOTALL)

    unfiltered = card.search(get_page(signed_in))
    filtered = card.search(get_page(signed_in, "?from=2026-02-01&to=2026-02-28"))

    assert unfiltered and filtered, "Expected the account card on both pages"
    assert filtered.group() == unfiltered.group()


@pytest.mark.skipif(
    sys.version_info < (3, 11), reason="fromisoformat needs 3.11 for basic format"
)
def test_page_passes_normalised_dates_not_raw_strings(signed_in, dated_user):
    html = get_page(signed_in, "?from=20260115&to=20260115")

    assert stat_values(html) == ["₹50.00", "1", "Food"]
    assert input_value(html, "from") == "2026-01-15"
    assert input_value(html, "to") == "2026-01-15"


# ------------------------------------------------------------------ #
# Profile page: invalid input                                         #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "params",
    [
        {"from": "abc"},
        {"to": "abc"},
        {"from": "2026-02-30"},
        {"to": "2026-02-30"},
        {"from": "2026-13-01"},
        {"from": "15/01/2026"},
        {"from": "2026-01-01", "to": "abc"},
        {"from": "abc", "to": "2026-01-01"},
        {"from": "2026-01-16", "to": "2026-01-15"},
        {"from": "2026-01-01", "to": "2025-12-31"},
        {"from": "2026-01-01' OR '1'='1"},
        {"to": "x" * 2000},
    ],
)
def test_page_invalid_dates_return_400_with_all_time_data(
    signed_in, dated_user, params
):
    response = signed_in.get("/profile", query_string=params)
    html = response.get_data(as_text=True)

    assert response.status_code == 400
    alerts = parse(html).alerts
    assert alerts and alerts[0]["text"].strip(), "Expected a validation message"
    assert_all_time_data(html)
    assert input_value(html, "from") == ""
    assert input_value(html, "to") == ""
    assert "Recent transactions" in heading_texts(html)


def test_page_invalid_dates_still_limit_list_to_ten(signed_in, busy_user):
    html = get_page(signed_in, "?from=abc", status=400)

    assert len(listed_days(html)) == 10


# ------------------------------------------------------------------ #
# Profile page: filter bar and presets                                #
# ------------------------------------------------------------------ #

def test_page_filter_form_is_a_labelled_get_form(signed_in):
    html = get_page(signed_in)
    page = parse(html)

    assert any(
        form.get("method", "").lower() == "get" and form.get("action") == "/profile"
        for form in page.forms
    ), "Expected a GET form pointing at /profile"
    for name, text in (("from", "From"), ("to", "To")):
        field = page.inputs[name]
        assert field.get("type") == "date"
        assert any(
            label["attrs"].get("for") == field.get("id")
            and label["text"].strip() == text
            for label in page.labels
        ), f"Expected a label for the {name} input"
    assert "Apply" in [button["text"].strip() for button in page.buttons]


def test_page_filter_bar_sits_between_account_card_and_stats(signed_in):
    html = get_page(signed_in)

    assert html.index("Member since") < html.index('name="from"')
    assert html.index('name="from"') < html.index("Total spent")


def test_page_preset_links_carry_computed_dates(signed_in, freeze_today):
    freeze_today("2026-01-15")

    links = preset_links(get_page(signed_in))

    assert query_of(links["This month"]["href"]) == {
        "from": "2026-01-01",
        "to": "2026-01-15",
    }
    assert query_of(links["Last 3 months"]["href"]) == {
        "from": "2025-11-01",
        "to": "2026-01-15",
    }
    assert links["All time"]["href"] == "/profile"


@pytest.mark.parametrize(
    "today, label, days, total",
    [
        ("2026-01-15", "This month", ALL_DAYS[3:5], 90),
        ("2026-01-15", "Last 3 months", ALL_DAYS[1:5], 140),
        ("2026-01-01", "This month", ALL_DAYS[3:4], 40),
        ("2026-03-31", "Last 3 months", ALL_DAYS[3:], 220),
        ("2026-01-15", "All time", ALL_DAYS, 280),
    ],
)
def test_page_following_preset_shows_its_period_and_marks_it_active(
    signed_in, dated_user, freeze_today, today, label, days, total
):
    freeze_today(today)
    href = preset_links(get_page(signed_in))[label]["href"]

    response = signed_in.get(href)
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert stat_values(html)[:2] == [f"₹{total:,.2f}", str(len(days))]
    assert listed_days(html) == days[::-1]
    assert active_presets(html) == [label]

    links = preset_links(html)
    active_classes = set(links[label].get("class", "").split())
    for other in PRESET_LABELS:
        if other != label:
            other_classes = set(links[other].get("class", "").split())
            assert active_classes - other_classes, "Active preset needs its own class"


def test_page_all_time_preset_clears_the_filter(signed_in, dated_user):
    filtered = get_page(signed_in, "?from=2026-01-15&to=2026-01-15")

    html = signed_in.get(preset_links(filtered)["All time"]["href"]).get_data(
        as_text=True
    )

    assert_all_time_data(html)
    assert input_value(html, "from") == ""
    assert input_value(html, "to") == ""


def test_page_custom_range_marks_no_preset_active(
    signed_in, dated_user, freeze_today
):
    freeze_today("2026-01-15")

    html = get_page(signed_in, "?from=2025-12-31&to=2026-01-01")

    assert active_presets(html) == []


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "query",
    ["", "?from=2026-01-01&to=2026-01-31", "?from=abc", "?from=2026-02-01&to=2026-01-01"],
)
def test_page_signed_out_redirects_to_login(client, query):
    response = client.get("/profile" + query)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

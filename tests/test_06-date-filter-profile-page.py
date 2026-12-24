"""Spec tests for Step 6: date filter on the profile page.

Contract: .claude/specs/06-date-filter-profile-page.md

The ``app`` fixture (root conftest.py) provides an isolated, seeded database and
``client`` comes from pytest-flask. Custom-range tests use fixed past dates and
preset tests freeze "today", so results do not depend on when the suite runs.
"""

import re
import sys
from datetime import date, timedelta
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest
from flask import url_for

import app as app_module
from database.db import create_user, get_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

EMAIL = "filter@example.com"
PASSWORD = "password123"
PRESET_LABELS = ("This month", "Last 3 months", "All time")

# (date, category, amount, description)
MARCH_EXPENSES = [
    ("2020-03-09", "Other", 1.00, "before-range"),
    ("2020-03-10", "Food", 30.00, "range-start"),
    ("2020-03-15", "Bills", 60.00, "range-middle"),
    ("2020-03-20", "Food", 10.00, "range-end"),
    ("2020-03-21", "Health", 500.00, "after-range"),
]
ALL_MARCH = {row[3] for row in MARCH_EXPENSES}

# (today, first day of this month, first day of the month two months back)
PRESET_CASES = [
    ("2026-07-18", "2026-07-01", "2026-05-01"),
    ("2026-05-31", "2026-05-01", "2026-03-01"),
    ("2026-03-01", "2026-03-01", "2026-01-01"),
    ("2026-02-28", "2026-02-01", "2025-12-01"),
    ("2026-01-15", "2026-01-01", "2025-11-01"),
    ("2026-01-01", "2026-01-01", "2025-11-01"),
    ("2026-12-31", "2026-12-01", "2026-10-01"),
    ("2024-02-29", "2024-02-01", "2023-12-01"),
]


# ---------------------------------------------------------------------- #
# HTML helpers                                                            #
# ---------------------------------------------------------------------- #

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "source", "track", "wbr",
}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


class Node:
    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.parent = parent
        self.children = []

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def strings(self):
        for child in self.children:
            if isinstance(child, str):
                yield child
            elif child.tag not in ("script", "style"):
                yield from child.strings()

    def text(self):
        return " ".join(" ".join(self.strings()).split())

    def find_all(self, tag):
        return [node for node in self.walk() if node.tag == tag]


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = Node("document")
        self.current = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs}, self.current)
        self.current.children.append(node)
        if tag not in VOID_TAGS:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(
            Node(tag, {k: v or "" for k, v in attrs}, self.current)
        )

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.current = node.parent

    def handle_data(self, data):
        if data.strip():
            self.current.children.append(data.strip())


def parse(response):
    builder = TreeBuilder()
    builder.feed(response.get_data(as_text=True))
    return builder.root


def stat(page, label):
    """Return the value shown beside a summary stat label."""
    matches = [
        node for node in page.walk()
        if node.tag not in HEADINGS and node.children == [label]
    ]
    assert len(matches) == 1, f"Expected one '{label}' stat, found {len(matches)}"
    return matches[0].parent.text().replace(label, "", 1).strip()


def stats(page):
    return (
        stat(page, "Total spent"),
        stat(page, "Transactions"),
        stat(page, "Top category"),
    )


def section(page, *headings):
    matches = [
        node for node in page.walk()
        if node.tag in HEADINGS and node.text() in headings
    ]
    assert len(matches) == 1, f"Expected one heading out of {headings}"
    return matches[0].parent


def transaction_section(page):
    return section(page, "Recent transactions", "Transactions")


def category_section(page):
    return section(page, "Spending by category")


def listed(page):
    """Descriptions in the transaction list, in display order."""
    rows = [row.find_all("td") for row in transaction_section(page).find_all("tr")]
    return [cells[1].text() for cells in rows if cells]


def breakdown(page):
    """Return [(name, amount text, percentage)] from the category section."""
    result = []
    for item in category_section(page).find_all("li"):
        match = re.search(r"^(\w+).*?(₹[\d,]+\.\d{2}).*?(\d+)%", item.text())
        assert match, f"Unreadable category entry: {item.text()!r}"
        result.append((match[1], match[2], int(match[3])))
    return result


def input_value(page, name):
    matches = [n for n in page.find_all("input") if n.attrs.get("name") == name]
    assert len(matches) == 1, f"Expected one input named '{name}'"
    return matches[0].attrs.get("value", "")


def preset_link(page, label):
    matches = [a for a in page.find_all("a") if a.text() == label]
    assert len(matches) == 1, f"Expected one '{label}' preset link"
    return matches[0]


def active_presets(page):
    return [
        label for label in PRESET_LABELS
        if preset_link(page, label).attrs.get("aria-current") == "true"
    ]


def query_of(link):
    return {k: v[0] for k, v in parse_qs(urlsplit(link.attrs["href"]).query).items()}


# ---------------------------------------------------------------------- #
# Data helpers and fixtures                                               #
# ---------------------------------------------------------------------- #

def add_expenses(user_id, rows):
    conn = get_db()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO expenses (user_id, date, category, amount, description) "
                "VALUES (?, ?, ?, ?, ?)",
                [(user_id, *row) for row in rows],
            )
    finally:
        conn.close()


def fetch_all(sql, params=()):
    conn = get_db()
    try:
        return [tuple(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def snapshot():
    return (
        fetch_all("SELECT * FROM users ORDER BY id"),
        fetch_all("SELECT * FROM expenses ORDER BY id"),
    )


def log_in(client, email, password):
    response = client.post("/login", data={"email": email, "password": password})
    assert response.status_code == 302, "Test setup: login failed"


def get_profile(client, **params):
    return client.get(url_for("profile"), query_string=params)


def view(client, **params):
    """GET the profile page, require 200 and return the parsed document."""
    response = get_profile(client, **params)
    assert response.status_code == 200, f"Expected 200 for {params}"
    return parse(response)


def freeze_today(monkeypatch, today):
    """Make date.today() in app.py return a fixed day."""

    class FrozenDate(date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    monkeypatch.setattr(app_module, "date", FrozenDate)


@pytest.fixture
def user_id(app):
    new_id = create_user("Filter Tester", EMAIL, PASSWORD)
    assert new_id is not None, "Test setup: could not create user"
    return new_id


@pytest.fixture
def auth_client(client, user_id):
    log_in(client, EMAIL, PASSWORD)
    return client


@pytest.fixture
def march(user_id):
    add_expenses(user_id, MARCH_EXPENSES)


@pytest.fixture
def many(user_id):
    """Fourteen expenses, one per day from 2020-03-01 to 2020-03-14."""
    add_expenses(
        user_id,
        [(f"2020-03-{day:02d}", "Food", 1.00, f"day-{day:02d}") for day in range(1, 15)],
    )


def day_names(first, last):
    """Descriptions from the ``many`` fixture, newest first."""
    return [f"day-{day:02d}" for day in range(last, first - 1, -1)]


# ---------------------------------------------------------------------- #
# Auth guard                                                              #
# ---------------------------------------------------------------------- #

class TestAuthGuard:
    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"from": "2020-03-01", "to": "2020-03-31"},
            {"from": "abc"},
            {"from": "2020-03-31", "to": "2020-03-01"},
        ],
    )
    def test_profile_signed_out_redirects_to_login(self, client, params):
        response = get_profile(client, **params)

        assert response.status_code == 302, "Signed-out visitor must be redirected"
        assert urlsplit(response.headers["Location"]).path == url_for("login")

    def test_filter_after_logout_redirects_to_login(self, auth_client):
        auth_client.get(url_for("logout"))

        response = get_profile(auth_client, **{"from": "2020-03-01"})

        assert response.status_code == 302
        assert urlsplit(response.headers["Location"]).path == url_for("login")


# ---------------------------------------------------------------------- #
# No filter                                                               #
# ---------------------------------------------------------------------- #

class TestUnfiltered:
    def test_profile_demo_user_no_params_shows_all_seed_figures(self, client):
        log_in(client, "demo@spendly.com", "demo123")

        page = view(client)

        assert stats(page) == ("₹281.89", "8", "Bills")
        assert len(listed(page)) == 8
        assert len(breakdown(page)) == 7

    @pytest.mark.parametrize(
        "params", [{}, {"from": ""}, {"to": ""}, {"from": "", "to": ""}]
    )
    def test_profile_missing_or_blank_dates_shows_all_time(
        self, auth_client, march, params
    ):
        page = view(auth_client, **params)

        assert stats(page) == ("₹601.00", "5", "Health")
        assert set(listed(page)) == ALL_MARCH
        assert section(page, "Recent transactions") is not None
        assert input_value(page, "from") == ""
        assert input_value(page, "to") == ""
        assert active_presets(page) == ["All time"]

    def test_profile_unfiltered_lists_only_ten_newest(self, auth_client, many):
        page = view(auth_client)

        assert listed(page) == day_names(5, 14)
        assert stat(page, "Transactions") == "14", "Stats cover every expense"
        assert stat(page, "Total spent") == "₹14.00"


# ---------------------------------------------------------------------- #
# Custom ranges                                                           #
# ---------------------------------------------------------------------- #

class TestCustomRange:
    def test_both_dates_includes_both_ends(self, auth_client, march):
        page = view(auth_client, **{"from": "2020-03-10", "to": "2020-03-20"})

        assert listed(page) == ["range-end", "range-middle", "range-start"]
        assert stats(page) == ("₹100.00", "3", "Bills")
        assert breakdown(page) == [("Bills", "₹60.00", 60), ("Food", "₹40.00", 40)]

    def test_from_only_shows_that_date_onwards(self, auth_client, march):
        page = view(auth_client, **{"from": "2020-03-20"})

        assert listed(page) == ["after-range", "range-end"]
        assert stats(page) == ("₹510.00", "2", "Health")
        assert [name for name, _, _ in breakdown(page)] == ["Health", "Food"]

    def test_to_only_shows_up_to_and_including_that_date(self, auth_client, march):
        page = view(auth_client, **{"to": "2020-03-10"})

        assert listed(page) == ["range-start", "before-range"]
        assert stats(page) == ("₹31.00", "2", "Food")
        assert [name for name, _, _ in breakdown(page)] == ["Food", "Other"]

    def test_same_from_and_to_shows_single_day(self, auth_client, march):
        page = view(auth_client, **{"from": "2020-03-15", "to": "2020-03-15"})

        assert listed(page) == ["range-middle"]
        assert stats(page) == ("₹60.00", "1", "Bills")
        assert breakdown(page) == [("Bills", "₹60.00", 100)]

    def test_each_seed_date_shows_only_that_days_expenses(self, client):
        log_in(client, "demo@spendly.com", "demo123")
        seeded = fetch_all(
            "SELECT e.date, e.category, e.amount, e.description FROM expenses e "
            "JOIN users u ON u.id = e.user_id WHERE u.email = ?",
            ("demo@spendly.com",),
        )

        for day in sorted({row[0] for row in seeded}):
            rows = [row for row in seeded if row[0] == day]
            totals = {}
            for _, category, amount, _ in rows:
                totals[category] = totals.get(category, 0) + amount
            top = max(totals, key=totals.get)

            page = view(client, **{"from": day, "to": day})

            assert sorted(listed(page)) == sorted(row[3] for row in rows), day
            assert stats(page) == (
                f"₹{sum(totals.values()):,.2f}", str(len(rows)), top
            ), day
            assert {name: amount for name, amount, _ in breakdown(page)} == {
                name: f"₹{amount:,.2f}" for name, amount in totals.items()
            }, day

    @pytest.mark.parametrize(
        "params, expected",
        [
            ({"from": "2020-03-01", "to": "2020-03-14"}, day_names(1, 14)),
            ({"from": "2020-03-02"}, day_names(2, 14)),
            ({"to": "2020-03-12"}, day_names(1, 12)),
        ],
    )
    def test_filtered_period_over_ten_expenses_lists_all(
        self, auth_client, many, params, expected
    ):
        page = view(auth_client, **params)

        assert listed(page) == expected
        assert stat(page, "Transactions") == str(len(expected))

    @pytest.mark.parametrize(
        "params",
        [
            {"from": "2020-03-10"},
            {"to": "2020-03-20"},
            {"from": "2020-03-10", "to": "2020-03-20"},
        ],
    )
    def test_filtered_page_uses_transactions_heading(self, auth_client, march, params):
        page = view(auth_client, **params)

        assert section(page, "Transactions") is not None
        assert "Recent transactions" not in page.text()

    @pytest.mark.parametrize(
        "params",
        [
            {"from": "2020-03-10"},
            {"to": "2020-03-20"},
            {"from": "2020-03-10", "to": "2020-03-20"},
        ],
    )
    def test_applied_dates_stay_in_inputs(self, auth_client, march, params):
        page = view(auth_client, **params)

        assert input_value(page, "from") == params.get("from", "")
        assert input_value(page, "to") == params.get("to", "")

    def test_custom_range_marks_no_preset_active(self, auth_client, march):
        page = view(auth_client, **{"from": "2020-03-10", "to": "2020-03-20"})

        assert active_presets(page) == []

    def test_filter_never_shows_other_users_expenses(self, auth_client, march):
        other = create_user("Other Person", "other@example.com", PASSWORD)
        add_expenses(other, [("2020-03-15", "Shopping", 999.00, "not-mine")])

        page = view(auth_client, **{"from": "2020-03-15", "to": "2020-03-15"})

        assert listed(page) == ["range-middle"]
        assert stats(page) == ("₹60.00", "1", "Bills")
        assert "not-mine" not in page.text()

    def test_account_card_does_not_change_with_filter(self, auth_client, march):
        def account_card(page):
            return next(
                h1.parent.parent.text()
                for h1 in page.find_all("h1")
                if h1.text() == "Filter Tester"
            )

        unfiltered = account_card(view(auth_client))
        empty = account_card(view(auth_client, **{"from": "1999-01-01", "to": "1999-01-02"}))

        assert EMAIL in unfiltered
        assert "Member since" in unfiltered
        assert empty == unfiltered

    @pytest.mark.skipif(
        sys.version_info < (3, 11),
        reason="date.fromisoformat accepts the basic format from Python 3.11",
    )
    def test_compact_iso_date_is_normalised_before_use(self, auth_client, march):
        page = view(auth_client, **{"from": "20200310", "to": "20200320"})

        assert listed(page) == ["range-end", "range-middle", "range-start"]
        assert input_value(page, "from") == "2020-03-10"
        assert input_value(page, "to") == "2020-03-20"


# ---------------------------------------------------------------------- #
# Empty states                                                            #
# ---------------------------------------------------------------------- #

class TestEmptyStates:
    def assert_empty(self, page):
        assert stats(page) == ("₹0.00", "0", "—")
        assert listed(page) == []
        assert breakdown(page) == []
        for block in (transaction_section(page), category_section(page)):
            heading = next(n for n in block.walk() if n.tag in HEADINGS).text()
            assert block.text().replace(heading, "", 1).strip(), (
                f"Expected an empty-state message under '{heading}'"
            )

    def test_range_without_expenses_shows_zeroes_and_messages(
        self, auth_client, march
    ):
        page = view(auth_client, **{"from": "1999-01-01", "to": "1999-12-31"})

        self.assert_empty(page)

    def test_user_without_expenses_shows_zeroes_and_messages(self, auth_client):
        self.assert_empty(view(auth_client))


# ---------------------------------------------------------------------- #
# Validation                                                              #
# ---------------------------------------------------------------------- #

INVALID_PARAMS = [
    {"from": "abc"},
    {"to": "abc"},
    {"from": "2020-13-01"},
    {"from": "2020-02-30"},
    {"to": "2021-02-29"},
    {"from": "15/03/2020"},
    {"from": "2020-03"},
    {"from": "2020-03-15T10:00:00"},
    {"from": "abc", "to": "2020-03-20"},
    {"from": "2020-03-10", "to": "abc"},
    {"from": "' OR '1'='1"},
    {"to": "2020-03-20'; DROP TABLE expenses; --"},
    {"from": "9" * 5000},
    {"from": "2020-03-20", "to": "2020-03-10"},
    {"from": "2020-03-11", "to": "2020-03-10"},
]


class TestValidation:
    @pytest.mark.parametrize("params", INVALID_PARAMS)
    def test_invalid_dates_return_400_with_message_and_all_time_data(
        self, auth_client, march, params
    ):
        baseline = view(auth_client)

        response = get_profile(auth_client, **params)

        assert response.status_code == 400, f"Expected 400 for {params}"
        page = parse(response)
        assert set(page.strings()) - set(baseline.strings()), (
            "Expected a validation message on the page"
        )
        assert stats(page) == stats(baseline)
        assert listed(page) == listed(baseline)
        assert breakdown(page) == breakdown(baseline)

    def test_invalid_date_falls_back_to_ten_newest(self, auth_client, many):
        response = get_profile(auth_client, **{"from": "abc"})

        assert response.status_code == 400
        page = parse(response)
        assert listed(page) == day_names(5, 14)
        assert section(page, "Recent transactions") is not None

    def test_script_in_date_parameter_is_not_reflected_unescaped(self, auth_client):
        payload = "<script>alert('x')</script>"

        response = get_profile(auth_client, **{"from": payload})

        assert response.status_code == 400
        assert payload not in response.get_data(as_text=True)


# ---------------------------------------------------------------------- #
# Filter bar                                                              #
# ---------------------------------------------------------------------- #

class TestFilterBar:
    def test_form_is_get_to_profile_with_labelled_date_inputs(self, auth_client):
        page = view(auth_client)

        forms = [
            form for form in page.find_all("form")
            if any(i.attrs.get("name") == "from" for i in form.find_all("input"))
        ]
        assert len(forms) == 1, "Expected one date filter form"
        form = forms[0]
        assert form.attrs.get("method", "get").lower() == "get"
        assert form.attrs.get("action") == url_for("profile")

        labels = {n.attrs.get("for"): n.text() for n in form.find_all("label")}
        inputs = {n.attrs.get("name"): n for n in form.find_all("input")}
        for name, text in (("from", "From"), ("to", "To")):
            assert inputs[name].attrs.get("type") == "date"
            assert labels.get(inputs[name].attrs.get("id")) == text

        buttons = [b.text() for b in form.find_all("button")]
        buttons += [
            i.attrs.get("value") for i in form.find_all("input")
            if i.attrs.get("type") == "submit"
        ]
        assert "Apply" in buttons

    def test_filter_bar_sits_between_account_card_and_stats(self, auth_client):
        nodes = list(view(auth_client).walk())

        def position(predicate):
            return next(i for i, node in enumerate(nodes) if predicate(node))

        account = position(lambda n: n.tag == "h1" and n.text() == "Filter Tester")
        preset = position(lambda n: n.tag == "a" and n.text() == "This month")
        field = position(lambda n: n.tag == "input" and n.attrs.get("name") == "from")
        summary = position(lambda n: n.children == ["Total spent"])

        assert account < preset < summary
        assert account < field < summary

    def test_profile_has_no_inline_styles(self, auth_client, march):
        page = view(auth_client)

        assert not [n.tag for n in page.walk() if "style" in n.attrs]


# ---------------------------------------------------------------------- #
# Presets                                                                 #
# ---------------------------------------------------------------------- #

class TestPresets:
    @pytest.mark.parametrize("today, month_start, three_start", PRESET_CASES)
    def test_preset_links_cover_expected_ranges(
        self, auth_client, monkeypatch, today, month_start, three_start
    ):
        freeze_today(monkeypatch, date.fromisoformat(today))

        page = view(auth_client)

        this_month = preset_link(page, "This month")
        last_three = preset_link(page, "Last 3 months")
        all_time = preset_link(page, "All time")
        for link in (this_month, last_three, all_time):
            assert urlsplit(link.attrs["href"]).path == url_for("profile")
        assert query_of(this_month) == {"from": month_start, "to": today}
        assert query_of(last_three) == {"from": three_start, "to": today}
        assert urlsplit(all_time.attrs["href"]).query == ""

    @pytest.mark.parametrize("today, month_start, three_start", PRESET_CASES)
    def test_following_presets_shows_only_expenses_in_period(
        self, auth_client, user_id, monkeypatch, today, month_start, three_start
    ):
        end = date.fromisoformat(today)
        month = date.fromisoformat(month_start)
        three = date.fromisoformat(three_start)
        one_day = timedelta(days=1)
        points = {
            "before-three": three - one_day,
            "three-start": three,
            "before-month": month - one_day,
            "month-start": month,
            "today": end,
            "tomorrow": end + one_day,
        }
        add_expenses(
            user_id,
            [(day.isoformat(), "Food", 1.00, name) for name, day in points.items()],
        )
        freeze_today(monkeypatch, end)
        start_page = view(auth_client)

        expected = {
            "This month": {"month-start", "today"},
            "Last 3 months": {"three-start", "before-month", "month-start", "today"},
            "All time": set(points),
        }
        for label, names in expected.items():
            response = auth_client.get(preset_link(start_page, label).attrs["href"])

            assert response.status_code == 200, label
            page = parse(response)
            assert set(listed(page)) == names, label
            assert stat(page, "Transactions") == str(len(names)), label
            assert stat(page, "Total spent") == f"₹{len(names):,.2f}", label

    @pytest.mark.parametrize("label", PRESET_LABELS)
    def test_followed_preset_is_the_only_active_one(
        self, auth_client, monkeypatch, label
    ):
        freeze_today(monkeypatch, date(2026, 1, 15))
        href = preset_link(view(auth_client), label).attrs["href"]

        page = parse(auth_client.get(href))

        assert active_presets(page) == [label]
        active_classes = set(preset_link(page, label).attrs.get("class", "").split())
        for other in PRESET_LABELS:
            if other != label:
                classes = set(preset_link(page, other).attrs.get("class", "").split())
                assert active_classes - classes, "Active preset needs its own class"

    def test_all_time_link_clears_an_applied_filter(self, auth_client, march):
        filtered = view(auth_client, **{"from": "2020-03-15", "to": "2020-03-15"})

        response = auth_client.get(preset_link(filtered, "All time").attrs["href"])

        assert response.status_code == 200
        page = parse(response)
        assert set(listed(page)) == ALL_MARCH
        assert input_value(page, "from") == ""
        assert input_value(page, "to") == ""

    def test_this_month_includes_all_seed_expenses(self, client, monkeypatch):
        log_in(client, "demo@spendly.com", "demo123")
        # The newest seed expense is dated on the day the database was seeded
        seeded_on = fetch_all("SELECT MAX(date) FROM expenses")[0][0]
        freeze_today(monkeypatch, date.fromisoformat(seeded_on))
        href = preset_link(view(client), "This month").attrs["href"]

        page = parse(client.get(href))

        assert stats(page) == ("₹281.89", "8", "Bills")


# ---------------------------------------------------------------------- #
# Read-only behaviour                                                     #
# ---------------------------------------------------------------------- #

class TestReadOnly:
    def test_filtering_leaves_database_unchanged(self, auth_client, march):
        before = snapshot()

        view(auth_client)
        view(auth_client, **{"from": "2020-03-10", "to": "2020-03-20"})
        view(auth_client, **{"from": "1999-01-01", "to": "1999-01-02"})
        for params in INVALID_PARAMS:
            get_profile(auth_client, **params)

        assert snapshot() == before, "The date filter must not write to the database"


# ---------------------------------------------------------------------- #
# Query helpers                                                           #
# ---------------------------------------------------------------------- #

class TestQueryHelpers:
    def test_helpers_without_dates_cover_all_time(self, user_id, march):
        assert get_summary_stats(user_id)["transaction_count"] == 5
        assert len(get_recent_transactions(user_id)) == 5
        assert len(get_category_breakdown(user_id)) == 4

    def test_recent_transactions_default_limit_is_still_ten(self, user_id, many):
        assert len(get_recent_transactions(user_id)) == 10

    def test_helpers_apply_inclusive_bounds(self, user_id, march):
        bounds = {"date_from": "2020-03-10", "date_to": "2020-03-20"}

        summary = get_summary_stats(user_id, **bounds)
        transactions = get_recent_transactions(user_id, **bounds)
        categories = get_category_breakdown(user_id, **bounds)

        assert summary["total_spent"] == pytest.approx(100.00)
        assert summary["transaction_count"] == 3
        assert summary["top_category"] == "Bills"
        assert [t["description"] for t in transactions] == [
            "range-end", "range-middle", "range-start",
        ]
        assert [(c["name"], c["pct"]) for c in categories] == [
            ("Bills", 60), ("Food", 40),
        ]

    def test_helpers_accept_a_single_bound(self, user_id, march):
        assert get_summary_stats(user_id, date_from="2020-03-20")[
            "transaction_count"
        ] == 2
        assert get_summary_stats(user_id, date_to="2020-03-10")[
            "transaction_count"
        ] == 2

    def test_helpers_empty_period_returns_empty_results(self, user_id, march):
        bounds = {"date_from": "1999-01-01", "date_to": "1999-01-02"}

        summary = get_summary_stats(user_id, **bounds)

        assert summary["total_spent"] == 0
        assert summary["transaction_count"] == 0
        assert summary["top_category"] == "—"
        assert get_recent_transactions(user_id, **bounds) == []
        assert get_category_breakdown(user_id, **bounds) == []

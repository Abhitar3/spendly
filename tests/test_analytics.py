"""Tests for the Analytics coming-soon page and its navbar link.

The page body is a placeholder awaiting a design, so its copy is not asserted.
``client`` comes from pytest-flask and ``app`` from the root conftest.py.
"""

from html.parser import HTMLParser

import pytest

from test_backend_connection import demo_id, login  # noqa: F401  (demo_id is a fixture)


class LinkCollector(HTMLParser):
    """Collects every <a> as (attributes, text, is inside <nav>)."""

    def __init__(self):
        super().__init__()
        self.links = []
        self._in_nav = False
        self._current = None

    def handle_starttag(self, tag, attrs):
        if tag == "nav":
            self._in_nav = True
        elif tag == "a":
            self._current = [dict(attrs), "", self._in_nav]

    def handle_data(self, data):
        if self._current:
            self._current[1] += data

    def handle_endtag(self, tag):
        if tag == "nav":
            self._in_nav = False
        elif tag == "a" and self._current:
            attrs, text, in_nav = self._current
            self.links.append((attrs, text.strip(), in_nav))
            self._current = None


def analytics_links(client, path):
    """Return the attributes of each navbar "Analytics" link on a page."""
    response = client.get(path)
    assert response.status_code == 200, f"Expected {path} to render"
    parser = LinkCollector()
    parser.feed(response.get_data(as_text=True))
    return [
        attrs
        for attrs, text, in_nav in parser.links
        if in_nav and text == "Analytics"
    ]


def assert_redirects_to_login(response):
    assert response.status_code == 302, "Expected a redirect"
    assert response.headers["Location"].endswith("/login"), "Expected the login page"


def test_analytics_logged_out_redirects_to_login(client):
    assert_redirects_to_login(client.get("/analytics"))


def test_analytics_stale_session_redirects_and_clears_session(client, demo_id):
    with client.session_transaction() as session:
        session["user_id"] = demo_id + 9999  # no such user
        session["user_name"] = "Ghost"

    assert_redirects_to_login(client.get("/analytics"))

    with client.session_transaction() as session:
        assert "user_id" not in session, "Expected the stale user_id to be cleared"
        assert "user_name" not in session, "Expected the whole session to be cleared"


def test_analytics_logged_in_renders_in_shared_layout(client):
    login(client)

    response = client.get("/analytics")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for landmark in ('<nav class="navbar">', 'class="main-content"', 'class="footer"'):
        assert landmark in html, f"Expected shared layout landmark: {landmark}"


@pytest.mark.parametrize("path", ["/", "/login", "/register"])
def test_navbar_logged_out_has_no_analytics_link(client, path):
    assert analytics_links(client, path) == [], "Link must be hidden when signed out"


@pytest.mark.parametrize("path", ["/", "/profile", "/analytics"])
def test_navbar_logged_in_has_one_analytics_link(client, path):
    login(client)

    links = analytics_links(client, path)

    assert len(links) == 1, "Expected exactly one Analytics link"
    assert links[0].get("href") == "/analytics"


def test_navbar_analytics_link_is_active_on_analytics(client):
    login(client)

    (link,) = analytics_links(client, "/analytics")

    assert "is-active" in (link.get("class") or "").split()
    assert link.get("aria-current") == "page"


@pytest.mark.parametrize("path", ["/", "/profile"])
def test_navbar_analytics_link_is_not_active_elsewhere(client, path):
    login(client)

    (link,) = analytics_links(client, path)

    assert "is-active" not in (link.get("class") or "").split()
    assert "aria-current" not in link

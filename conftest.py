import tempfile
from pathlib import Path

import pytest

import database.db

# Must happen before app is imported: importing app runs init_db() and seed_db()
database.db.DB_PATH = Path(tempfile.mkdtemp()) / "import.db"

from app import app as flask_app  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The Flask app backed by a freshly seeded temporary database."""
    monkeypatch.setattr(database.db, "DB_PATH", tmp_path / "test.db")
    database.db.init_db()
    database.db.seed_db()
    flask_app.config.update(TESTING=True)
    return flask_app

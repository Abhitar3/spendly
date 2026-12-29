import os
import sqlite3
from datetime import date
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

# Set DB_PATH in production to a file on a persistent volume
DB_PATH = Path(
    os.environ.get("DB_PATH")
    or Path(__file__).resolve().parent.parent / "expense_tracker.db"
)

CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)


def get_db():
    """Return a SQLite connection with row access by name and foreign keys on."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the tables if they do not exist."""
    conn = get_db()
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT DEFAULT (datetime('now'))
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users (id),
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    date TEXT NOT NULL,
                    description TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                )
                """
            )
    finally:
        conn.close()


def create_user(name, email, password):
    """Insert a user and return the new id, or None if the email is taken."""
    conn = get_db()
    try:
        with conn:
            return conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            ).lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def create_expense(user_id, amount, category, spent_on, description):
    """Insert an expense and return the new id."""
    conn = get_db()
    try:
        with conn:
            return conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, category, spent_on, description),
            ).lastrowid
    finally:
        conn.close()


def update_expense(expense_id, user_id, amount, category, spent_on, description):
    """Update the user's expense and return the number of rows changed."""
    conn = get_db()
    try:
        with conn:
            return conn.execute(
                "UPDATE expenses SET amount = ?, category = ?, date = ?, "
                "description = ? WHERE id = ? AND user_id = ?",
                (amount, category, spent_on, description, expense_id, user_id),
            ).rowcount
    finally:
        conn.close()


def delete_expense_by_id(expense_id, user_id):
    """Delete the user's expense and return the number of rows removed."""
    conn = get_db()
    try:
        with conn:
            return conn.execute(
                "DELETE FROM expenses WHERE id = ? AND user_id = ?",
                (expense_id, user_id),
            ).rowcount
    finally:
        conn.close()


def verify_user(email, password):
    """Return the user row if the email and password match, otherwise None."""
    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
    finally:
        conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return None
    return user


def seed_db():
    """Insert the demo user and sample expenses, only into an empty database."""
    samples = [
        (12.50, "Food", "Lunch at cafe"),
        (40.00, "Transport", "Monthly bus pass top-up"),
        (85.20, "Bills", "Electricity bill"),
        (25.00, "Health", "Pharmacy"),
        (15.99, "Entertainment", "Movie ticket"),
        (60.45, "Shopping", "New shoes"),
        (10.00, "Other", "Gift wrap"),
        (32.75, "Food", "Groceries"),
    ]
    today = date.today()

    conn = get_db()
    try:
        with conn:
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                return

            user_id = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
            ).lastrowid

            expenses = []
            for index, (amount, category, description) in enumerate(samples):
                # Spread from the 1st to today, so no date is in the future
                day = 1 + index * (today.day - 1) // (len(samples) - 1)
                expense_date = today.replace(day=day).isoformat()
                expenses.append(
                    (user_id, amount, category, expense_date, description)
                )

            conn.executemany(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                expenses,
            )
    finally:
        conn.close()

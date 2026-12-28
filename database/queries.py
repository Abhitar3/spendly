"""Read-only query helpers for the profile and expense pages."""

from datetime import date, datetime

from database.db import get_db

# Optional, inclusive date bounds; a None bound leaves that side open
_IN_RANGE = " AND (? IS NULL OR date >= ?) AND (? IS NULL OR date <= ?)"


def _range_params(user_id, date_from, date_to):
    return (user_id, date_from, date_from, date_to, date_to)


def get_user_by_id(user_id):
    """Return the user's name, email and member-since month, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None
    return {
        "name": row["name"],
        "email": row["email"],
        "member_since": datetime.fromisoformat(row["created_at"]).strftime("%B %Y"),
    }


def get_expense_by_id(expense_id, user_id):
    """Return the user's expense as a dict, or None if it is not theirs."""
    # sqlite3 raises OverflowError on ints beyond 64 bits
    if expense_id > 2**63 - 1:
        return None

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, amount, category, date, description FROM expenses "
            "WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    finally:
        conn.close()

    return dict(row) if row else None


def get_recent_transactions(user_id, limit=10, date_from=None, date_to=None):
    """Return the user's newest expenses, formatted for display.

    A limit of None returns every match.
    """
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE user_id = ?" + _IN_RANGE + " ORDER BY date DESC, id DESC LIMIT ?",
            # SQLite rejects LIMIT NULL; a negative limit means no limit
            _range_params(user_id, date_from, date_to)
            + (-1 if limit is None else limit,),
        ).fetchall()
    finally:
        conn.close()

    transactions = []
    for row in rows:
        d = date.fromisoformat(row["date"])
        transactions.append({
            "id": row["id"],
            "date": f"{d.day} {d:%b %Y}",
            "description": row["description"] or "—",
            "category": row["category"],
            "amount": row["amount"],
        })
    return transactions


def get_summary_stats(user_id, date_from=None, date_to=None):
    """Return the user's total spent, transaction count and top category."""
    params = _range_params(user_id, date_from, date_to)
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total_spent, "
            "COUNT(*) AS transaction_count FROM expenses WHERE user_id = ?" + _IN_RANGE,
            params,
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ?" + _IN_RANGE
            + " GROUP BY category ORDER BY SUM(amount) DESC, category LIMIT 1",
            params,
        ).fetchone()
    finally:
        conn.close()

    return {
        "total_spent": round(totals["total_spent"], 2),
        "transaction_count": totals["transaction_count"],
        "top_category": top["category"] if top else "—",
    }


def get_category_breakdown(user_id, date_from=None, date_to=None):
    """Return per-category totals, largest first, with percentages summing to 100."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category AS name, SUM(amount) AS amount FROM expenses "
            "WHERE user_id = ?" + _IN_RANGE
            + " GROUP BY category ORDER BY SUM(amount) DESC, category",
            _range_params(user_id, date_from, date_to),
        ).fetchall()
    finally:
        conn.close()

    total = sum(row["amount"] for row in rows)
    if total <= 0:
        return []

    categories = [
        {
            "name": row["name"],
            "amount": row["amount"],
            "pct": int(round(row["amount"] / total * 100)),
        }
        for row in rows
    ]
    categories[0]["pct"] += 100 - sum(item["pct"] for item in categories)
    return categories

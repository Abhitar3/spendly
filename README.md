# Spendly

A lightweight personal expense tracker built with Flask and SQLite.

**Live demo:** https://spendly-production-b17610e1.up.railway.app

Register with any email and a test password to try it. This is a practice project, so please don't enter real financial data.

## Features

- Sign up, log in and log out
- Add, edit and delete your expenses
- See your total spending, recent transactions and a breakdown by category
- Filter your profile by date range

## Tech stack

- Python and Flask
- SQLite
- HTML (Jinja2), CSS and vanilla JavaScript
- pytest for tests
- Deployed on Railway with gunicorn

## Run it locally

You need Python 3.10 or newer.

```bash
git clone https://github.com/Abhitar3/spendly.git
cd spendly
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:5001. A local database is created on first run, with a demo account: `demo@spendly.com` / `demo123`.

## Run the tests

```bash
pytest
```

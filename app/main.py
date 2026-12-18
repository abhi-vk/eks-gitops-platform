"""Entry point. gunicorn loads `app.main:app` (see the Dockerfile).

For quick local runs without Docker:  python -m app.main
(uses a local SQLite file; run `alembic upgrade head` once first)
"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=True)

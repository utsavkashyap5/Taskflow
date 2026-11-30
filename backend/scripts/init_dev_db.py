"""Initialize the local development database by creating all tables.

This script is for LOCAL DEVELOPMENT ONLY.  It reads DATABASE_URL from
the environment (falling back to .env) and runs Base.metadata.create_all().

For production or staging, use Alembic migrations instead:
    alembic upgrade head

Usage — SQLite (no PostgreSQL needed):
    $env:DATABASE_URL="sqlite:///./taskflow_dev.db"
    .\.venv\Scripts\python.exe scripts/init_dev_db.py

Usage — PostgreSQL (when credentials are correct):
    .\.venv\Scripts\python.exe scripts/init_dev_db.py
"""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, inspect, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402

import app.models  # noqa: E402, F401  — registers all models on Base.metadata


def main() -> None:
    settings = get_settings()
    url = settings.DATABASE_URL
    print(f"DATABASE_URL: {url}")

    engine = create_engine(url)

    # Verify connectivity
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    print("[OK] Database connection successful.")

    # Create tables
    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    print(f"[OK] Tables present: {tables}")

    expected = {"users", "projects", "project_members", "tasks"}
    missing = expected - set(tables)
    if missing:
        print(f"[WARN] Missing expected tables: {missing}")
    else:
        print("[OK] All four model tables exist.")

    engine.dispose()


if __name__ == "__main__":
    main()

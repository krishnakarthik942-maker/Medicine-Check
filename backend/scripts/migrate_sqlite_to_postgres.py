"""Safe, idempotent SQLite-to-PostgreSQL migration script for MEDICINE-CHECK.

Usage:
    set DATABASE_URL=postgresql://user:pass@host/dbname?sslmode=require
    python backend/scripts/migrate_sqlite_to_postgres.py
"""
import os
import sqlite3
import sys
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models.medicine import Medicine
from app.models.catalogue import IndianMedicineCatalogue
from app.models.audit import ImportHistory, AuditLog

SQLITE_PATH = BACKEND_DIR / "medicine_check.db"
BATCH_SIZE = 5000


def migrate():
    pg_url = os.environ.get("DATABASE_URL", "").strip()
    if not pg_url or not pg_url.startswith(("postgresql://", "postgres://")):
        print("ERROR: Set DATABASE_URL to a valid PostgreSQL connection string.")
        sys.exit(1)

    if not SQLITE_PATH.exists():
        print(f"ERROR: Source SQLite database not found at {SQLITE_PATH}")
        sys.exit(1)

    src_conn = sqlite3.connect(str(SQLITE_PATH))
    src_conn.row_factory = sqlite3.Row
    src_cur = src_conn.cursor()

    src_cat_count = src_cur.execute("SELECT COUNT(*) FROM indian_medicine_catalogue").fetchone()[0]
    print(f"Source SQLite indian_medicine_catalogue count: {src_cat_count}")

    pg_engine = create_engine(pg_url, pool_pre_ping=True)
    with pg_engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    print("Destination PostgreSQL connection verified.")

    Base.metadata.create_all(bind=pg_engine)
    PgSession = sessionmaker(bind=pg_engine)
    pg_db = PgSession()

    try:
        # 1. Migrate IndianMedicineCatalogue in batches
        existing_cat = pg_db.query(IndianMedicineCatalogue).count()
        if existing_cat >= src_cat_count:
            print(f"indian_medicine_catalogue already migrated ({existing_cat} rows). Skipping.")
        else:
            offset = existing_cat
            while offset < src_cat_count:
                rows = src_cur.execute(
                    "SELECT * FROM indian_medicine_catalogue ORDER BY id LIMIT ? OFFSET ?",
                    (BATCH_SIZE, offset),
                ).fetchall()
                if not rows:
                    break
                cols = rows[0].keys()
                objs = [IndianMedicineCatalogue(**{c: r[c] for c in cols}) for r in rows]
                pg_db.bulk_save_objects(objs)
                pg_db.commit()
                offset += len(rows)
                print(f"Migrated catalogue rows: {offset}/{src_cat_count}")

        final_cat = pg_db.query(IndianMedicineCatalogue).count()
        print(f"Final PostgreSQL indian_medicine_catalogue count: {final_cat}")
        if final_cat != src_cat_count:
            print("WARNING: Row count mismatch after migration!")
            sys.exit(2)
        print("Migration completed and verified successfully.")
    finally:
        pg_db.close()
        src_conn.close()


if __name__ == "__main__":
    migrate()

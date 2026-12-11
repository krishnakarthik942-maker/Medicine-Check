"""SQLite database initialization and connection helpers for backend_v2."""

import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

from app.config import MIGRATIONS_DIR, get_db_path

_COUNT_CACHE_LOCK = threading.Lock()
_COUNT_CACHE: Dict[str, Tuple[float, int]] = {}
_COUNT_TTL_SECONDS = 15.0


def invalidate_medicine_count_cache(db_path: Optional[Path] = None) -> None:
    key = str(Path(db_path) if db_path else get_db_path())
    with _COUNT_CACHE_LOCK:
        _COUNT_CACHE.pop(key, None)


def get_cached_medicine_count(db_path: Optional[Path] = None) -> int:
    path = Path(db_path) if db_path else get_db_path()
    key = str(path)
    now = time.monotonic()
    with _COUNT_CACHE_LOCK:
        cached = _COUNT_CACHE.get(key)
        if cached and (now - cached[0]) < _COUNT_TTL_SECONDS:
            return cached[1]
    with get_connection(path) as conn:
        cnt = int(conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0])
    with _COUNT_CACHE_LOCK:
        _COUNT_CACHE[key] = (now, cnt)
    return cnt


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA cache_size = -65536")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA mmap_size = 268435456")
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info([{table}])").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def ensure_fts_index(conn: sqlite3.Connection) -> None:
    """Create and maintain external-content FTS5 index for sub-10ms medicine search."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='medicines_fts'"
    ).fetchone()
    if not exists:
        conn.execute(
            """
            CREATE VIRTUAL TABLE medicines_fts USING fts5(
                brand_name,
                normalized_brand,
                generic_name,
                active_ingredients,
                manufacturer_name,
                content='medicines',
                content_rowid='id',
                tokenize='unicode61'
            )
            """
        )
        conn.execute("INSERT INTO medicines_fts(medicines_fts) VALUES('rebuild')")
        conn.execute("ANALYZE")
    conn.executescript(
        """
        CREATE TRIGGER IF NOT EXISTS trg_medicines_ai AFTER INSERT ON medicines BEGIN
            INSERT INTO medicines_fts(rowid, brand_name, normalized_brand, generic_name, active_ingredients, manufacturer_name)
            VALUES (new.id, new.brand_name, new.normalized_brand, new.generic_name, new.active_ingredients, new.manufacturer_name);
        END;
        CREATE TRIGGER IF NOT EXISTS trg_medicines_ad AFTER DELETE ON medicines BEGIN
            INSERT INTO medicines_fts(medicines_fts, rowid, brand_name, normalized_brand, generic_name, active_ingredients, manufacturer_name)
            VALUES ('delete', old.id, old.brand_name, old.normalized_brand, old.generic_name, old.active_ingredients, old.manufacturer_name);
        END;
        CREATE TRIGGER IF NOT EXISTS trg_medicines_au AFTER UPDATE ON medicines BEGIN
            INSERT INTO medicines_fts(medicines_fts, rowid, brand_name, normalized_brand, generic_name, active_ingredients, manufacturer_name)
            VALUES ('delete', old.id, old.brand_name, old.normalized_brand, old.generic_name, old.active_ingredients, old.manufacturer_name);
            INSERT INTO medicines_fts(rowid, brand_name, normalized_brand, generic_name, active_ingredients, manufacturer_name)
            VALUES (new.id, new.brand_name, new.normalized_brand, new.generic_name, new.active_ingredients, new.manufacturer_name);
        END;
        """
    )


def init_database(db_path: Optional[Path] = None) -> Path:
    path = Path(db_path) if db_path else get_db_path()
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(path) as conn:
        for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            conn.executescript(sql_file.read_text(encoding="utf-8"))
        _ensure_column(conn, "package_screenings", "user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL")
        _ensure_column(conn, "prescription_verifications", "user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_screenings_user ON package_screenings(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rx_user ON prescription_verifications(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_medicines_verified_id ON medicines(verified DESC, id ASC)")
        conn.execute("PRAGMA journal_mode = WAL")
        ensure_fts_index(conn)
        defaults = {
            "require_exact_ingredient_match": "true",
            "log_all_admin_edits": "true",
            "max_upload_mb": "10",
            "default_retention_days": "90",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO admin_settings (key, value, updated_by, updated_at) VALUES (?, ?, 'system', ?)",
                (k, v, now),
            )
        conn.commit()
    return path

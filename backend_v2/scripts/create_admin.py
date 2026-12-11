"""Secure CLI to create or update an admin account in medicine_check_v2.db."""

import argparse
import getpass
import sys
from datetime import datetime, timezone
from pathlib import Path

import bcrypt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_db_path  # noqa: E402
from app.database import get_connection, init_database  # noqa: E402


def create_or_update_admin(username: str, password: str, db_path: Path | None = None) -> None:
    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters long.")
    target = Path(db_path) if db_path else get_db_path()
    init_database(target)
    pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(target) as conn:
        conn.execute(
            """
            INSERT INTO admins (username, password_hash, role, created_at)
            VALUES (?, ?, 'admin', ?)
            ON CONFLICT(username) DO UPDATE SET password_hash = excluded.password_hash
            """,
            (username.strip(), pw_hash, now),
        )
        conn.execute(
            "INSERT INTO audit_logs (actor, action, target_type, target_id, details, outcome, created_at) VALUES (?, 'ADMIN_CREATED_OR_UPDATED', 'admin', ?, 'CLI setup', 'SUCCESS', ?)",
            (username.strip(), username.strip(), now),
        )
        conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update an admin account for Medicine-Check backend_v2")
    parser.add_argument("--username", required=True, help="Admin username")
    args = parser.parse_args()
    pw = getpass.getpass("Enter password (min 8 chars): ")
    confirm = getpass.getpass("Confirm password: ")
    if pw != confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        sys.exit(1)
    create_or_update_admin(args.username, pw)
    print(f"Admin account '{args.username}' saved securely.")


if __name__ == "__main__":
    main()

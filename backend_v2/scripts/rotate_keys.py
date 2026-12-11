"""Rotate ADMIN_ACCESS_KEY and/or JWT_SECRET safely in backend_v2/.env and revoke active sessions."""

import argparse
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import BACKEND_V2_ROOT, get_db_path  # noqa: E402
from app.database import get_connection, init_database  # noqa: E402


def rotate_keys(rotate_access_key: bool = True, rotate_jwt: bool = False) -> None:
    env_file = BACKEND_V2_ROOT / ".env"
    text = env_file.read_text(encoding="utf-8") if env_file.exists() else ""

    if rotate_access_key:
        new_ak = secrets.token_urlsafe(24)
        if re.search(r"^ADMIN_ACCESS_KEY=.*$", text, flags=re.MULTILINE):
            text = re.sub(r"^ADMIN_ACCESS_KEY=.*$", f"ADMIN_ACCESS_KEY={new_ak}", text, flags=re.MULTILINE)
        else:
            text += f"\nADMIN_ACCESS_KEY={new_ak}\n"

    if rotate_jwt:
        new_jwt = secrets.token_urlsafe(32)
        if re.search(r"^JWT_SECRET=.*$", text, flags=re.MULTILINE):
            text = re.sub(r"^JWT_SECRET=.*$", f"JWT_SECRET={new_jwt}", text, flags=re.MULTILINE)
        else:
            text += f"\nJWT_SECRET={new_jwt}\n"

    env_file.write_text(text.strip() + "\n", encoding="utf-8")

    db_path = get_db_path()
    init_database(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute("UPDATE admin_sessions SET revoked_at = ? WHERE revoked_at IS NULL", (now,))
        conn.execute(
            "INSERT INTO audit_logs (actor, action, target_type, target_id, details, outcome, created_at) VALUES ('cli', 'ADMIN_KEYS_ROTATED', 'security', 'env', ?, 'SUCCESS', ?)",
            (f"access_key={rotate_access_key}, jwt={rotate_jwt}", now),
        )
        conn.commit()

    print("Key rotation complete. Active admin sessions revoked; restart backend_v2 to load updated .env values.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--jwt", action="store_true", help="Also rotate JWT_SECRET")
    args = p.parse_args()
    rotate_keys(rotate_access_key=True, rotate_jwt=args.jwt)

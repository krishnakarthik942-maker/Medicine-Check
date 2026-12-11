"""Build the unified backend_v2 SQLite database and print the reconciliation report."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_db_path  # noqa: E402
from app.importers.unified_importer import UnifiedImporter  # noqa: E402


def main() -> None:
    db_path = get_db_path()
    importer = UnifiedImporter(db_path)
    report = importer.import_all_sources(preserve_admins=True)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

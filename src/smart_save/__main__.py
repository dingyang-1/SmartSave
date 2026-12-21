from __future__ import annotations

import argparse
import tempfile
import uuid
from pathlib import Path

from .db import Database
from .models import SaveRequest
from .services import Services


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart Save local Windows assistant")
    parser.add_argument("--workspace", type=Path, default=None, help="temporary/demo workspace")
    parser.add_argument("--demo", action="store_true", help="run a non-GUI smoke demo")
    args = parser.parse_args()
    if args.demo:
        with tempfile.TemporaryDirectory(prefix="smart-save-") as temporary:
            root = Path(temporary) / "Documents"
            (root / "Finance" / "Invoices").mkdir(parents=True)
            (root / "Projects" / "Alpha").mkdir(parents=True)
            database = Database(Path(temporary) / "demo.sqlite")
            services = Services(database)
            grant = services.grant(root)
            folders = database.folders()
            folder = next(folder for folder in folders if folder.path.name == "Invoices")
            suggestion = services.recommender.suggest(SaveRequest(uuid.uuid4().hex, "Acme_Invoice_2026.pdf"))
            print({"folders": len(folders), "suggestion": suggestion.reason_code, "target": folder.path.name, "grant": grant.label})
            database.close()
        return
    from .ui.app import SmartSaveApp
    SmartSaveApp(Database(Path.home() / "AppData" / "Local" / "SmartSave" / "smart-save.sqlite")).run()


if __name__ == "__main__":
    main()

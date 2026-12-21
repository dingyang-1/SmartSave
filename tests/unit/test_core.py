from pathlib import Path

import pytest

from smart_save.db import Database
from smart_save.models import GrantKind, SaveRequest
from smart_save.paths import is_within, safe_directory
from smart_save.services import Services
from smart_save.tokenizer import is_generic_name, is_safe_filename, tokenize


def test_tokenize_chinese_and_camel_case() -> None:
    tokens = tokenize("AcmeInvoice_报销单_2026.pdf")
    assert "acme" in tokens and "invoice" in tokens
    assert "报销" in tokens and "销单" in tokens


def test_generic_and_safe_names() -> None:
    assert is_generic_name("IMG_1234.jpg")
    assert not is_generic_name("Acme_Invoice.pdf")
    assert is_safe_filename("报告.txt")
    assert not is_safe_filename("..\\escape.txt")


def test_path_guard(tmp_path: Path) -> None:
    root = tmp_path / "root"
    child = root / "child"
    child.mkdir(parents=True)
    assert is_within(root, child)
    with pytest.raises(ValueError):
        safe_directory(root, "..")


def test_recommend_and_save(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.sqlite")
    services = Services(db)
    root = tmp_path / "Documents"
    (root / "Finance" / "Invoices").mkdir(parents=True)
    services.grant(root)
    invoice = next(folder for folder in db.folders() if folder.path.name == "Invoices")
    result = services.recommender.suggest(SaveRequest("r1", "Acme_Invoice_2026.pdf"))
    assert result.reason_code in {"matched", "no-evidence", "insufficient-confidence"}
    saved = services.save_text("r1", "Acme_Invoice_2026.pdf", invoice.id, "fixture")
    assert saved.read_text(encoding="utf-8") == "fixture"
    assert db.save_events()[0].folder_id == invoice.id
    db.close()


def test_journal_move_and_undo(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.sqlite")
    services = Services(db)
    source_root = tmp_path / "Inbox"
    target_root = tmp_path / "Documents"
    (source_root / "one").mkdir(parents=True)
    (target_root / "Archive").mkdir(parents=True)
    services.grant(source_root, GrantKind.STAGING)
    services.grant(target_root)
    target = next(folder for folder in db.folders() if folder.path.name == "Archive")
    source = source_root / "one" / "test.txt"
    source.write_text("hello", encoding="utf-8")
    plan = services.plan_move(source, target.id)
    moved = services.execute_move(plan)
    assert moved.state.value == "moved"
    assert not source.exists()
    undone = services.undo(plan.operation_id)
    assert undone.state.value == "undone"
    assert source.read_text(encoding="utf-8") == "hello"
    db.close()

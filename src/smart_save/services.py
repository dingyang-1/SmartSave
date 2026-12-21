from __future__ import annotations

import hashlib
import os
import shutil
import time
import uuid
from pathlib import Path

from .db import Database
from .models import Folder, Grant, GrantKind, OperationPlan, OperationResult, OperationState, SaveEvent
from .paths import is_within, validate_grant
from .recommend import Recommender
from .tokenizer import is_safe_filename, normalize_filename


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Services:
    def __init__(self, database: Database) -> None:
        self.db = database
        self.recommender = Recommender(database)

    def grant(self, path: Path, kind: GrantKind = GrantKind.ROOT) -> Grant:
        root = validate_grant(path)
        grant = Grant(uuid.uuid4().hex, root, root.name or str(root), kind)
        self.db.add_grant(grant)
        self.index_grant(grant)
        return grant

    def revoke(self, grant_id: str) -> None:
        self.db.remove_grant(grant_id)

    def index_grant(self, grant: Grant, limit: int = 20_000) -> int:
        count = 0
        for current, dirs, _files in os.walk(grant.path, topdown=True, followlinks=False):
            current_path = Path(current)
            safe_dirs: list[str] = []
            for name in dirs:
                child = current_path / name
                if name.startswith(".") or child.is_symlink() or not is_within(grant.path, child):
                    continue
                folder_id = hashlib.sha256(f"{grant.id}|{child}".casefold().encode()).hexdigest()[:24]
                self.db.add_folder(Folder(folder_id, grant.id, child, name))
                safe_dirs.append(name)
                count += 1
                if count >= limit:
                    dirs[:] = []
                    break
            dirs[:] = safe_dirs
        return count

    def save_text(self, request_id: str, filename: str, folder_id: str, text: str) -> Path:
        filename = normalize_filename(filename)
        if not is_safe_filename(filename):
            raise ValueError("invalid file name")
        folder = next((folder for folder in self.db.folders() if folder.id == folder_id), None)
        if folder is None:
            raise ValueError("folder not found")
        grant = next((grant for grant in self.db.grants() if grant.id == folder.grant_id), None)
        if grant is None or not is_within(grant.path, folder.path):
            raise ValueError("grant boundary")
        folder.path.mkdir(parents=True, exist_ok=True)
        target = folder.path / filename
        if target.exists():
            raise FileExistsError("destination exists")
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_text(text[:10_000_000], encoding="utf-8")
        try:
            temporary.replace(target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        self.db.record_save(SaveEvent(uuid.uuid4().hex, request_id, filename, folder_id, "saved", time.time()))
        return target

    def plan_move(self, source: Path, folder_id: str, conflict: str = "skip") -> OperationPlan:
        if not source.is_file():
            raise FileNotFoundError(source)
        folder = next((folder for folder in self.db.folders() if folder.id == folder_id), None)
        if folder is None:
            raise ValueError("folder not found")
        if not is_within(next(g.path for g in self.db.grants() if g.id == folder.grant_id), folder.path):
            raise ValueError("grant boundary")
        return OperationPlan(uuid.uuid4().hex, source, folder.path / source.name, file_hash(source), conflict, time.time() + 7 * 86400)

    def execute_move(self, plan: OperationPlan) -> OperationResult:
        if not plan.source.exists() or file_hash(plan.source) != plan.source_hash:
            return OperationResult(plan.operation_id, OperationState.CONFLICT, "source changed")
        if plan.target.exists() and plan.conflict == "skip":
            return OperationResult(plan.operation_id, OperationState.CONFLICT, "destination exists")
        target = plan.target
        if target.exists() and plan.conflict == "keep":
            target = target.with_name(f"{target.stem} (copy){target.suffix}")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            plan.source.replace(target)
        except OSError as error:
            if getattr(error, "winerror", None) not in {17} and getattr(error, "errno", None) not in {18}:
                return OperationResult(plan.operation_id, OperationState.FAILED, str(error))
            temporary = target.with_name(f".{target.name}.{plan.operation_id}.tmp")
            shutil.copy2(plan.source, temporary)
            if file_hash(temporary) != plan.source_hash:
                temporary.unlink(missing_ok=True)
                return OperationResult(plan.operation_id, OperationState.FAILED, "hash mismatch")
            temporary.replace(target)
            plan.source.unlink()
        self.db.connection.execute("INSERT OR REPLACE INTO operations VALUES (?, ?, ?, ?, ?, ?, ?)", (plan.operation_id, str(plan.source), str(target), plan.source_hash, OperationState.MOVED.value, time.time(), plan.undo_until))
        return OperationResult(plan.operation_id, OperationState.MOVED, "moved", True)

    def undo(self, operation_id: str) -> OperationResult:
        row = self.db.connection.execute("SELECT * FROM operations WHERE id=?", (operation_id,)).fetchone()
        if row is None or row["state"] != OperationState.MOVED.value or row["undo_until"] < time.time():
            return OperationResult(operation_id, OperationState.CONFLICT, "undo unavailable")
        source, target = Path(row["source"]), Path(row["target"])
        if source.exists() or not target.exists() or file_hash(target) != row["source_hash"]:
            return OperationResult(operation_id, OperationState.CONFLICT, "undo conflict")
        target.replace(source)
        self.db.connection.execute("UPDATE operations SET state=? WHERE id=?", (OperationState.UNDONE.value, operation_id))
        return OperationResult(operation_id, OperationState.UNDONE, "undone")

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class GrantKind(StrEnum):
    ROOT = "root"
    STAGING = "staging"
    EXCLUDE = "exclude"


class DecisionMode(StrEnum):
    SHOW = "show"
    PRESELECT = "preselect"
    ABSTAIN = "abstain"


class OperationState(StrEnum):
    PREPARED = "prepared"
    MOVED = "moved"
    UNDONE = "undone"
    FAILED = "failed"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True)
class Grant:
    id: str
    path: Path
    label: str
    kind: GrantKind


@dataclass(frozen=True, slots=True)
class Folder:
    id: str
    grant_id: str
    path: Path
    label: str
    pinned: bool = False


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    keyword: str
    extension: str
    folder_id: str
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class SaveRequest:
    request_id: str
    filename: str
    current_folder_id: str | None = None
    app: str | None = None
    current_file: Path | None = None
    preselect_opt_in: bool = False
    input_version: int = 1


@dataclass(frozen=True, slots=True)
class Recommendation:
    folder_id: str
    reason: str
    score: float
    source: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Suggestion:
    mode: DecisionMode
    reason_code: str
    recommendations: tuple[Recommendation, ...] = ()
    latency_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class SaveEvent:
    event_id: str
    request_id: str
    filename: str
    folder_id: str
    state: str
    created_at: float


@dataclass(frozen=True, slots=True)
class OperationPlan:
    operation_id: str
    source: Path
    target: Path
    source_hash: str
    conflict: str = "skip"
    undo_until: float = 0.0


@dataclass(frozen=True, slots=True)
class OperationResult:
    operation_id: str
    state: OperationState
    message: str
    undo_available: bool = False


@dataclass(slots=True)
class Settings:
    language: str = "zh"
    suggest_enabled: bool = True
    learn_enabled: bool = True
    preselect_enabled: bool = False
    organize_enabled: bool = False
    notify_enabled: bool = True
    retention_days: int = 30
    allowed_content_types: set[str] = field(default_factory=lambda: {"txt", "md", "csv", "json", "pdf"})

    def as_dict(self) -> dict[str, Any]:
        result = dict(self.__dict__)
        result["allowed_content_types"] = sorted(self.allowed_content_types)
        return result

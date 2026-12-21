from __future__ import annotations

from dataclasses import dataclass

from .db import Database
from .models import DecisionMode, Folder, Recommendation, SaveRequest, Suggestion
from .tokenizer import extension, is_generic_name, tokenize


@dataclass(frozen=True, slots=True)
class FolderEvidence:
    folder: Folder
    name_hits: tuple[str, ...]
    source: str
    score: float


class Recommender:
    def __init__(self, database: Database) -> None:
        self.db = database

    def suggest(self, request: SaveRequest) -> Suggestion:
        started = __import__("time").perf_counter()
        tokens = tokenize(request.filename)
        if is_generic_name(request.filename):
            return Suggestion(DecisionMode.ABSTAIN, "generic-name", latency_ms=(__import__("time").perf_counter() - started) * 1000)
        if not tokens:
            return Suggestion(DecisionMode.ABSTAIN, "weak-name", latency_ms=(__import__("time").perf_counter() - started) * 1000)
        folders = {folder.id: folder for folder in self.db.folders()}
        recent = self.db.recent_folder_ids()
        recent_position = {folder_id: index for index, folder_id in enumerate(recent)}
        rules = self.db.rules()
        evidence: list[FolderEvidence] = []
        for folder in folders.values():
            if folder.id == request.current_folder_id:
                continue
            label = folder.label.casefold()
            hits = tuple(token for token in tokens if token in label)
            matching_rule = next((r for r in rules if r.enabled and r.folder_id == folder.id and r.keyword.casefold() in request.filename.casefold() and (not r.extension or r.extension == extension(request.filename))), None)
            if not hits and matching_rule is None:
                continue
            score = len(hits) / max(len(tokens), 1) * 0.65
            if matching_rule:
                score += 0.45
            count = self.db.folder_save_count(folder.id, __import__("time").time() - 30 * 86400)
            score += min(count * 0.012, 0.08)
            if folder.id in recent_position:
                score += max(0.0, 0.07 * (20 - recent_position[folder.id]) / 20)
            if folder.pinned:
                score += 0.04
            evidence.append(FolderEvidence(folder, hits, "rule" if matching_rule else "name", score))
        evidence.sort(key=lambda item: (-item.score, str(item.folder.path).casefold()))
        if not evidence:
            return Suggestion(DecisionMode.ABSTAIN, "no-evidence", latency_ms=(__import__("time").perf_counter() - started) * 1000)
        best = evidence[0]
        margin = best.score - (evidence[1].score if len(evidence) > 1 else 0)
        if not best.name_hits or best.score < 0.52 or (len(evidence) > 1 and margin < 0.05):
            return Suggestion(DecisionMode.ABSTAIN, "insufficient-confidence", latency_ms=(__import__("time").perf_counter() - started) * 1000)
        recommendations = tuple(Recommendation(item.folder.id, "启用规则匹配" if item.source == "rule" else f"名称匹配：{'、'.join(item.name_hits[:3])}", item.score, item.source, item.name_hits) for item in evidence[:3])
        mode = DecisionMode.PRESELECT if request.preselect_opt_in else DecisionMode.SHOW
        return Suggestion(mode, "matched", recommendations, (__import__("time").perf_counter() - started) * 1000)

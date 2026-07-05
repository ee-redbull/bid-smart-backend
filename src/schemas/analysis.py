"""数据模型 — 请求/响应 + 内部 analysis dataclass。"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── API 请求模型 ──


class AnalyzeRequest(BaseModel):
    announcement_id: int
    dry_run: bool = False


class BatchAnalyzeRequest(BaseModel):
    limit: int = 50
    workers: int = 3
    dry_run: bool = False
    ids: Optional[List[int]] = None


class AnalyzeResult(BaseModel):
    success: bool
    error: Optional[str] = None
    data: Optional[dict] = None


class TaskStatusResponse(BaseModel):
    running: bool
    enabled: bool
    cron: str
    last_run: Optional[str] = None
    total_processed: int = 0
    last_error: Optional[str] = None


class TaskRunRequest(BaseModel):
    dry_run: bool = False
    limit: Optional[int] = None
    ids: Optional[List[int]] = None


# ── 内部 dataclass ──


@dataclass
class AnalysisPayload:
    announcement_id: int
    announcement_title: Optional[str]
    announcement_purchaser: Optional[str]
    announcement_industry: Optional[str]
    announcement_amount: Optional[float]
    data_source_count: int
    cross_industry: bool
    match_summary: dict
    match_priority: str
    match_words: list[str]
    stats: dict
    top_winners: list[dict]
    competitors: list[dict]
    predictions: dict
    recommendation: dict
    decision_basis: dict
    model: str = ""
    analyzed_at: str = ""
    errors: list[dict] = field(default_factory=list)

    def to_json_dict(self) -> dict:
        d = asdict(self)
        d.pop("errors", None)
        return d

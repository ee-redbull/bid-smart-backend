"""核心抽象端口 — Repository / LLMProvider / MatchStrategy / PipelineStep 四个协议。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable


# ── Repository 端口 ──


class AnnouncementRepository(ABC):
    @abstractmethod
    def get_by_id(self, ann_id: int) -> Optional["Announcement"]: ...
    @abstractmethod
    def list_ids(self, limit: int = 50) -> list[int]: ...
    @abstractmethod
    def get_amount(self, ann_id: int) -> Optional[float]: ...
    @abstractmethod
    def list_unanalyzed(
        self, limit: int = 50, industry: str = "", analysis_type: str = "historical_match"
    ) -> list[int]: ...


@dataclass
class ResultCriteria:
    purchaser: Optional[str] = None
    industry: Optional[str] = None
    city: Optional[str] = None
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    keywords: list[str] = field(default_factory=list)
    exclude_purchaser: Optional[str] = None
    limit: int = 100
    order_by: str = "bid_opening_time DESC"


class ResultRepository(ABC):
    @abstractmethod
    def find(self, criteria: ResultCriteria) -> list["BidResult"]: ...
    @abstractmethod
    def count(self, criteria: ResultCriteria) -> int: ...


class AnalysisRepository(ABC):
    @abstractmethod
    def save(self, analysis: "AnalysisPayload") -> int: ...
    @abstractmethod
    def save_payload(
        self, source_type: str, source_id: int, analysis_type: str, payload: dict, model: str = ""
    ) -> int: ...
    @abstractmethod
    def get_by_source(
        self, source_type: str, source_id: int, analysis_type: str
    ) -> Optional[dict]: ...
    @abstractmethod
    def exists(self, source_type: str, source_id: int, analysis_type: str) -> bool: ...


# ── LLM Provider 端口 ──


class LLMProvider(ABC):
    @abstractmethod
    def analyze(
        self, announcement, stats: dict, top_winners: list[dict], match_summary: dict,
    ) -> tuple[Optional[dict], Optional[str]]: ...

    async def analyze_async(
        self, announcement, stats: dict, top_winners: list[dict], match_summary: dict,
    ) -> tuple[Optional[dict], Optional[str]]:
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.analyze, announcement, stats, top_winners, match_summary
        )


# ── Match Strategy 端口 ──


@dataclass
class MatchContext:
    announcement: "Announcement"
    keywords: list[str] = field(default_factory=list)
    clean_keywords: list[str] = field(default_factory=list)
    amount_range: tuple[float, float] = (0.3, 3.0)
    limit: int = 50


@dataclass
class MatchResult:
    priority: str
    rows: list["BidResult"]
    is_cross_industry: bool = False


@runtime_checkable
class MatchStrategy(Protocol):
    priority: str
    label: str

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]: ...


# ── Pipeline 端口 ──


@dataclass
class PipelineError:
    step: str
    message: str
    exception: Optional[Exception] = None


@dataclass
class PipelineContext:
    announcement: "Announcement"
    match_result: Optional[MatchResult] = None
    keywords: list[str] = field(default_factory=list)
    clean_keywords: list[str] = field(default_factory=list)
    match_summary: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    llm_output: Optional[dict] = None
    analysis_payload: Optional[dict] = None
    errors: list[PipelineError] = field(default_factory=list)
    correlation_id: str = ""


@dataclass
class PipelineDeps:
    announcement_repo: AnnouncementRepository
    result_repo: ResultRepository
    analysis_repo: AnalysisRepository
    llm_provider: LLMProvider
    match_orchestrator: "MatchOrchestrator"
    logger: object


@runtime_checkable
class PipelineStep(Protocol):
    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext: ...

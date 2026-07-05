"""依赖注入 — 集中管理所有依赖的构建。"""
from __future__ import annotations

from src.conf.log_config import setup_logging
from src.conf.settings import settings
from src.core.ports import PipelineDeps
from src.core.match import (
    MatchOrchestrator,
    PurchaserSameIndustryAmountStrategy,
    PurchaserSameIndustryStrategy,
    PurchaserCrossStrategy,
    IndustryKeywordsStrategy,
    SameCleanItemStrategy,
    IndustrySameCityStrategy,
    CrossIndustryStrategy,
)
from src.core.service import AnalysisService
from src.db.connection import ConnectionManager
from src.db.repositories import (
    SqliteAnnouncementRepository,
    SqliteResultRepository,
    SqliteAnalysisRepository,
)
from src.external.llm import create_llm_provider


# 单例
_pipeline_deps: PipelineDeps | None = None
_analysis_service: AnalysisService | None = None


def get_pipeline_deps() -> PipelineDeps:
    """构建并缓存 PipelineDeps。"""
    global _pipeline_deps
    if _pipeline_deps is not None:
        return _pipeline_deps

    cm = ConnectionManager(settings.db_path)
    ann_repo = SqliteAnnouncementRepository(cm)
    result_repo = SqliteResultRepository(cm)
    analysis_repo = SqliteAnalysisRepository(cm)
    llm = create_llm_provider()

    logger = setup_logging(settings)

    orchestrator = MatchOrchestrator([
        PurchaserSameIndustryAmountStrategy(),
        PurchaserSameIndustryStrategy(),
        PurchaserCrossStrategy(),
        IndustryKeywordsStrategy(),
        SameCleanItemStrategy(),
        IndustrySameCityStrategy(),
        CrossIndustryStrategy(),
    ])

    _pipeline_deps = PipelineDeps(
        announcement_repo=ann_repo,
        result_repo=result_repo,
        analysis_repo=analysis_repo,
        llm_provider=llm,
        match_orchestrator=orchestrator,
        logger=logger,
    )
    return _pipeline_deps


def get_analysis_service() -> AnalysisService:
    """获取 AnalysisService 单例。"""
    global _analysis_service
    if _analysis_service is None:
        deps = get_pipeline_deps()
        _analysis_service = AnalysisService(deps)
    return _analysis_service

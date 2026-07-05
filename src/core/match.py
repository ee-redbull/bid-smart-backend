"""匹配策略 — 7 个匹配层，每层一个策略类。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.core.ports import MatchContext, MatchResult, ResultRepository, ResultCriteria


def dynamic_amount_range(ann_amount: Optional[float]) -> tuple[float, float]:
    if ann_amount is None or ann_amount <= 0:
        return 0.3, 3.0
    if ann_amount >= 100:
        return 0.7, 1.5
    if ann_amount >= 10:
        return 0.5, 2.0
    return 0.3, 3.0


class PurchaserSameIndustryAmountStrategy:
    priority = "purchaser_same_industry_amount"
    label = "1级·同单位+同行业+金额相近"

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if not ann.purchaser or not ann.industry:
            return None
        if not ann.amount or ann.amount <= 0:
            return None
        lo, hi = ctx.amount_range
        criteria = ResultCriteria(
            purchaser=ann.purchaser,
            industry=ann.industry,
            min_amount=ann.amount * lo,
            max_amount=ann.amount * hi,
            limit=ctx.limit * 10,
        )
        rows = repo.find(criteria)
        if not rows:
            return None
        return MatchResult(priority=self.priority, rows=rows)


class PurchaserSameIndustryStrategy:
    priority = "purchaser_same_industry"
    label = "2级·同单位+同行业"

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if not ann.purchaser or not ann.industry:
            return None
        criteria = ResultCriteria(
            purchaser=ann.purchaser,
            industry=ann.industry,
            limit=ctx.limit * 10,
        )
        rows = repo.find(criteria)
        if not rows:
            return None
        return MatchResult(priority=self.priority, rows=rows)


class PurchaserCrossStrategy:
    priority = "purchaser_cross"
    label = "3级·同单位(不限行业)"

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if not ann.purchaser:
            return None
        criteria = ResultCriteria(purchaser=ann.purchaser, limit=ctx.limit * 10)
        rows = repo.find(criteria)
        if not rows:
            return None
        cross_industry = ann.industry != "医卫康养"
        return MatchResult(priority=self.priority, rows=rows, is_cross_industry=cross_industry)


class IndustryKeywordsStrategy:
    priority = "industry_keywords"
    label = "4级·同行业+同城市关键词"

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if not ann.industry or not ctx.keywords:
            return None
        criteria = ResultCriteria(
            industry=ann.industry,
            city=ann.city,
            keywords=ctx.keywords[:5],
            limit=ctx.limit * 10,
        )
        rows = repo.find(criteria)
        if not rows:
            return None
        return MatchResult(priority=self.priority, rows=rows)


@dataclass
class SameCleanItemStrategy:
    priority = "same_clean_item_industry_amount"
    label = "5级·同项目类型+同行业+金额相近"
    min_accepted_count: int = 4

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if not ann.purchaser or not ann.industry or not ctx.clean_keywords:
            return None
        criteria = ResultCriteria(
            industry=ann.industry,
            exclude_purchaser=ann.purchaser,
            keywords=ctx.clean_keywords[:5],
            limit=ctx.limit * 10,
        )
        if ann.amount and ann.amount > 0:
            lo, hi = ctx.amount_range
            criteria.min_amount = ann.amount * lo
            criteria.max_amount = ann.amount * hi
        rows = repo.find(criteria)
        if not rows or len(rows) < self.min_accepted_count:
            return None
        return MatchResult(priority=self.priority, rows=rows)


class IndustrySameCityStrategy:
    priority = "industry_same_city"
    label = "6级·医卫兑底"
    required_industry = "医卫康养"

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if ann.industry != self.required_industry or not ann.city:
            return None
        criteria = ResultCriteria(
            industry=ann.industry,
            city=ann.city,
            limit=ctx.limit * 10,
        )
        rows = repo.find(criteria)
        if not rows:
            return None
        return MatchResult(priority=self.priority, rows=rows)


class CrossIndustryStrategy:
    priority = "cross_industry"
    label = "7级·跨行业兑底"

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        ann = ctx.announcement
        if ann.industry == "医卫康养" or not ctx.keywords:
            return None
        criteria = ResultCriteria(
            keywords=ctx.keywords[:5],
            limit=ctx.limit * 10,
        )
        rows = repo.find(criteria)
        if not rows:
            return None
        return MatchResult(priority=self.priority, rows=rows, is_cross_industry=True)


class MatchOrchestrator:
    """按配置顺序依次尝试策略，首个命中即返回。"""

    def __init__(self, strategies: list):
        self._strategies = strategies

    def match(self, ctx: MatchContext, repo: ResultRepository) -> Optional[MatchResult]:
        for strategy in self._strategies:
            result = strategy.match(ctx, repo)
            if result is not None and result.rows:
                if ctx.keywords and len(result.rows) > 1:
                    result.rows = _score_and_sort(result.rows, ctx.keywords, ctx.limit)
                else:
                    result.rows = result.rows[: ctx.limit]
                return result
        return None


def _score_and_sort(rows, words: list[str], limit: int):
    key_words = words[:5]
    scored = []
    for r in rows:
        t = (r.title or "") + " " + (r.project_no or "") + " " + (r.client_name or "")
        score = sum(1 for w in key_words if w in t)
        scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    return [r for _, r in scored[:limit]]


def create_orchestrator() -> MatchOrchestrator:
    """创建默认 7 策略编排器。"""
    return MatchOrchestrator([
        PurchaserSameIndustryAmountStrategy(),
        PurchaserSameIndustryStrategy(),
        PurchaserCrossStrategy(),
        IndustryKeywordsStrategy(),
        SameCleanItemStrategy(),
        IndustrySameCityStrategy(),
        CrossIndustryStrategy(),
    ])


def match_announcement(
    announcement, repo: ResultRepository,
    keywords: Optional[list[str]] = None,
    clean_keywords: Optional[list[str]] = None,
) -> tuple[Optional[MatchContext], Optional[object]]:
    """执行全量匹配，返回 (MatchContext, MatchResult)。快捷方法。"""
    if keywords is None:
        keywords = extract_ngram_keywords(announcement.title, announcement.purchaser, announcement.city)
    if clean_keywords is None and announcement.purchaser and announcement.industry and announcement.title:
        cleaned = clean_title_for_match(announcement.title, announcement.purchaser)
        clean_keywords = extract_item_keywords(cleaned, limit=5)

    ctx = MatchContext(
        announcement=announcement,
        keywords=keywords,
        clean_keywords=clean_keywords or [],
        amount_range=dynamic_amount_range(announcement.amount),
        limit=50,
    )
    orchestrator = create_orchestrator()
    result = orchestrator.match(ctx, repo)
    return ctx, result

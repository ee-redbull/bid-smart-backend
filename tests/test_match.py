"""测试 — 匹配策略（单元测试，不依赖 DB）。"""
from __future__ import annotations

from unittest.mock import MagicMock

from src.core.ports import MatchContext, MatchResult, ResultCriteria
from src.core.match import (
    dynamic_amount_range,
    PurchaserSameIndustryAmountStrategy,
    CrossIndustryStrategy,
    MatchOrchestrator,
)
from src.schemas.announcement import Announcement


def _make_ann(**kw) -> Announcement:
    defaults = dict(id=1, title="test", purchaser="测试医院", city="南昌",
                    industry="医卫康养", category="服务", amount=100.0,
                    ceiling_price=None, publish_date="2026-01-01", project_no="P001")
    defaults.update(kw)
    return Announcement(**defaults)


def test_dynamic_amount_range():
    assert dynamic_amount_range(None) == (0.3, 3.0)
    assert dynamic_amount_range(0) == (0.3, 3.0)
    assert dynamic_amount_range(200) == (0.7, 1.5)
    assert dynamic_amount_range(50) == (0.5, 2.0)
    assert dynamic_amount_range(5) == (0.3, 3.0)


def test_purchaser_same_industry_amount_strategy_no_match():
    """无对应采购人时返回 None。"""
    ann = _make_ann(purchaser=None)
    ctx = MatchContext(announcement=ann, amount_range=(0.7, 1.5))
    repo = MagicMock()
    repo.find.return_value = []
    result = PurchaserSameIndustryAmountStrategy().match(ctx, repo)
    assert result is None


def test_cross_industry_skips_medical():
    """医卫康养行业不参与跨行业兑底。"""
    ann = _make_ann(industry="医卫康养")
    ctx = MatchContext(announcement=ann, keywords=["电梯"])
    result = CrossIndustryStrategy().match(ctx, MagicMock())
    assert result is None


def test_match_orchestrator_all_fail():
    """所有策略返回 None 时编排器应返回 None。"""
    ann = _make_ann(purchaser=None, industry=None)
    ctx = MatchContext(announcement=ann)
    repo = MagicMock()
    repo.find.return_value = []
    orchestrator = MatchOrchestrator([
        PurchaserSameIndustryAmountStrategy(),
    ])
    result = orchestrator.match(ctx, repo)
    assert result is None

"""测试 — 铁规业务规则。"""
from __future__ import annotations

from src.core.rules import (
    enforce_worth_chasing_not_null,
    enforce_pricing_rules,
    build_decision_basis,
    MATCH_LAYER_LABELS,
)


class FakeAnn:
    amount = 100.0
    ceiling_price = 95.0


class FakeAnnNoPrice:
    amount = 100.0
    ceiling_price = None


def test_enforce_worth_chasing_keeps_true():
    """已有决策时不应覆盖。"""
    rec = {"is_worth_chasing": True, "risk_level": "低风险", "reason": "充分竞争"}
    result = enforce_worth_chasing_not_null(rec, {"priority": "purchaser_same_industry"}, {"data_source_count": 5})
    assert result["is_worth_chasing"] is True


def test_enforce_worth_chasing_fills_null():
    """is_worth_chasing 为 null 时应兜底为 false。"""
    rec = {"is_worth_chasing": None}
    result = enforce_worth_chasing_not_null(rec, {"priority": "none"}, {"data_source_count": 0})
    assert result["is_worth_chasing"] is False
    assert result["risk_level"] == "极高风险"


def test_enforce_pricing_rules_uses_discount():
    """有折扣率时，金额 = base × avg_discount。"""
    payload = {"predictions": {}}
    stats = {"avg_discount_rate": 0.85}
    enforce_pricing_rules(FakeAnn(), payload, stats)
    assert payload["predictions"]["expected_winning_amount"] == round(95.0 * 0.85, 2)


def test_enforce_pricing_rules_fallback():
    """无折扣率时用 0.9 兜底。"""
    payload = {"predictions": {}}
    enforce_pricing_rules(FakeAnnNoPrice(), payload, {})
    assert payload["predictions"]["expected_winning_amount_range"] is not None


def test_build_decision_basis():
    basis = build_decision_basis(
        {"priority": "purchaser_same_industry"},
        {"data_source_count": 5, "avg_discount_rate": 0.8, "median_winning_amount": 80.0,
         "discount_rate_above_70_pct": 3, "discount_rate_below_70_pct": 2},
        {"is_worth_chasing": True},
        [{"name": "A", "is_strong_competitor": True}, {"name": "B", "is_strong_competitor": False}],
    )
    assert basis["match_layer"] == "purchaser_same_industry"
    assert basis["strong_competitor_count"] == 1
    assert basis["avg_discount_rate_pct"] == "80.0%"


def test_match_layer_labels():
    assert MATCH_LAYER_LABELS["none"] == "兑底·无有效匹配"
    assert MATCH_LAYER_LABELS["cross_industry"] == "4级·跨行业兑底"

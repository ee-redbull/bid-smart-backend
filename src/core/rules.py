"""铁规 — 纯函数业务规则。

1. is_worth_chasing 不能为 null
2. expected_winning_amount 不能超过预算/限价
3. expected_discount_rate_range 不能为 null
"""
from __future__ import annotations

from typing import Optional

MATCH_LAYER_LABELS: dict[str, str] = {
    "purchaser_same_industry_amount": "1级·同单位+同行业+金额相近",
    "purchaser_same_industry": "2级·同单位+同行业",
    "same_clean_item_industry_amount": "2.5级·同项目类型+同行业+金额相近",
    "purchaser_cross": "2.2级·同单位(不限行业)",
    "industry_keywords": "3级·同行业+同城市关键词",
    "industry_same_city": "2.7级·医卫兑底",
    "cross_industry": "4级·跨行业兑底",
    "none": "兑底·无有效匹配",
}


def enforce_worth_chasing_not_null(
    recommendation: dict,
    match_summary: dict,
    stats: dict,
) -> dict:
    """确保 is_worth_chasing 不为 null。"""
    data_count = stats.get("data_source_count", 0)
    priority = match_summary.get("priority", "none")
    rec = dict(recommendation)

    if rec.get("is_worth_chasing") is not None:
        return rec

    rec["is_worth_chasing"] = False
    if data_count < 3 or priority in ("none", "cross_industry"):
        rec["risk_level"] = "极高风险" if priority == "none" else "高风险"
        if not rec.get("reason"):
            rec["reason"] = (
                f"无历史中标数据{'（新医院）' if priority == 'none' else '（跨行业）'}, 建议谨慎参与"
            )
    else:
        rec["risk_level"] = "高风险"
        if not rec.get("reason"):
            rec["reason"] = "LLM 判断不确定，老曾原则：不确定 = 不建议冲"
    return rec


def enforce_pricing_rules(ann, payload: dict, stats: dict) -> None:
    """金额/折扣率兑底 (原地修改 payload["predictions"])。"""
    ann_amount = getattr(ann, "amount", None)
    ceiling_price = getattr(ann, "ceiling_price", None)
    base_price = ceiling_price if (ceiling_price and ceiling_price > 0) else ann_amount
    base_price_source = (
        "ceiling_price" if (ceiling_price and ceiling_price > 0)
        else ("amount" if ann_amount else None)
    )

    pred = payload.setdefault("predictions", {})
    avg_dr = stats.get("avg_discount_rate")
    min_dr = stats.get("min_discount_rate")
    max_dr = stats.get("max_discount_rate")
    use_dr = avg_dr

    if base_price and base_price > 0 and use_dr is not None:
        pred["expected_winning_amount"] = round(base_price * use_dr, 2)
    elif pred.get("expected_winning_amount") is None:
        if base_price:
            pred["expected_winning_amount"] = round(base_price * 0.9, 2)
        else:
            pred["expected_winning_amount"] = 0.0

    if base_price and base_price > 0 and pred["expected_winning_amount"] > base_price:
        pred["expected_winning_amount"] = round(base_price * (use_dr or 0.9), 2)

    if base_price and base_price > 0 and min_dr is not None and max_dr is not None:
        lo = round(base_price * min_dr, 2)
        hi = min(round(base_price * max_dr, 2), base_price)
        pred["expected_winning_amount_range"] = [lo, hi]
    elif not pred.get("expected_winning_amount_range") or pred["expected_winning_amount_range"] in ([None, None], None):
        if base_price:
            lo = round(base_price * 0.7, 2)
            hi = round(base_price * 0.95, 2)
        else:
            lo = pred["expected_winning_amount"] * 0.8
            hi = pred["expected_winning_amount"] * 1.1
        pred["expected_winning_amount_range"] = [round(lo, 2), round(hi, 2)]

    if not pred.get("expected_discount_rate_range") or pred["expected_discount_rate_range"] in ([None, None], None):
        if min_dr is not None and max_dr is not None:
            pred["expected_discount_rate_range"] = [round(min_dr, 4), round(max_dr, 4)]
        elif avg_dr is not None:
            pred["expected_discount_rate_range"] = [
                round(max(0.0, avg_dr - 0.1), 4),
                round(min(1.0, avg_dr + 0.1), 4),
            ]
        else:
            pred["expected_discount_rate_range"] = [0.70, 0.95]

    pred["base_price"] = base_price
    pred["base_price_source"] = base_price_source
    pred["ceiling_price"] = ceiling_price


def build_decision_basis(
    match_summary: dict,
    stats: dict,
    recommendation: dict,
    competitors: list[dict],
) -> dict:
    """构建决策溯源面板。"""
    strong_n = sum(1 for c in competitors if c.get("is_strong_competitor"))
    dr = stats.get("avg_discount_rate")
    disc_pct = f"{dr*100:.1f}%" if dr is not None else "—"
    priority = match_summary.get("priority", "none")

    return {
        "match_layer": priority,
        "match_layer_label": MATCH_LAYER_LABELS.get(priority, "未知"),
        "sample_size": stats.get("data_source_count", 0),
        "strong_competitor_count": strong_n,
        "avg_discount_rate_pct": disc_pct,
        "median_winning_amount": stats.get("median_winning_amount"),
        "is_new_purchaser": priority in ("none",) and match_summary.get("same_purchaser", 0) == 0,
        "fallback_applied": recommendation.get("is_worth_chasing") is False
        and (recommendation.get("reason", "").startswith("无历史中标数据")),
        "thresholds": {
            "discount_above_70": stats.get("discount_rate_above_70_pct", 0),
            "discount_below_70": stats.get("discount_rate_below_70_pct", 0),
        },
    }

"""测试 — 统计计算。"""
from __future__ import annotations

from src.core.stats import compute_stats


def _row(id, client, title, amount, discount, winner, pno, time, industry):
    return (id, client, title, amount, discount, winner, pno, time, industry)


def test_compute_stats_empty():
    stats = compute_stats([])
    # data_source_count is added by StatsStep in pipeline, not by compute_stats
    assert stats.get("data_source_count") is None
    assert stats["top_winners"] == []


def test_compute_stats_single_row():
    rows = [_row(1, "医院A", "项目X", 100.0, 0.85, "供应商甲", "P001", "2026-01-01", "医卫康养")]
    stats = compute_stats(rows)
    assert stats["avg_winning_amount"] == 100.0
    assert stats["avg_discount_rate"] == 0.85
    assert len(stats["top_winners"]) == 1
    assert stats["top_winners"][0]["name"] == "供应商甲"
    assert stats["top_winners"][0]["count"] == 1


def test_compute_stats_multi_winners():
    rows = [
        _row(1, "医院A", "项目X", 100.0, 0.85, "供应商甲", "P001", "2026-01-01", "医卫康养"),
        _row(2, "医院A", "项目Y", 95.0, 0.80, "供应商甲", "P002", "2026-02-01", "医卫康养"),
        _row(3, "医院A", "项目Z", 80.0, 0.90, "供应商乙", "P003", "2026-03-01", "医卫康养"),
    ]
    stats = compute_stats(rows)
    assert stats["avg_winning_amount"] == round((100 + 95 + 80) / 3, 2)
    # Top winners: 供应商甲 has 2 wins, 乙 has 1
    assert len(stats["top_winners"]) == 2
    assert stats["top_winners"][0]["name"] == "供应商甲"
    assert stats["top_winners"][0]["count"] == 2
    assert stats["top_winners"][1]["name"] == "供应商乙"
    assert stats["top_winners"][1]["count"] == 1

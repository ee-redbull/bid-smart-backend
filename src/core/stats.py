"""统计计算 — 金额/折扣率统计 + Top 中标商提取。"""
from __future__ import annotations

from statistics import mean, median, stdev


def compute_stats(rows: list[tuple]) -> dict:
    """从匹配结果计算 stats + top_winners。
    Row: (id, client_name, title, winning_amount, discount_rate, winner, project_no, bid_opening_time, industry)
    """
    amounts = [r[3] for r in rows if r[3] is not None]
    discounts = [r[4] for r in rows if r[4] is not None and 0 <= r[4] <= 1]

    stats: dict = {
        "avg_winning_amount": round(mean(amounts), 2) if amounts else None,
        "median_winning_amount": round(median(amounts), 2) if amounts else None,
        "min_winning_amount": round(min(amounts), 2) if amounts else None,
        "max_winning_amount": round(max(amounts), 2) if amounts else None,
        "std_winning_amount": round(stdev(amounts), 2) if len(amounts) >= 2 else None,
        "avg_discount_rate": round(mean(discounts), 4) if discounts else None,
        "median_discount_rate": round(median(discounts), 4) if discounts else None,
        "min_discount_rate": round(min(discounts), 4) if discounts else None,
        "max_discount_rate": round(max(discounts), 4) if discounts else None,
        "discount_rate_above_70_pct": sum(1 for d in discounts if d > 0.7),
        "discount_rate_below_70_pct": sum(1 for d in discounts if d <= 0.7),
    }

    # Top winners
    winner_stats: dict = {}
    for r in rows:
        w, a, rid = r[5], r[3], r[0]
        if not w:
            continue
        if w not in winner_stats:
            winner_stats[w] = {"count": 0, "total": 0.0, "amounts": [], "discounts": [], "result_ids": []}
        winner_stats[w]["count"] += 1
        winner_stats[w]["result_ids"].append(rid)
        if a:
            winner_stats[w]["total"] += a
            winner_stats[w]["amounts"].append(a)
        d = r[4]
        if d is not None and 0 <= d <= 1:
            winner_stats[w]["discounts"].append(d)

    n_total = len(rows) or 1
    top_winners = []
    for name, s in sorted(winner_stats.items(), key=lambda x: -x[1]["count"])[:5]:
        top_winners.append({
            "name": name,
            "count": s["count"],
            "win_rate": round(s["count"] / n_total, 3),
            "total_amount": round(s["total"], 2),
            "avg_amount": round(mean(s["amounts"]), 2) if s["amounts"] else None,
            "avg_discount_rate": round(mean(s["discounts"]), 4) if s["discounts"] else None,
            "result_ids": s["result_ids"][:20],
        })

    stats["top_winners"] = top_winners
    return stats

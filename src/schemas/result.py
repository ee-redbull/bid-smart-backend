"""数据模型 — BidResult dataclass。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class BidResult:
    id: int
    client_name: Optional[str]
    industry: Optional[str]
    category: Optional[str]
    project_no: Optional[str]
    bid_opening_time: Optional[str]
    title: Optional[str]
    ceiling_price: Optional[float]
    winning_amount: Optional[float]
    discount_rate: Optional[float]
    winner: Optional[str]
    source_url: Optional[str]
    fetched_at: Optional[str]
    city: Optional[str]

    @classmethod
    def from_db(cls, row: tuple) -> "BidResult":
        """Row: (id, client_name, title, winning_amount, discount_rate, winner, project_no, bid_opening_time, industry)"""
        return cls(
            id=row[0],
            client_name=row[1],
            title=row[2],
            winning_amount=row[3],
            discount_rate=row[4],
            winner=row[5],
            project_no=row[6],
            bid_opening_time=row[7],
            industry=row[8],
            category=None,
            ceiling_price=None,
            source_url=None,
            fetched_at=None,
            city=None,
        )

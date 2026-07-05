"""数据模型 — Announcement dataclass。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Announcement:
    id: int
    title: Optional[str]
    purchaser: Optional[str]
    city: Optional[str]
    industry: Optional[str]
    category: Optional[str]
    amount: Optional[float]
    ceiling_price: Optional[float]
    publish_date: Optional[str]
    project_no: Optional[str]
    purchaser_address: Optional[str] = None
    purchaser_contact: Optional[str] = None

    @classmethod
    def from_db(cls, row: tuple) -> "Announcement":
        return cls(
            id=row[0],
            title=row[1],
            purchaser=row[2],
            city=row[3],
            industry=row[4],
            category=row[5],
            amount=row[6],
            ceiling_price=row[7],
            publish_date=row[8],
            project_no=row[9],
        )

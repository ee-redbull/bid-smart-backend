"""Repository 实现 — AnnouncementRepository / ResultRepository / AnalysisRepository。"""
from __future__ import annotations

import json
import time
from typing import Optional

from src.db.connection import ConnectionManager
from src.core.ports import (
    AnnouncementRepository,
    ResultRepository,
    AnalysisRepository,
    ResultCriteria,
)
from src.schemas.announcement import Announcement
from src.schemas.result import BidResult


class SqliteAnnouncementRepository(AnnouncementRepository):
    """公告仓库。"""

    def __init__(self, cm: ConnectionManager):
        self._cm = cm

    def get_by_id(self, ann_id: int) -> Optional[Announcement]:
        with self._cm.sync_connection() as conn:
            row = conn.execute(
                "SELECT id, title, purchaser, city, industry, category, "
                "amount, ceiling_price, publish_date, project_no "
                "FROM announcements WHERE id = ?",
                (ann_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_announcement(row)

    def list_ids(self, limit: int = 50) -> list[int]:
        with self._cm.sync_connection() as conn:
            rows = conn.execute(
                "SELECT id FROM announcements ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [r[0] for r in rows]

    def get_amount(self, ann_id: int) -> Optional[float]:
        with self._cm.sync_connection() as conn:
            row = conn.execute(
                "SELECT amount FROM announcements WHERE id = ? AND amount > 0",
                (ann_id,),
            ).fetchone()
            if row and row[0]:
                return float(row[0])
            return None

    def list_unanalyzed(
        self, limit: int = 50, industry: str = "", analysis_type: str = "historical_match"
    ) -> list[int]:
        """列出未分析的公告 ID。"""
        with self._cm.sync_connection() as conn:
            sql = (
                "SELECT a.id FROM announcements a "
                "WHERE NOT EXISTS ("
                "  SELECT 1 FROM analyses "
                "  WHERE source_type='announcement' AND source_id=a.id "
                "  AND analysis_type=?"
                ")"
            )
            params: list = [analysis_type]
            if industry:
                sql += " AND a.industry = ?"
                params.append(industry)
            sql += " ORDER BY a.id DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return [r[0] for r in rows]

    @staticmethod
    def _row_to_announcement(row) -> Announcement:
        return Announcement(
            id=row["id"],
            title=row["title"],
            purchaser=row["purchaser"],
            city=row["city"],
            industry=row["industry"],
            category=row["category"],
            amount=row["amount"],
            ceiling_price=row["ceiling_price"],
            publish_date=row["publish_date"],
            project_no=row["project_no"],
        )


class SqliteResultRepository(ResultRepository):
    """中标结果仓库 — 用 ResultCriteria 替代 ad-hoc SQL。"""

    COLUMNS = (
        "id, client_name, title, winning_amount, discount_rate, "
        "winner, project_no, bid_opening_time, industry"
    )

    def __init__(self, cm: ConnectionManager):
        self._cm = cm

    def find(self, criteria: ResultCriteria) -> list[BidResult]:
        with self._cm.sync_connection() as conn:
            sql, params = self._build_query(criteria)
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_bid_result(r) for r in rows]

    def count(self, criteria: ResultCriteria) -> int:
        with self._cm.sync_connection() as conn:
            where_clauses, params = self._build_where(criteria)
            sql = "SELECT COUNT(*) FROM results"
            if where_clauses:
                sql += " WHERE " + " AND ".join(where_clauses)
            row = conn.execute(sql, params).fetchone()
            return row[0] if row else 0

    def _build_query(self, criteria: ResultCriteria) -> tuple[str, list]:
        where_clauses, params = self._build_where(criteria)
        sql = f"SELECT {self.COLUMNS} FROM results"
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        sql += f" ORDER BY {criteria.order_by} LIMIT ?"
        params.append(criteria.limit)
        return sql, params

    def _build_where(self, criteria: ResultCriteria) -> tuple[list[str], list]:
        clauses: list[str] = []
        params: list = []

        if criteria.purchaser:
            clauses.append("client_name = ?")
            params.append(criteria.purchaser)

        if criteria.industry:
            clauses.append("industry = ?")
            params.append(criteria.industry)

        if criteria.city:
            clauses.append("(city = ? OR city LIKE ?)")
            params.extend([criteria.city, f"{criteria.city}%"])

        if criteria.min_amount is not None:
            clauses.append("winning_amount >= ?")
            params.append(criteria.min_amount)

        if criteria.max_amount is not None:
            clauses.append("winning_amount <= ?")
            params.append(criteria.max_amount)

        if criteria.exclude_purchaser:
            clauses.append("client_name != ?")
            params.append(criteria.exclude_purchaser)

        if criteria.keywords:
            kw_clauses = []
            for w in criteria.keywords:
                kw_clauses.append(
                    "(title LIKE ? OR winner LIKE ? OR client_name LIKE ?)"
                )
                params.extend([f"%{w}%", f"%{w}%", f"%{w}%"])
            if kw_clauses:
                clauses.append("(" + " OR ".join(kw_clauses) + ")")

        return clauses, params

    @staticmethod
    def _row_to_bid_result(row) -> BidResult:
        return BidResult.from_db((
            row["id"],
            row["client_name"],
            row["title"],
            row["winning_amount"],
            row["discount_rate"],
            row["winner"],
            row["project_no"],
            row["bid_opening_time"],
            row["industry"],
        ))


class SqliteAnalysisRepository(AnalysisRepository):
    """分析结果仓库。"""

    def __init__(self, cm: ConnectionManager):
        self._cm = cm

    def save(self, analysis) -> int:
        with self._cm.sync_connection() as conn:
            cur = conn.execute(
                """INSERT INTO analyses (source_type, source_id, analysis_type, payload, model, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    "announcement",
                    analysis.announcement_id,
                    "historical_match",
                    json.dumps(analysis.to_json_dict(), ensure_ascii=False),
                    analysis.model,
                    time.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            conn.commit()
            return cur.lastrowid

    def save_payload(
        self,
        source_type: str,
        source_id: int,
        analysis_type: str,
        payload: dict,
        model: str = "",
    ) -> int:
        """直接保存 dict payload（不经过 AnalysisPayload 对象）。"""
        with self._cm.sync_connection() as conn:
            cur = conn.execute(
                """INSERT INTO analyses (source_type, source_id, analysis_type, payload, model, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    source_type,
                    source_id,
                    analysis_type,
                    json.dumps(payload, ensure_ascii=False),
                    model,
                    time.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            conn.commit()
            return cur.lastrowid

    def get_by_source(
        self, source_type: str, source_id: int, analysis_type: str
    ) -> Optional[dict]:
        with self._cm.sync_connection() as conn:
            row = conn.execute(
                """SELECT payload FROM analyses
                   WHERE source_type=? AND source_id=? AND analysis_type=?
                   ORDER BY created_at DESC LIMIT 1""",
                (source_type, source_id, analysis_type),
            ).fetchone()
            if row is None:
                return None
            return json.loads(row["payload"])

    def exists(
        self, source_type: str, source_id: int, analysis_type: str
    ) -> bool:
        with self._cm.sync_connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM analyses "
                "WHERE source_type=? AND source_id=? AND analysis_type=?",
                (source_type, source_id, analysis_type),
            ).fetchone()
            return row[0] > 0

"""ConnectionManager — SQLite 连接管理（WAL 模式，即用即取）。"""
from __future__ import annotations

import contextlib
import sqlite3
from typing import Iterator, AsyncIterator


class ConnectionManager:
    """管理 SQLite 连接 — 即用即取，不维护长连接单例。"""

    def __init__(self, db_path: str, use_wal: bool = True):
        self._db_path = db_path
        self._use_wal = use_wal

    @contextlib.contextmanager
    def sync_connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        if self._use_wal:
            conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
        finally:
            conn.close()

    async def async_connection(self) -> AsyncIterator:
        import aiosqlite

        conn = await aiosqlite.connect(self._db_path)
        conn.row_factory = lambda cursor, row: dict(
            zip([col[0] for col in cursor.description], row)
        )
        if self._use_wal:
            await conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
        finally:
            await conn.close()

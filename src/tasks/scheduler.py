"""调度器 — 基于 APScheduler 的定时任务管理。"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Awaitable, Callable, Optional

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger


class AnalysisScheduler:
    """定时分析调度器 — 按 cron 表达式触发批量分析。"""

    def __init__(
        self,
        settings,
        batch_fn: Callable[[], Awaitable[dict]],
    ):
        self._settings = settings
        self._batch_fn = batch_fn
        self._scheduler = AsyncIOScheduler()
        self._job = None

    def start(self) -> None:
        """启动调度器（如 task_enabled=False 则不启动）。"""
        if not self._settings.task_enabled:
            return

        trigger = CronTrigger.from_crontab(self._settings.task_cron)
        self._job = self._scheduler.add_job(
            self._run_wrapper,
            trigger=trigger,
            id="bid_smart_batch",
            name="Scheduled batch analysis",
            misfire_grace_time=300,
            replace_existing=True,
        )
        self._scheduler.start()

    def stop(self) -> None:
        """停止调度器。"""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)

    def is_running(self) -> bool:
        return self._scheduler.running

    def get_next_run(self) -> Optional[str]:
        if self._job:
            t = self._job.next_run_time
            if t:
                return t.isoformat()
        return None

    async def _run_wrapper(self):
        """APScheduler 触发时的包装器 — await batch_fn 协程。"""
        logger = structlog.get_logger("bid-smart.task")
        try:
            result = await self._batch_fn()
            if isinstance(result, dict):
                logger.info(
                    "scheduled_batch_completed",
                    total=result.get("total", 0),
                    success=result.get("success", 0),
                    failed=result.get("failed", 0),
                )
        except Exception as e:
            logger.error("scheduled_batch_failed", error=str(e))

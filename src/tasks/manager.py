"""任务管理器 — 任务状态跟踪、单次/批量触发。"""
from __future__ import annotations

import time
from typing import List, Optional


class TaskManager:
    """管理分析任务状态和执行追踪。"""

    def __init__(self, service, ann_repo, settings):
        self._service = service
        self._ann_repo = ann_repo
        self._settings = settings

        # 状态
        self._running = False
        self._last_run: Optional[str] = None
        self._last_error: Optional[str] = None
        self._total_processed: int = 0
        self._last_result: Optional[dict] = None

    @property
    def status(self) -> dict:
        return {
            "running": self._running,
            "enabled": self._settings.task_enabled,
            "cron": self._settings.task_cron,
            "last_run": self._last_run,
            "last_error": self._last_error,
            "total_processed": self._total_processed,
            "last_result": self._last_result,
        }

    async def run_batch(
        self, limit: Optional[int] = None, ids: Optional[List[int]] = None, dry_run: bool = False
    ) -> dict:
        """执行批量分析。

        Args:
            limit: 最大处理条数（未指定则用配置文件的值）
            ids: 指定 ID 列表（优先级高于 limit）
            dry_run: 是否 dry-run

        Returns:
            分析结果统计。
        """
        self._running = True

        try:
            from src.conf.settings import settings
            import structlog
            _log = structlog.get_logger("bid-smart.task")

            if ids:
                id_list = ids
            else:
                limit = limit or settings.task_batch_limit
                if settings.task_skip_existing:
                    id_list = self._ann_repo.list_unanalyzed(
                        limit=limit,
                        industry=settings.task_filter_industry,
                    )
                else:
                    id_list = self._ann_repo.list_ids(limit=limit)

            if not id_list:
                result = {"total": 0, "success": 0, "failed": 0, "success_ids": [], "fail_details": []}
                self._last_result = result
                _log.info("batch_empty")
                return result

            _log.info("batch_start", count=len(id_list), dry_run=dry_run)

            result = await self._service.batch_analyze(
                ids=id_list,
                dry_run=dry_run,
                max_parallel=min(settings.task_max_parallel, settings.async_max_parallel),
            )

            _log.info(
                "batch_done",
                total=result.get("total", 0),
                success=result.get("success", 0),
                failed=result.get("failed", 0),
            )
            self._total_processed += result.get("success", 0)
            self._last_result = result
            self._last_error = None

        except Exception as e:
            result = {"total": 0, "success": 0, "failed": 0, "error": str(e)}
            self._last_error = str(e)
            self._last_result = result
        finally:
            self._last_run = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._running = False

        return result

"""API 服务 — FastAPI 应用，支持单条/批量分析 + 任务管理。"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.conf.log_config import setup_logging
from src.conf.settings import settings
from src.core.service import AnalysisService
from src.entrypoints.dependencies import get_analysis_service
from src.schemas.analysis import (
    AnalyzeRequest,
    AnalyzeResult,
    BatchAnalyzeRequest,
    TaskStatusResponse,
    TaskRunRequest,
)
from src.tasks.manager import TaskManager
from src.tasks.scheduler import AnalysisScheduler

# ── 全局任务管理器（lazy init）──

_task_manager: Optional[TaskManager] = None
_scheduler: Optional[AnalysisScheduler] = None


def _get_task_manager(svc: AnalysisService):
    global _task_manager
    if _task_manager is None:
        from src.db.repositories import SqliteAnnouncementRepository
        from src.db.connection import ConnectionManager

        cm = ConnectionManager(settings.db_path)
        ann_repo = SqliteAnnouncementRepository(cm)
        _task_manager = TaskManager(
            service=svc,
            ann_repo=ann_repo,
            settings=settings,
        )
    return _task_manager


# ── Lifespan ──


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动/关闭调度器。"""
    logger = setup_logging(settings)
    svc = get_analysis_service()

    # 启动调度器
    global _scheduler
    _scheduler = AnalysisScheduler(
        settings,
        batch_fn=lambda: _get_task_manager(svc).run_batch(),
    )
    _scheduler.start()
    if settings.task_enabled:
        next_run = _scheduler.get_next_run()
        logger.info("scheduler_started", cron=settings.task_cron, next_run=next_run)

    yield

    # 关闭调度器
    if _scheduler:
        _scheduler.stop()
        logger.info("scheduler_stopped")


# ── 应用 ──

app = FastAPI(
    title="bid-smart-backend",
    description="招投标智能分析后台服务",
    version="0.3.0",
    lifespan=lifespan,
)


# ── 健康检查 ──


@app.get("/health")
async def health():
    status = {"status": "ok", "checks": {}}
    try:
        from src.db.connection import ConnectionManager
        cm = ConnectionManager(settings.db_path)
        with cm.sync_connection() as conn:
            conn.execute("SELECT 1")
        status["checks"]["database"] = "ok"
    except Exception as e:
        status["status"] = "degraded"
        status["checks"]["database"] = f"error: {type(e).__name__}"

    if settings.llm_api_key:
        status["checks"]["llm"] = "configured"
    else:
        status["status"] = "degraded"
        status["checks"]["llm"] = "not configured"

    code = 200 if status["status"] == "ok" else 503
    return JSONResponse(status_code=code, content=status)


# ── 单条分析 ──


@app.post("/api/v1/analyze", response_model=AnalyzeResult)
async def analyze_single(
    req: AnalyzeRequest,
    svc: AnalysisService = Depends(get_analysis_service),
):
    """分析单条公告。"""
    ann = svc._deps.announcement_repo.get_by_id(req.announcement_id)
    if ann is None:
        return JSONResponse(
            status_code=404,
            content=AnalyzeResult(success=False, error="Announcement not found").model_dump(),
        )
    success, err, payload = await svc.analyze_async(ann, dry_run=req.dry_run)
    return AnalyzeResult(success=success, error=err, data=payload)


# ── 批量分析 ──


@app.post("/api/v1/analyze/batch")
async def analyze_batch(
    req: BatchAnalyzeRequest,
    svc: AnalysisService = Depends(get_analysis_service),
):
    """批量分析公告。"""
    if req.ids:
        ids = req.ids
    else:
        ids = svc._deps.announcement_repo.list_ids(limit=req.limit)

    max_parallel = min(req.workers, settings.async_max_parallel)
    result = await svc.batch_analyze(ids, dry_run=req.dry_run, max_parallel=max_parallel)
    return result


# ── 公告列表 ──


@app.get("/api/v1/announcements")
async def list_anns(limit: int = Query(default=50, le=500)):
    """列出公告 ID。"""
    ids = get_analysis_service()._deps.announcement_repo.list_ids(limit=limit)
    return {"total": len(ids), "ids": ids}


# ── 分析结果 ──


@app.get("/api/v1/analyses/{ann_id}")
async def get_analysis(ann_id: int):
    """查询某条公告的分析结果。"""
    payload = get_analysis_service()._deps.analysis_repo.get_by_source(
        "announcement", ann_id, "historical_match"
    )
    if payload is None:
        return JSONResponse(status_code=404, content={"error": "Analysis not found"})
    return payload


# ── 任务管理 ──


@app.get("/api/v1/task/status", response_model=TaskStatusResponse)
async def task_status():
    """查看定时任务状态。"""
    svc = get_analysis_service()
    mgr = _get_task_manager(svc)
    st = mgr.status
    return TaskStatusResponse(
        running=st["running"],
        enabled=st["enabled"],
        cron=st["cron"],
        last_run=st["last_run"],
        total_processed=st["total_processed"],
        last_error=st["last_error"],
    )


@app.post("/api/v1/task/run")
async def task_run(req: TaskRunRequest):
    """立即触发一次批量分析。"""
    svc = get_analysis_service()
    mgr = _get_task_manager(svc)
    result = await mgr.run_batch(limit=req.limit, ids=req.ids, dry_run=req.dry_run)
    return result

"""AnalysisService — 分析服务顶层入口，同步/异步双接口。"""
from __future__ import annotations

import asyncio
from typing import Optional

from src.core.ports import PipelineContext, PipelineDeps
from src.core.pipeline import (
    Pipeline,
    CleanStep,
    MatchStep,
    StatsStep,
    LLMAnalyzeStep,
    IronRulesStep,
    BuildPayloadStep,
    SaveAnalysisStep,
)
from src.schemas.announcement import Announcement


class AnalysisService:
    """分析服务 — 封装完整分析流水线。"""

    def __init__(self, deps: PipelineDeps):
        self._deps = deps

    def analyze(
        self, ann: Announcement, dry_run: bool = False
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """同步入口。"""
        return asyncio.run(self.analyze_async(ann, dry_run))

    async def analyze_async(
        self, ann: Announcement, dry_run: bool = False
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """异步入口。"""
        import uuid

        ctx = PipelineContext(
            announcement=ann,
            correlation_id=str(uuid.uuid4()),
        )

        pipeline = Pipeline([
            CleanStep(),
            MatchStep(),
            StatsStep(),
            LLMAnalyzeStep(),
            IronRulesStep(),
            BuildPayloadStep(),
            SaveAnalysisStep(dry_run=dry_run),
        ])

        ctx = await pipeline.execute(ctx, self._deps)

        priority = ctx.match_result.priority if ctx.match_result else "none"
        success = ctx.llm_output is not None
        self._deps.logger.info(
            "analysis_done",
            ann_id=ann.id,
            success=success,
            match_priority=priority,
            data_count=ctx.stats.get("data_source_count", 0),
            errors=len(ctx.errors),
        )

        if not success:
            err_msg = "; ".join(e.message for e in ctx.errors) if ctx.errors else "LLM analysis failed"
            return False, err_msg, ctx.analysis_payload

        return True, None, ctx.analysis_payload

    async def batch_analyze(
        self, ids: list[int], dry_run: bool = False, max_parallel: int = 5
    ) -> dict:
        """批量分析 — 异步并发 + Semaphore 控制。

        Returns:
            {"total": N, "success": N, "failed": N, "fail_details": [(id, err), ...]}
        """
        from src.conf.settings import settings
        from src.schemas.announcement import Announcement

        sem = asyncio.Semaphore(max_parallel)
        ok: list[int] = []
        fail: list[tuple[int, str]] = []

        async def _analyze_one(ann_id: int):
            async with sem:
                ann = self._deps.announcement_repo.get_by_id(ann_id)
                if ann is None:
                    return ann_id, False, "announcement not found"
                success, err, _ = await self.analyze_async(ann, dry_run=dry_run)
                return ann_id, success, err

        tasks = [_analyze_one(aid) for aid in ids]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for r in results:
            if isinstance(r, Exception):
                fail.append((0, str(r)))
            else:
                aid, success, err = r
                if success:
                    ok.append(aid)
                else:
                    fail.append((aid, err or "unknown error"))

        return {
            "total": len(ids),
            "success": len(ok),
            "failed": len(fail),
            "success_ids": ok,
            "fail_details": fail[:20],
        }

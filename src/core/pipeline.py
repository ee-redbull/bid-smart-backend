"""分析流水线 — 7 个独立步骤，错误不中断（降级模式）。"""
from __future__ import annotations

import time
from typing import Optional

from src.core.ports import (
    PipelineContext,
    PipelineDeps,
    PipelineStep,
    PipelineError,
    MatchContext,
)
from src.core.cleaner import clean_title_for_match, extract_item_keywords, extract_ngram_keywords
from src.core.match import dynamic_amount_range
from src.core.rules import (
    enforce_worth_chasing_not_null,
    enforce_pricing_rules,
    build_decision_basis,
)
from src.core.stats import compute_stats


class CleanStep:
    """步骤 1: 标题清洗 + 关键词提取。"""

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        ann = ctx.announcement
        ctx.keywords = extract_ngram_keywords(ann.title, ann.purchaser, ann.city)
        if ann.purchaser and ann.industry and ann.title:
            cleaned = clean_title_for_match(ann.title, ann.purchaser)
            ctx.clean_keywords = extract_item_keywords(cleaned, limit=5)
        return ctx


class MatchStep:
    """步骤 2: 运行匹配编排器 + 统计各维度命中数。"""

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        ann = ctx.announcement
        match_ctx = MatchContext(
            announcement=ann,
            keywords=ctx.keywords,
            clean_keywords=ctx.clean_keywords,
            amount_range=dynamic_amount_range(ann.amount),
            limit=50,
        )
        ctx.match_result = deps.match_orchestrator.match(match_ctx, deps.result_repo)
        if ctx.match_result:
            deps.logger.info("match_hit", priority=ctx.match_result.priority, rows=len(ctx.match_result.rows))
        else:
            deps.logger.info("match_miss", ann_id=ann.id)

        # 统计各维度命中数（供决策溯源面板使用）
        repo = deps.result_repo
        from src.core.ports import ResultCriteria
        ctx.match_summary = {
            "same_purchaser": repo.count(ResultCriteria(purchaser=ann.purchaser)) if ann.purchaser else 0,
            "same_industry": repo.count(ResultCriteria(industry=ann.industry)) if ann.industry else 0,
            "same_keywords": repo.count(ResultCriteria(keywords=ctx.keywords[:5])) if ctx.keywords else 0,
            "same_clean_item": repo.count(ResultCriteria(
                industry=ann.industry, exclude_purchaser=ann.purchaser, keywords=ctx.clean_keywords[:5],
            )) if ann.purchaser and ann.industry and ctx.clean_keywords else 0,
        }
        return ctx


class StatsStep:
    """步骤 3: 计算统计数据。"""

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        if ctx.match_result and ctx.match_result.rows:
            rows_as_tuples = [
                (br.id, br.client_name, br.title, br.winning_amount, br.discount_rate,
                 br.winner, br.project_no, br.bid_opening_time, br.industry)
                for br in ctx.match_result.rows
            ]
            ctx.stats = compute_stats(rows_as_tuples)
            ctx.stats["data_source_count"] = len(rows_as_tuples)
        else:
            ctx.stats = compute_stats([])
            ctx.stats["data_source_count"] = 0
        return ctx


class LLMAnalyzeStep:
    """步骤 4: 调用 LLM 生成推荐和预测。"""

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        match_summary = {}
        if ctx.match_result:
            match_summary["priority"] = ctx.match_result.priority

        start = time.monotonic()
        try:
            llm_out, err = await deps.llm_provider.analyze_async(
                ctx.announcement, ctx.stats, ctx.stats.get("top_winners", []), match_summary,
            )
            elapsed = round((time.monotonic() - start) * 1000)
            if llm_out is not None:
                ctx.llm_output = llm_out
                deps.logger.info("llm_ok", duration_ms=elapsed)
            else:
                ctx.llm_output = None
                ctx.errors.append(PipelineError(step="LLMAnalyzeStep", message=f"LLM failed: {err}"))
                deps.logger.warning("llm_failed", error=err, duration_ms=elapsed)
        except Exception as exc:
            elapsed = round((time.monotonic() - start) * 1000)
            ctx.llm_output = None
            ctx.errors.append(PipelineError(step="LLMAnalyzeStep", message=str(exc), exception=exc))
            deps.logger.error("llm_error", error=str(exc), duration_ms=elapsed)
        return ctx


class IronRulesStep:
    """步骤 5: 铁规兑底 — 覆盖 LLM 输出中的业务规则。"""

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        if ctx.llm_output is None:
            return ctx
        ann = ctx.announcement
        match_summary = {}
        if ctx.match_result:
            match_summary["priority"] = ctx.match_result.priority

        rec = enforce_worth_chasing_not_null(ctx.llm_output, match_summary, ctx.stats)
        ctx.llm_output.update(rec)

        payload_wrapper = {"predictions": ctx.llm_output}
        enforce_pricing_rules(ann, payload_wrapper, ctx.stats)
        return ctx


class BuildPayloadStep:
    """步骤 6: 组装最终分析载荷。"""

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        if ctx.llm_output is None:
            return ctx

        ann = ctx.announcement
        stats = ctx.stats
        llm_out = ctx.llm_output
        priority = "none"
        cross_industry = False

        if ctx.match_result:
            priority = ctx.match_result.priority
            cross_industry = ctx.match_result.is_cross_industry

        strong_set = set(llm_out.get("strong_competitor_names") or [])
        competitors = []
        for w in stats.get("top_winners", []):
            competitors.append({
                "name": w["name"],
                "bid_count": w["count"],
                "win_rate": w["win_rate"],
                "total_amount": w["total_amount"],
                "avg_discount_rate": w.get("avg_discount_rate"),
                "avg_amount": w.get("avg_amount"),
                "result_ids": w.get("result_ids", []),
                "is_strong_competitor": w["name"] in strong_set,
            })

        # 同步 priority 到 match_summary
        ctx.match_summary["priority"] = priority

        ctx.analysis_payload = {
            "announcement_id": ann.id,
            "announcement_title": ann.title,
            "announcement_purchaser": ann.purchaser,
            "announcement_industry": ann.industry,
            "announcement_amount": ann.amount,
            "data_source_count": stats["data_source_count"],
            "cross_industry": cross_industry,
            "match_summary": dict(ctx.match_summary),
            "match_priority": priority,
            "match_words": ctx.keywords,
            "stats": stats,
            "top_winners": stats.get("top_winners", []),
            "competitors": competitors,
            "predictions": {
                "expected_winning_amount": llm_out.get("expected_winning_amount"),
                "expected_winning_amount_range": llm_out.get("expected_winning_amount_range"),
                "expected_discount_rate_range": llm_out.get("expected_discount_rate_range"),
                "confidence": llm_out.get("confidence", "低"),
            },
            "recommendation": {
                "is_worth_chasing": llm_out.get("is_worth_chasing"),
                "risk_level": llm_out.get("risk_level", "未知"),
                "reason": llm_out.get("reason", ""),
            },
        }

        if stats.get("data_source_count", 0) == 0:
            stats["data_source_count"] = 1
            stats["_data_source_fallback"] = True
            ctx.analysis_payload["data_source_count"] = 1
            ctx.analysis_payload["_data_source_fallback_note"] = "无同项目类型历史，参考同行业同金额区间项目"

        rec = ctx.analysis_payload["recommendation"]
        ctx.analysis_payload["decision_basis"] = build_decision_basis(
            ctx.match_summary, stats, rec, competitors
        )
        return ctx


class SaveAnalysisStep:
    """步骤 7: 保存分析结果到数据库。"""

    def __init__(self, dry_run: bool = False):
        self._dry_run = dry_run

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        if ctx.analysis_payload is None:
            return ctx
        if self._dry_run:
            deps.logger.info("save_skipped", reason="dry_run", ann_id=ctx.announcement.id)
            return ctx

        import json
        import time as _time
        from src.conf.settings import settings

        payload = ctx.analysis_payload
        payload["analyzed_at"] = _time.strftime("%Y-%m-%dT%H:%M:%S")
        payload["model"] = settings.llm_model

        try:
            deps.analysis_repo.save_payload(
                source_type="announcement",
                source_id=payload["announcement_id"],
                analysis_type="historical_match",
                payload=payload,
                model=payload.get("model", "unknown"),
            )
            deps.logger.info("save_ok", ann_id=payload["announcement_id"])
        except Exception as exc:
            ctx.errors.append(PipelineError(step="SaveAnalysisStep", message=str(exc), exception=exc))
            deps.logger.error("save_failed", ann_id=payload.get("announcement_id"), error=str(exc))
        return ctx


class Pipeline:
    """按序执行分析步骤，错误不中断后续步骤。"""

    def __init__(self, steps: list):
        self._steps = steps

    async def execute(self, ctx: PipelineContext, deps: PipelineDeps) -> PipelineContext:
        for step in self._steps:
            step_name = step.__class__.__name__
            try:
                ctx = await step.execute(ctx, deps)
            except Exception as exc:
                ctx.errors.append(PipelineError(step=step_name, message=str(exc), exception=exc))
                deps.logger.error("step_failed", step=step_name, error=str(exc))
        return ctx



"""bid-smart-backend — 招投标智能分析后台服务入口。

用法：
    python src/main.py                   # 启动 API + 定时任务（默认）
    python src/main.py --server          # 只启动 API
    python src/main.py --once            # 立即执行一次批量分析
    python src/main.py --ids 1001,1002   # 分析指定 ID
    python src/main.py --once --dry-run  # 试运行（不保存）
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


# 确保项目根目录在 sys.path 中（python src/main.py 或 python -m src.main 都能运行）
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="bid-smart-backend - 招投标智能分析后台服务")
    ap.add_argument("--server", action="store_true", help="只启动 API 服务")
    ap.add_argument("--once", action="store_true", help="立即执行一次批量分析（配合 --limit / --ids）")
    ap.add_argument("--ids", type=str, help="指定 ID 列表（逗号分隔）")
    ap.add_argument("--limit", type=int, default=0, help="处理条数（配合 --once）")
    ap.add_argument("--dry-run", action="store_true", help="试运行，不保存结果")
    return ap.parse_args()


def main():
    args = parse_args()

    from src.conf.log_config import setup_logging
    from src.conf.settings import settings

    logger = setup_logging(settings)
    logger.info("starting", mode="server" if args.server else ("once" if args.once else "server+task"))

    # ── 一次性模式 ──
    if args.once or args.ids:
        from src.entrypoints.dependencies import get_analysis_service
        from src.tasks.manager import TaskManager
        from src.db.connection import ConnectionManager
        from src.db.repositories import SqliteAnnouncementRepository

        svc = get_analysis_service()
        cm = ConnectionManager(settings.db_path)
        ann_repo = SqliteAnnouncementRepository(cm)
        mgr = TaskManager(svc, ann_repo, settings)

        ids = [int(x) for x in args.ids.split(",")] if args.ids else None
        limit = args.limit if args.limit > 0 else None

        result = asyncio.run(mgr.run_batch(limit=limit, ids=ids, dry_run=args.dry_run))

        logger.info(
            "batch_completed",
            total=result.get("total", 0),
            success=result.get("success", 0),
            failed=result.get("failed", 0),
        )
        sys.exit(0 if result.get("failed", 0) == 0 else 1)

    # ── 后台服务模式 ──
    import uvicorn

    uvicorn.run(
        "src.entrypoints.api_server:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()

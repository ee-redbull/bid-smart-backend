"""日志配置 — 文件轮转 + 控制台双输出。

日志文件按大小轮转，默认 100MB 切分，最多保留 10 个历史文件。
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import structlog


def setup_logging(settings) -> structlog.BoundLogger:
    """配置 structlog + stdlib logging（文件轮转 + 控制台）。幂等，多次调用不重复加 handler。"""
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    # ── 确保日志目录存在 ──
    log_path = Path(settings.log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # ── 幂等：只配置一次 ──
    root = logging.getLogger()
    already_configured = any(
        isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == str(log_path)
        for h in root.handlers
    )
    if not already_configured:
        # 文件轮转 handler
        file_handler = RotatingFileHandler(
            str(log_path),
            maxBytes=settings.log_file_max_bytes,
            backupCount=settings.log_file_backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(logging.Formatter("%(message)s"))
        root.addHandler(file_handler)

        # 控制台 handler（structlog 已负责格式化，只输出纯消息）
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(logging.Formatter("%(message)s"))
        root.addHandler(console_handler)

        root.setLevel(level)

    # ── Structlog（幂等，重复 configure 无害）──
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    return structlog.get_logger()

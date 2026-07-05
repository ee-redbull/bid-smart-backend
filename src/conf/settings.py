"""pydantic-settings 配置（SBS_ 前缀环境变量覆盖）。"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent.parent / ".env",
        env_prefix="SBS_",
        extra="ignore",
    )

    # ── LLM ──
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model: str = "deepseek-v4-flash"
    llm_timeout_seconds: int = 120
    llm_max_retries: int = 3
    llm_temperature: float = 0.1

    # ── Database ──
    db_path: str = str(
        Path(__file__).resolve().parent.parent.parent / "data" / "medprocure.db"
    )

    # ── Analysis ──
    analysis_type: str = "historical_match"
    match_limit: int = 50
    async_max_parallel: int = 5

    # ── Rules ──
    rules_path: str = str(
        Path(__file__).resolve().parent / "rules"
    )

    # ── Log ──
    log_level: str = "INFO"
    log_format: str = "json"                           # json | console
    log_file: str = "/work/logs/bid-smart-backend/bid-smart-backend.log"
    log_file_max_bytes: int = 100 * 1024 * 1024        # 100 MB
    log_file_backup_count: int = 10

    # ── Scheduler ──
    task_enabled: bool = True
    task_cron: str = "0 9 * * 1-5"                     # 工作日 9:00
    task_batch_limit: int = 50
    task_max_parallel: int = 5
    task_skip_existing: bool = True
    task_filter_industry: str = ""                     # 空=全部行业

    # ── Server ──
    host: str = "0.0.0.0"
    port: int = 8000


settings = Settings()

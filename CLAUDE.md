# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## Project Overview

**bid-smart-backend** — 招投标智能分析后台服务。基于历史中标数据和 LLM，对招标公告进行投标可行性分析。支持**定时任务**和**API 触发**两套入口。

## Project Structure

```
src/main.py                      # 入口（python src/main.py / python -m src.main）
src/                             # 源码
├── conf/
│   ├── settings.py              # pydantic-settings（SBS_ 前缀，含 TASK_* 配置）
│   ├── log_config.py            # 日志配置（RotatingFileHandler 轮转，幂等）
│   └── rules/                   # 外置业务配置（YAML + TXT）
│       ├── match_priorities.yaml
│       ├── institution_suffixes.yaml
│       └── stop_words.txt
├── core/
│   ├── ports.py               # 抽象端口（Repository/LLMProvider/MatchStrategy/PipelineStep）
│   ├── cleaner.py             # 标题清洗 + 关键词提取（含共享 n-gram 提取）
│   ├── match.py               # 7 个匹配策略 + MatchOrchestrator + 快捷入口
│   ├── stats.py               # 统计计算
│   ├── rules.py               # 铁规兑底纯函数
│   ├── pipeline.py            # Pipeline 编排器 + 7 步骤（含 match_summary 维度计数）
│   └── service.py             # AnalysisService（同步/异步/batch 三入口）
├── db/
│   ├── connection.py            # ConnectionManager（WAL 模式）
│   └── repositories.py          # 3 个 Repository 实现
├── external/
│   ├── llm.py                   # DeepSeekProvider
│   └── prompts.py               # SYSTEM_PROMPT + USER_TEMPLATE（与逻辑分离）
├── entrypoints/
│   ├── api_server.py            # FastAPI（含 scheduler lifespan）
│   └── dependencies.py          # 依赖注入
├── schemas/
│   ├── announcement.py          # Announcement dataclass
│   ├── result.py                # BidResult dataclass
│   └── analysis.py              # Pydantic 请求/响应模型
├── tasks/
│   ├── scheduler.py             # APScheduler 封装
│   └── manager.py               # TaskManager（状态追踪）
└── utils/
    └── retry.py                 # async_retry
tests/                           # 测试（17 个）
├── conftest.py
├── test_cleaner.py
├── test_match.py
├── test_rules.py
└── test_stats.py
data/
└── medprocure.db                # SQLite 数据库
```

## Architecture

```
┌─ 入口 ─────────────────────────────────────┐
│  src/main.py                                │
│  ├── --server  →  uvicorn + api_server.py   │
│  ├── --once    →  TaskManager.run_batch()   │
│  ├── --ids 1,2 → TaskManager.run_batch()    │
│  └── 默认      →  API + scheduler 同时启动  │
└──────────────────────────────────────────────┘
                      │
┌─ 触发 ──────────────┼────────────────────────┐
│ ① Scheduler(cron)  ② POST /api/v1/task/run   │
│ ③ POST /api/v1/analyze/batch ④ --ids CLI     │
└──────────────────────────────────────────────┘
                      │
┌─ 核心 ──────────────┴────────────────────────┐
│  AnalysisService.batch_analyze()              │
│    → asyncio.Semaphore(max_parallel)          │
│    → asyncio.gather(Pipeline per ID)          │
│                                                │
│  Pipeline (7 steps, 降级模式):                 │
│  1. CleanStep     — 标题清洗 + 关键词提取      │
│  2. MatchStep     — 7 策略编排匹配             │
│  3. StatsStep     — 金额/折扣率统计            │
│  4. LLMAnalyzeStep — DeepSeek 调用             │
│  5. IronRulesStep — 业务规则兑底               │
│  6. BuildPayloadStep — 组装分析载荷            │
│  7. SaveAnalysisStep — 入库                    │
└────────────────────────────────────────────────┘
```

### 两套触发入口

| 入口 | 数据来源 | 配置 |
|---|---|---|
| **定时任务** (APScheduler) | `ann_repo.list_unanalyzed()` | `SBS_TASK_CRON`, `SBS_TASK_BATCH_LIMIT`, `SBS_TASK_ENABLED` |
| **API 触发** | POST 传入 `ids` 列表 | 通过 `/api/v1/task/run` 端点 |

两者共享同一个 `AnalysisService`，同一份 pipeline 逻辑。

## Commands

```bash
# Run tests (17 tests)
pytest

# Run with coverage
pytest --cov=src --cov-report=term-missing

# Run single test file
pytest tests/test_rules.py -v

# Run single test
pytest tests/test_rules.py::test_enforce_worth_chasing_fills_null -v

# 启动前台服务（API + 调度器）
python src/main.py

# 只启动 API
python src/main.py --server

# 立即执行一次批量分析
python src/main.py --once

# 分析指定 ID
python src/main.py --ids 11862,11863

# 试运行（不保存结果）
python src/main.py --once --dry-run

# API 示例
curl -X POST http://localhost:8000/api/v1/analyze -H "Content-Type: application/json" \
  -d '{"announcement_id": 11862}'
curl -X POST http://localhost:8000/api/v1/task/run -H "Content-Type: application/json" \
  -d '{"ids": [11862, 11863]}'
curl http://localhost:8000/api/v1/task/status
curl http://localhost:8000/health
```

## Environment Config

`.env` 文件位于项目根目录，`SBS_` 前缀：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `SBS_LLM_BASE_URL` | `https://api.deepseek.com` | LLM API 地址 |
| `SBS_LLM_API_KEY` | — | API Key |
| `SBS_LLM_MODEL` | `deepseek-v4-flash` | 模型 |
| `SBS_DB_PATH` | `data/medprocure.db` | 数据库路径 |
| `SBS_LOG_FILE` | `/work/logs/bid-smart-backend/bid-smart-backend.log` | 日志文件路径 |
| `SBS_LOG_FILE_MAX_BYTES` | `104857600` | 日志轮转大小（100MB） |
| `SBS_LOG_FILE_BACKUP_COUNT` | `10` | 保留历史日志数 |
| `SBS_LOG_LEVEL` | `INFO` | 日志级别 |
| `SBS_LOG_FORMAT` | `json` | 日志格式（json/console） |
| `SBS_TASK_ENABLED` | `true` | 是否启用定时任务 |
| `SBS_TASK_CRON` | `0 9 * * 1-5` | cron 表达式（工作日 9:00） |
| `SBS_TASK_BATCH_LIMIT` | `50` | 每次调度处理条数 |
| `SBS_TASK_MAX_PARALLEL` | `5` | 并发数 |
| `SBS_TASK_SKIP_EXISTING` | `true` | 跳过已分析公告 |

## Key Design Decisions

1. **APScheduler**：cron 表达式配置，misfire_grace_time=300s，与 API 共享同一个 event loop
2. **降级模式**：pipeline 7 步骤错误不中断，LLM 失败视为业务失败（非管道崩溃）
3. **并发控制**：`asyncio.Semaphore` 限制并发数，防止突发打满 LLM API
4. **文件日志轮转**：RotatingFileHandler，100MB 切分，最多 10 个历史文件
5. **接口即用即取**：ConnectionManager 每次操作获取/释放连接，WAL 模式支持并发读
6. **异步同步双接口**：`analyze()` 给 CLI 用，`analyze_async()` 给 API 用
7. **match_summary 维度计数**：MatchStep 执行完后自动统计 `same_purchaser`/`same_industry`/`same_keywords`/`same_clean_item` 四维度命中数，供决策溯源面板使用
8. **Prompt 与逻辑分离**：LLM 提示词独立为 `external/prompts.py`，便于业务调参而不动代码

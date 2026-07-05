# bid-smart-backend

招投标智能分析后台服务。基于历史中标数据和 LLM，对招标公告进行投标可行性分析。

## 触发入口

两套入口共享同一份分析流水线：

| 入口 | 方式 | 配置 |
|---|---|---|
| **定时任务** | 按 cron 自动扫描未分析公告 | `SBS_TASK_CRON`, `SBS_TASK_ENABLED` |
| **API 触发** | `POST /api/v1/task/run` 传入 ID 列表 | — |

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务（API + 调度器）
python src/main.py

# 只启动 API
python src/main.py --server

# 立即执行一次批量分析
python src/main.py --once

# 分析指定 ID
python src/main.py --ids 11862,11863

# 试运行
python src/main.py --once --dry-run
```

## 项目结构

```
src/
├── main.py                # 入口
├── conf/                  # 配置（settings + log_config + rules/）
├── core/                  # 核心业务
│   ├── ports.py           # 抽象端口
│   ├── cleaner.py         # 清洗 + 关键词提取
│   ├── match.py           # 7 级匹配引擎
│   ├── stats.py           # 统计计算
│   ├── rules.py           # 铁规兑底
│   ├── pipeline.py        # 7 步骤流水线
│   └── service.py         # AnalysisService
├── db/                    # 数据库（ConnectionManager + Repositories）
├── external/              # LLM（DeepSeekProvider + prompts）
├── entrypoints/           # FastAPI（含 scheduler lifespan）
├── schemas/               # 数据模型
├── tasks/                 # 调度器 + 任务管理器
└── utils/                 # 工具
tests/                     # 测试
data/                      # SQLite
```

## 处理流程

```
入口 → TaskManager.run_batch()
   → asyncio.Semaphore 并发控制
   → Pipeline (7 步，降级模式):
       1. CleanStep      — 标题清洗 + 关键词提取
       2. MatchStep      — 7 级策略匹配 + 维度计数
       3. StatsStep      — 金额/折扣率统计
       4. LLMAnalyzeStep — DeepSeek 调用
       5. IronRulesStep  — 业务规则兑底
       6. BuildPayloadStep — 组装载荷（含决策溯源）
       7. SaveAnalysisStep — 入库
```

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/analyze` | 单条分析 |
| POST | `/api/v1/analyze/batch` | 批量分析 |
| POST | `/api/v1/task/run` | 触发定时任务 |
| GET | `/api/v1/task/status` | 任务状态 |
| GET | `/api/v1/announcements` | 公告列表 |
| GET | `/api/v1/analyses/{id}` | 分析结果 |
| GET | `/health` | 健康检查 |

## 环境变量

`.env` 文件，`SBS_` 前缀：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `SBS_LLM_BASE_URL` | `https://api.deepseek.com` | LLM API |
| `SBS_LLM_API_KEY` | — | API Key |
| `SBS_LLM_MODEL` | `deepseek-v4-flash` | 模型 |
| `SBS_DB_PATH` | `data/medprocure.db` | 数据库 |
| `SBS_LOG_FILE` | `/work/logs/bid-smart-backend/...log` | 日志路径 |
| `SBS_LOG_FILE_MAX_BYTES` | `104857600` | 轮转大小 |
| `SBS_LOG_FILE_BACKUP_COUNT` | `10` | 保留数 |
| `SBS_TASK_ENABLED` | `true` | 定时任务开关 |
| `SBS_TASK_CRON` | `0 9 * * 1-5` | cron 表达式 |
| `SBS_TASK_BATCH_LIMIT` | `50` | 每批次条数 |
| `SBS_TASK_MAX_PARALLEL` | `5` | 最大并发 |

## 测试

```bash
pytest
pytest --cov=src --cov-report=term-missing
pytest tests/test_rules.py -v
```

## Docker

```bash
# 构建 + 启动（前台）
./start_docker.sh up

# 后台运行
./start_docker.sh up-d

# 停止
./start_docker.sh down
```

# ── bid-smart-backend Dockerfile ──
FROM python:3.11-slim

WORKDIR /app

# 依赖先装（利用缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 源码
COPY . .

# 日志目录
RUN mkdir -p /work/logs/bid-smart-backend

# 默认命令：启动 API + 调度器
CMD ["python", "src/main.py"]

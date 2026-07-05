#!/usr/bin/env bash
# ── bid-smart-backend 启动脚本 ──
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 日志目录
mkdir -p /work/logs/bid-smart-backend

echo "🚀 Starting bid-smart-backend..."

exec python src/main.py "$@"

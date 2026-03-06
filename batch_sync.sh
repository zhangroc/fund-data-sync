#!/bin/bash
# 基金净值批量同步脚本
# 用于补全所有没有净值的基金数据

SCRIPT_DIR="/root/.openclaw/workspace/fund-data-sync"
LOG_DIR="$SCRIPT_DIR/logs"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="$LOG_DIR/batch_sync_$TIMESTAMP.log"

# 确保日志目录存在
mkdir -p "$LOG_DIR"

echo "🚀 基金净值批量同步任务"
echo "   开始时间：$(date)"
echo "   日志文件：$LOG_FILE"
echo ""

# 切换到项目目录
cd "$SCRIPT_DIR"

# 激活虚拟环境
source .venv/bin/activate

# 执行同步
echo "开始同步..."
python3 batch_sync_all.py 2>&1 | tee "$LOG_FILE"

echo ""
echo "✅ 同步任务完成"
echo "   结束时间：$(date)"
echo "   日志：$LOG_FILE"

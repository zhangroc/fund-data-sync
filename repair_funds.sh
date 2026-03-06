#!/bin/bash
# 基金数据验证和修复工具
# 使用方法:
#   ./repair_funds.sh validate              - 验证所有基金
#   ./repair_funds.sh repair <fund_code>    - 修复单只基金
#   ./repair_funds.sh repair-all            - 修复所有低质量基金
#   ./repair_funds.sh status <task_id>      - 查看修复任务状态

BASE_URL="http://localhost:3390/api/v1/repair"
OUTPUT_DIR="/root/.openclaw/workspace/fund-data-sync/repair_results"

mkdir -p "$OUTPUT_DIR"

case "$1" in
    validate)
        echo "🔍 开始验证所有基金数据..."
        TIMESTAMP=$(date +%Y%m%d_%H%M%S)
        curl -s -X POST "$BASE_URL/validate/all" \
            -H "Content-Type: application/json" \
            -d '{"min_score": 60.0}' \
            | python3 -m json.tool \
            | tee "$OUTPUT_DIR/validation_$TIMESTAMP.json"
        echo ""
        echo "📄 验证结果已保存到：$OUTPUT_DIR/validation_$TIMESTAMP.json"
        ;;
    
    repair)
        if [ -z "$2" ]; then
            echo "❌ 请指定基金代码"
            echo "用法：$0 repair <fund_code>"
            exit 1
        fi
        echo "🔧 开始修复基金 $2..."
        curl -s -X POST "$BASE_URL/repair/fund/$2" \
            -H "Content-Type: application/json" \
            | python3 -m json.tool
        ;;
    
    repair-all)
        echo "🚀 开始批量修复所有低质量基金..."
        TIMESTAMP=$(date +%Y%m%d_%H%M%S)
        curl -s -X POST "$BASE_URL/repair/batch" \
            -H "Content-Type: application/json" \
            -d '{"repair_all_poor": true, "min_score": 60.0, "concurrency": 5}' \
            | python3 -m json.tool \
            | tee "$OUTPUT_DIR/repair_task_$TIMESTAMP.json"
        echo ""
        echo "📄 修复任务已创建，结果保存在：$OUTPUT_DIR/repair_task_$TIMESTAMP.json"
        ;;
    
    status)
        if [ -z "$2" ]; then
            echo "❌ 请指定任务 ID"
            echo "用法：$0 status <task_id>"
            exit 1
        fi
        echo "📊 任务 $2 状态："
        curl -s "$BASE_URL/repair/status/$2" | python3 -m json.tool
        ;;
    
    list)
        echo "📋 低质量基金列表："
        curl -s "$BASE_URL/quality/low-score-funds?min_score=60&limit=50" | python3 -m json.tool
        ;;
    
    *)
        echo "基金数据验证和修复工具"
        echo ""
        echo "用法："
        echo "  $0 validate              - 验证所有基金数据质量"
        echo "  $0 repair <fund_code>    - 修复单只基金（删除后重新导入）"
        echo "  $0 repair-all            - 批量修复所有低质量基金"
        echo "  $0 status <task_id>      - 查看修复任务状态"
        echo "  $0 list                  - 列出低质量基金"
        echo ""
        echo "示例："
        echo "  $0 validate"
        echo "  $0 repair 000001"
        echo "  $0 repair-all"
        echo "  $0 status 123"
        ;;
esac

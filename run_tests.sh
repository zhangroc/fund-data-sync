#!/bin/bash
# 基金净值数据同步 - 测试运行脚本

set -e

echo "=========================================="
echo "🧪 基金净值数据同步 - 单元测试套件"
echo "=========================================="
echo ""

cd /root/.openclaw/workspace/fund-data-sync

# 检查虚拟环境
if [ ! -d ".venv" ]; then
    echo "❌ 虚拟环境不存在，请先创建"
    exit 1
fi

# 激活虚拟环境
source .venv/bin/activate

# 安装测试依赖（如果缺失）
pip install -q pytest pytest-asyncio pytest-mock pytest-cov 2>/dev/null

echo "📋 测试文件:"
echo "  - tests/test_data_pipeline.py  (数据处理流水线)"
echo "  - tests/test_fetcher.py        (数据采集层)"
echo "  - tests/test_sync_service.py   (业务服务层)"
echo "  - tests/test_quality_check.py  (质量检查)"
echo ""

# 解析参数
TEST_FILE="${1:-all}"
VERBOSE="${2:-v}"

run_tests() {
    local test_pattern=$1
    local description=$2
    
    echo "🔍 运行测试：$description"
    echo "------------------------------------------"
    
    if [ "$VERBOSE" = "v" ]; then
        python -m pytest $test_pattern -v --tb=short
    else
        python -m pytest $test_pattern --tb=short
    fi
    
    echo ""
}

case "$TEST_FILE" in
    "all")
        echo "🚀 运行所有测试..."
        echo ""
        run_tests "tests/test_data_pipeline.py" "数据处理流水线测试"
        run_tests "tests/test_fetcher.py" "数据采集层测试"
        run_tests "tests/test_sync_service.py" "业务服务层测试"
        
        echo "=========================================="
        echo "✅ 所有测试完成！"
        echo "=========================================="
        ;;
    
    "pipeline")
        run_tests "tests/test_data_pipeline.py" "数据处理流水线测试"
        ;;
    
    "fetcher")
        run_tests "tests/test_fetcher.py" "数据采集层测试"
        ;;
    
    "service")
        run_tests "tests/test_sync_service.py" "业务服务层测试"
        ;;
    
    "cleaner")
        run_tests "tests/test_data_pipeline.py::TestDataCleaner" "数据清洗测试"
        ;;
    
    "validator")
        run_tests "tests/test_data_pipeline.py::TestDataValidator" "数据校验测试"
        ;;
    
    "scorer")
        run_tests "tests/test_data_pipeline.py::TestQualityScorer" "质量评分测试"
        ;;
    
    *)
        # 运行指定的测试文件
        run_tests "tests/$TEST_FILE" "自定义测试"
        ;;
esac

# 生成覆盖率报告（可选）
if [ "${3:-}" = "cov" ]; then
    echo "📊 生成覆盖率报告..."
    python -m pytest tests/ --cov=. --cov-report=html --cov-report=term-missing
    echo ""
    echo "📄 HTML 报告已生成：htmlcov/index.html"
fi

echo "✨ 测试运行完成！"

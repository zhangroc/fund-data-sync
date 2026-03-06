# 基金净值数据同步 - 单元测试套件

## 📋 测试覆盖

本测试套件覆盖基金净值数据同步的核心逻辑，分为 4 个主要测试文件：

### 1. **test_data_pipeline.py** - 数据处理流水线测试
覆盖阶段：
- ✅ 数据清洗 (DataCleaner)
- ✅ 数据转换 (DataTransformer)
- ✅ 数据校验 (DataValidator)
- ✅ 质量评分 (QualityScorer)
- ✅ 集成测试（完整流水线）
- ✅ 边界条件测试
- ✅ 性能测试

**测试用例数**: 30+

### 2. **test_fetcher.py** - 数据采集层测试
覆盖内容：
- ✅ 天天基金采集器 (TiantianFetcher)
- ✅ 多源采集器 (MultiSourceFetcher)
- ✅ 数据解析
- ✅ 错误处理
- ✅ 并发控制
- ✅ 重试机制

**测试用例数**: 25+

### 3. **test_sync_service.py** - 业务服务层测试
覆盖内容：
- ✅ 每日增量更新 (sync_daily_update)
- ✅ 历史数据回补 (backfill_history)
- ✅ 质量检查 (quality_check)
- ✅ 数据库操作
- ✅ 任务进度追踪
- ✅ 辅助方法

**测试用例数**: 30+

### 4. **test_quality_check.py** - 已有质量检查测试
（已存在的测试文件）

---

## 🚀 快速开始

### 运行所有测试

```bash
cd /root/.openclaw/workspace/fund-data-sync

# 激活虚拟环境
source .venv/bin/activate

# 运行所有测试
python -m pytest tests/ -v

# 运行所有测试（带覆盖率报告）
python -m pytest tests/ -v --cov=. --cov-report=html
```

### 运行特定测试文件

```bash
# 只运行数据处理流水线测试
python -m pytest tests/test_data_pipeline.py -v

# 只运行采集器测试
python -m pytest tests/test_fetcher.py -v

# 只运行服务层测试
python -m pytest tests/test_sync_service.py -v
```

### 运行特定测试类

```bash
# 只运行数据清洗测试
python -m pytest tests/test_data_pipeline.py::TestDataCleaner -v

# 只运行每日更新测试
python -m pytest tests/test_sync_service.py::TestDailyUpdate -v
```

### 运行特定测试用例

```bash
# 运行单个测试
python -m pytest tests/test_data_pipeline.py::TestDataCleaner::test_clean_normal_records -v

# 运行匹配模式的测试
python -m pytest tests/test_data_pipeline.py -k "test_clean" -v
```

---

## 📊 测试报告

### 生成 HTML 报告

```bash
python -m pytest tests/ -v --html=reports/test_report.html --self-contained-html
```

### 生成覆盖率报告

```bash
# HTML 格式
python -m pytest tests/ -v --cov=. --cov-report=html

# 终端显示
python -m pytest tests/ -v --cov=. --cov-report=term-missing

# XML 格式（用于 CI/CD）
python -m pytest tests/ -v --cov=. --cov-report=xml
```

查看覆盖率报告：
```bash
# 在浏览器中打开
firefox htmlcov/index.html
```

---

## 🧪 测试用例详解

### 数据清洗测试 (TestDataCleaner)

| 测试用例 | 说明 | 预期结果 |
|---------|------|---------|
| `test_clean_normal_records` | 清洗正常数据 | 无异常，全部通过 |
| `test_clean_zero_nav` | 净值为零 | 标记异常 |
| `test_clean_negative_nav` | 负净值 | 标记异常 |
| `test_clean_too_low_nav` | 净值过低 (<0.01) | 标记异常 |
| `test_clean_too_high_nav` | 净值过高 (>10000) | 标记异常 |
| `test_clean_abnormal_daily_return` | 日收益率异常 (>20%) | 标记异常 |
| `test_clean_accumulated_nav_mismatch` | 累计净值不匹配 | 标记异常 |
| `test_clean_with_dividend` | 分红日处理 | 正常通过 |
| `test_deduplicate_records` | 去重功能 | 去除重复记录 |

### 数据转换测试 (TestDataTransformer)

| 测试用例 | 说明 | 预期结果 |
|---------|------|---------|
| `test_calculate_daily_return_basic` | 基本收益率计算 | 正确计算 |
| `test_calculate_daily_return_with_dividend` | 含分红收益率 | 考虑分红 |
| `test_calculate_daily_return_single_record` | 单条记录 | 无收益率 |
| `test_normalize_source_name` | 数据源标准化 | 正确映射 |

### 数据校验测试 (TestDataValidator)

| 测试用例 | 说明 | 预期结果 |
|---------|------|---------|
| `test_validate_complete_data` | 完整数据校验 | 无致命错误 |
| `test_validate_missing_data` | 缺失数据校验 | 有警告 |
| `test_validate_abnormal_return` | 异常收益率 | 有错误 |
| `test_validate_empty_records` | 空数据集 | 有严重错误 |
| `test_validate_result_structure` | 结果结构验证 | 结构正确 |

### 质量评分测试 (TestQualityScorer)

| 测试用例 | 说明 | 预期结果 |
|---------|------|---------|
| `test_calculate_score_excellent` | 优秀评分 | ≥90 分 |
| `test_calculate_score_poor` | 较差评分 | <60 分 |
| `test_calculate_score_weights` | 维度权重 | 包含所有维度 |
| `test_quality_grade_boundaries` | 等级边界 | 边界正确 |

### 采集器测试 (TestTiantianFetcher)

| 测试用例 | 说明 | 预期结果 |
|---------|------|---------|
| `test_parse_nav_response` | 响应解析 | 正确解析 |
| `test_fetch_latest_nav` | 获取最新净值 | 返回记录 |
| `test_fetch_empty_response` | 空响应 | 返回空列表 |
| `test_fetch_http_error` | HTTP 错误 | 返回空列表 |
| `test_fetch_timeout` | 超时处理 | 返回空列表 |
| `test_rate_limiting` | 速率限制 | 有延迟 |

### 服务层测试 (TestDailyUpdate)

| 测试用例 | 说明 | 预期结果 |
|---------|------|---------|
| `test_sync_daily_update_basic` | 基本更新 | 成功 |
| `test_sync_daily_update_with_specific_funds` | 指定基金 | 成功 |
| `test_sync_daily_update_partial_failure` | 部分失败 | partial 状态 |
| `test_sync_daily_update_empty_list` | 空列表 | 成功 |
| `test_sync_daily_update_validation_errors` | 校验错误 | 统计错误数 |

---

## 🔧 测试配置

### pytest.ini

在项目根目录创建 `pytest.ini`：

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
asyncio_mode = auto
addopts = -v --tb=short --strict-markers
markers =
    slow: marks tests as slow (deselect with '-m "not slow"')
    integration: marks tests as integration tests
    unit: marks tests as unit tests
```

### conftest.py

创建 `tests/conftest.py` 提供共享 fixture：

```python
"""
Pytest 共享配置和 Fixture
"""
import pytest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, Mock

from models.entities import NavRecord


@pytest.fixture
def sample_nav_records():
    """提供样本净值记录"""
    return [
        NavRecord(
            fund_code="000001",
            nav_date=date.today() - timedelta(days=i),
            nav=Decimal(str(1.0 + i * 0.01)),
            accumulated_nav=Decimal(str(1.0 + i * 0.01)),
            source="tiantian"
        )
        for i in range(10)
    ]


@pytest.fixture
def mock_db_session():
    """提供 Mock 数据库会话"""
    session = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def mock_fetcher():
    """提供 Mock 数据采集器"""
    fetcher = AsyncMock()
    fetcher.batch_fetch_nav = AsyncMock(return_value={})
    return fetcher
```

---

## 📈 测试覆盖率目标

| 模块 | 当前覆盖率 | 目标覆盖率 |
|------|-----------|-----------|
| `processor/cleaner.py` | - | 90% |
| `validator/validator.py` | - | 85% |
| `fetcher/tiantian.py` | - | 80% |
| `fetcher/multi_source.py` | - | 80% |
| `service/sync_service.py` | - | 85% |
| **总体** | - | **85%** |

---

## 🐛 常见问题

### Q1: 测试失败 "ModuleNotFoundError: No module named 'xxx'"

**解决**: 确保激活了虚拟环境
```bash
source .venv/bin/activate
```

### Q2: 异步测试报错 "no running event loop"

**解决**: 确保安装了 pytest-asyncio
```bash
pip install pytest-asyncio
```

并在 `pytest.ini` 中设置 `asyncio_mode = auto`

### Q3: 数据库连接失败

**解决**: 单元测试应该使用 Mock，不需要真实数据库
- 检查是否正确使用了 `@patch` 装饰器
- 确保 Mock 对象正确配置

### Q4: 测试运行太慢

**解决**: 
```bash
# 跳过慢速测试
python -m pytest tests/ -v -m "not slow"

# 只运行单元测试
python -m pytest tests/ -v -m unit
```

---

## 🎯 最佳实践

### 1. 测试命名规范
```python
def test_<功能>_<场景>_<预期结果>():
    # 例如
    def test_clean_zero_nav_should_mark_anomaly():
        ...
```

### 2. 使用 Fixture 复用代码
```python
@pytest.fixture
def sample_records():
    return create_test_records(10)

def test_something(sample_records):
    # 直接使用
    ...
```

### 3. Mock 外部依赖
```python
@patch('service.sync_service.get_async_db')
@patch.object(service.fetcher, 'batch_fetch_nav', new_callable=AsyncMock)
async def test_something(mock_fetch, mock_db):
    ...
```

### 4. 测试边界条件
```python
def test_empty_list():
    result = cleaner.clean([])
    assert result == ([], [])

def test_single_record():
    ...

def test_very_large_value():
    ...
```

### 5. 断言明确
```python
# ❌ 不好
assert result

# ✅ 好
assert len(result) == 5
assert result[0].nav == Decimal("1.2345")
assert isinstance(result[0], NavRecord)
```

---

## 🔄 CI/CD 集成

### GitHub Actions 示例

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: 3.12
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r requirements.txt
        pip install pytest pytest-async pytest-cov
    
    - name: Run tests
      run: |
        pytest tests/ -v --cov=. --cov-report=xml
    
    - name: Upload coverage
      uses: codecov/codecov-action@v2
      with:
        file: ./coverage.xml
```

---

## 📚 参考资源

- [pytest 官方文档](https://docs.pytest.org/)
- [pytest-asyncio](https://github.com/pytest-dev/pytest-asyncio)
- [unittest.mock](https://docs.python.org/3/library/unittest.mock.html)
- [代码覆盖率最佳实践](https://pytest-cov.readthedocs.io/)

---

## 📞 支持

如有测试相关问题，请查看：
- 测试日志输出
- 覆盖率报告
- CI/CD 运行记录

或联系开发团队。

**最后更新**: 2026-03-04
**测试版本**: pytest 8.0+

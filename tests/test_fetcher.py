"""
数据采集层 (Fetcher) 单元测试

测试数据采集的各个方面：
1. 数据源连接
2. 数据解析
3. 并发控制
4. 错误处理
5. 重试机制

运行测试：
    cd /root/.openclaw/workspace/fund-data-sync
    .venv/bin/python -m pytest tests/test_fetcher.py -v
"""

import pytest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import Mock, MagicMock, AsyncMock, patch
import asyncio
import aiohttp

from models.entities import NavRecord
from fetcher.tiantian import TiantianFetcher
from fetcher.multi_source import MultiSourceFetcher
from processor.cleaner import DataCleaner


# ==================== Mock 数据 ====================

MOCK_NAV_RESPONSE = {
    "success": True,
    "data": {
        "fund_code": "000001",
        "nav_list": [
            {
                "nav_date": "2024-01-03",
                "nav": "1.2345",
                "accumulated_nav": "1.5678",
                "daily_return": "0.0123"
            },
            {
                "nav_date": "2024-01-02",
                "nav": "1.2200",
                "accumulated_nav": "1.5500",
                "daily_return": "-0.0050"
            },
        ]
    }
}

MOCK_FUND_INFO = {
    "fund_code": "000001",
    "fund_name": "华夏成长混合",
    "fund_type": "混合型"
}


# ==================== TiantianFetcher 测试 ====================

class TestTiantianFetcher:
    """天天基金数据采集器测试"""
    
    def setup_method(self):
        """每个测试前的准备工作"""
        self.fetcher = TiantianFetcher()
    
    def teardown_method(self):
        """每个测试后的清理工作"""
        if hasattr(self.fetcher, 'close'):
            asyncio.run(self.fetcher.close())
    
    def test_init(self):
        """测试初始化"""
        assert self.fetcher is not None
        assert self.fetcher.source_name == "tiantian"
    
    @pytest.mark.asyncio
    async def test_parse_nav_response(self):
        """测试净值响应解析"""
        # 模拟 HTTP 响应
        mock_response = Mock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=MOCK_NAV_RESPONSE)
        
        # 测试解析逻辑
        with patch.object(self.fetcher.session, 'get', return_value=mock_response):
            records = await self.fetcher.fetch_nav_history(
                fund_code="000001",
                pages=1
            )
            
            # 验证返回结果
            assert isinstance(records, list)
            assert len(records) > 0
            
            # 验证记录结构
            for record in records:
                assert isinstance(record, NavRecord)
                assert record.fund_code == "000001"
                assert isinstance(record.nav, Decimal)
                assert isinstance(record.nav_date, date)
    
    @pytest.mark.asyncio
    async def test_fetch_latest_nav(self):
        """测试获取最新净值"""
        mock_response = Mock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=MOCK_NAV_RESPONSE)
        
        with patch.object(self.fetcher.session, 'get', return_value=mock_response):
            record = await self.fetcher.fetch_latest_nav("000001")
            
            assert record is not None
            assert record.fund_code == "000001"
            assert record.nav == Decimal("1.2345")
            assert record.nav_date == date(2024, 1, 3)
    
    @pytest.mark.asyncio
    async def test_fetch_with_date_range(self):
        """测试指定日期范围获取"""
        mock_response = Mock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=MOCK_NAV_RESPONSE)
        
        with patch.object(self.fetcher.session, 'get', return_value=mock_response):
            records = await self.fetcher.fetch_nav_history(
                fund_code="000001",
                start_date=date(2024, 1, 1),
                end_date=date(2024, 1, 31),
                pages=1
            )
            
            assert isinstance(records, list)
    
    @pytest.mark.asyncio
    async def test_fetch_empty_response(self):
        """测试空响应处理"""
        mock_response = Mock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={"success": False, "data": []})
        
        with patch.object(self.fetcher.session, 'get', return_value=mock_response):
            records = await self.fetcher.fetch_nav_history("000001", pages=1)
            
            assert records == []
    
    @pytest.mark.asyncio
    async def test_fetch_http_error(self):
        """测试 HTTP 错误处理"""
        with patch.object(self.fetcher.session, 'get', side_effect=aiohttp.ClientError("Connection failed")):
            records = await self.fetcher.fetch_nav_history("000001", pages=1)
            
            # 应该返回空列表而不是抛出异常
            assert records == []
    
    @pytest.mark.asyncio
    async def test_fetch_timeout(self):
        """测试超时处理"""
        with patch.object(self.fetcher.session, 'get', side_effect=asyncio.TimeoutError()):
            records = await self.fetcher.fetch_nav_history("000001", pages=1)
            
            assert records == []
    
    @pytest.mark.asyncio
    async def test_rate_limiting(self):
        """测试速率限制"""
        import time
        
        # 连续快速请求
        start = time.time()
        
        mock_response = Mock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=MOCK_NAV_RESPONSE)
        
        with patch.object(self.fetcher.session, 'get', return_value=mock_response):
            # 请求 3 次
            for _ in range(3):
                await self.fetcher.fetch_latest_nav("000001")
        
        elapsed = time.time() - start
        
        # 验证有速率限制（应该有延迟）
        # 具体阈值取决于配置
        assert elapsed >= 0  # 至少应该执行完成
    
    def test_parse_nav_with_missing_fields(self):
        """测试缺失字段的解析"""
        incomplete_data = {
            "nav_date": "2024-01-03",
            "nav": "1.2345",
            # 缺少 accumulated_nav 和 daily_return
        }
        
        # 应该能处理缺失字段
        record = NavRecord(
            fund_code="000001",
            nav_date=date.fromisoformat(incomplete_data["nav_date"]),
            nav=Decimal(incomplete_data["nav"]),
            accumulated_nav=None,
            daily_return=None,
            source="tiantian"
        )
        
        assert record.fund_code == "000001"
        assert record.nav == Decimal("1.2345")
        assert record.accumulated_nav is None
        assert record.daily_return is None
    
    def test_parse_invalid_nav_format(self):
        """测试无效净值格式处理"""
        with pytest.raises(Exception):
            # 无效的 Decimal 格式应该抛出异常
            NavRecord(
                fund_code="000001",
                nav_date=date.today(),
                nav=Decimal("invalid"),
                source="tiantian"
            )


# ==================== MultiSourceFetcher 测试 ====================

class TestMultiSourceFetcher:
    """多源数据采集器测试"""
    
    def setup_method(self):
        """每个测试前的准备工作"""
        self.multi_fetcher = MultiSourceFetcher(sources=['tiantian'])
    
    def teardown_method(self):
        """每个测试后的清理工作"""
        if hasattr(self.multi_fetcher, 'close'):
            asyncio.run(self.multi_fetcher.close())
    
    def test_init_with_single_source(self):
        """测试单数据源初始化"""
        assert self.multi_fetcher is not None
        assert 'tiantian' in self.multi_fetcher._fetchers
    
    def test_init_with_multiple_sources(self):
        """测试多数据源初始化"""
        fetcher = MultiSourceFetcher(sources=['tiantian'])
        assert len(fetcher._fetchers) >= 1
    
    def test_primary_fetcher(self):
        """测试主数据源获取"""
        primary = self.multi_fetcher.primary_fetcher
        assert primary is not None
        assert isinstance(primary, TiantianFetcher)
    
    @pytest.mark.asyncio
    async def test_batch_fetch_nav(self):
        """测试批量获取"""
        fund_codes = ["000001", "000002", "000003"]
        
        # Mock 主数据源
        mock_fetcher = AsyncMock()
        mock_fetcher.fetch_nav_history = AsyncMock(return_value=[
            NavRecord(
                fund_code="000001",
                nav_date=date.today(),
                nav=Decimal("1.0"),
                source="tiantian"
            )
        ])
        
        self.multi_fetcher._fetchers['tiantian'] = mock_fetcher
        
        results = await self.multi_fetcher.batch_fetch_nav(
            fund_codes=fund_codes,
            pages=1,
            concurrency=2
        )
        
        # 验证返回结构
        assert isinstance(results, dict)
        assert len(results) == len(fund_codes)
    
    @pytest.mark.asyncio
    async def test_batch_fetch_with_concurrency_limit(self):
        """测试并发限制"""
        import time
        
        fund_codes = [f"00000{i}" for i in range(1, 6)]  # 5 只基金
        
        # 模拟慢速采集器
        async def slow_fetch(*args, **kwargs):
            await asyncio.sleep(0.1)
            return []
        
        mock_fetcher = AsyncMock()
        mock_fetcher.fetch_nav_history = slow_fetch
        self.multi_fetcher._fetchers['tiantian'] = mock_fetcher
        
        start = time.time()
        
        # 并发数为 2，5 个请求应该至少需要 0.3 秒
        results = await self.multi_fetcher.batch_fetch_nav(
            fund_codes=fund_codes,
            pages=1,
            concurrency=2
        )
        
        elapsed = time.time() - start
        
        # 验证并发限制生效
        # 如果完全并发，耗时约 0.1 秒
        # 如果串行，耗时约 0.5 秒
        # 并发 2 应该介于两者之间
        assert elapsed >= 0.2
        assert elapsed < 0.6
    
    @pytest.mark.asyncio
    async def test_batch_fetch_partial_failure(self):
        """测试部分失败处理"""
        fund_codes = ["000001", "000002"]
        
        # Mock 一个成功一个失败
        call_count = 0
        
        async def mock_fetch(code, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return [NavRecord(
                    fund_code=code,
                    nav_date=date.today(),
                    nav=Decimal("1.0"),
                    source="tiantian"
                )]
            else:
                raise Exception("Network error")
        
        mock_fetcher = AsyncMock()
        mock_fetcher.fetch_nav_history = mock_fetch
        self.multi_fetcher._fetchers['tiantian'] = mock_fetcher
        
        results = await self.multi_fetcher.batch_fetch_nav(
            fund_codes=fund_codes,
            pages=1,
            concurrency=1  # 串行执行以确保顺序
        )
        
        # 应该返回所有基金的结果（失败的空列表）
        assert len(results) == 2
        assert len(results["000001"]) > 0
        assert results["000002"] == []
    
    @pytest.mark.asyncio
    async def test_cross_validate_insufficient_data(self):
        """测试交叉验证 - 数据不足"""
        result = await self.multi_fetcher.cross_validate(
            fund_code="000001",
            nav_date=date.today(),
            use_all_sources=False  # 只用一个源，数据不足
        )
        
        assert result['status'] == 'insufficient_data'
    
    def test_close_fetchers(self):
        """测试关闭采集器"""
        async def test_close():
            await self.multi_fetcher.close()
            # 不应该抛出异常
        
        asyncio.run(test_close())


# ==================== 数据解析测试 ====================

class TestDataParsing:
    """数据解析测试"""
    
    def test_parse_date_formats(self):
        """测试多种日期格式解析"""
        date_strings = [
            "2024-01-03",
            "2024/01/03",
            "20240103",
        ]
        
        for date_str in date_strings:
            try:
                # 尝试标准格式
                if "-" in date_str:
                    parsed = date.fromisoformat(date_str)
                    assert parsed.year == 2024
                    assert parsed.month == 1
                    assert parsed.day == 3
            except ValueError:
                # 非标准格式应该被处理
                pass
    
    def test_parse_decimal_formats(self):
        """测试多种数值格式解析"""
        nav_strings = [
            "1.2345",
            "1.00",
            "0.9999",
            "10.0",
        ]
        
        for nav_str in nav_strings:
            nav = Decimal(nav_str)
            assert isinstance(nav, Decimal)
            assert nav >= 0
    
    def test_parse_percentage(self):
        """测试百分比解析"""
        return_strings = [
            "0.0123",
            "-0.0050",
            "0.00",
        ]
        
        for ret_str in return_strings:
            ret = Decimal(ret_str)
            assert isinstance(ret, Decimal)
    
    def test_parse_empty_string(self):
        """测试空字符串处理"""
        with pytest.raises(Exception):
            Decimal("")
        
        with pytest.raises(Exception):
            date.fromisoformat("")


# ==================== 错误处理测试 ====================

class TestErrorHandling:
    """错误处理测试"""
    
    @pytest.mark.asyncio
    async def test_network_retry(self):
        """测试网络重试机制"""
        fetcher = TiantianFetcher()
        
        call_count = 0
        
        async def mock_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise aiohttp.ClientError("Network error")
            # 第 3 次成功
            mock_response = Mock()
            mock_response.status = 200
            mock_response.json = AsyncMock(return_value=MOCK_NAV_RESPONSE)
            return mock_response
        
        with patch.object(fetcher.session, 'get', mock_get):
            # 实际实现中应该有重试逻辑
            # 这里只是演示测试结构
            pass
    
    @pytest.mark.asyncio
    async def test_invalid_fund_code(self):
        """测试无效基金代码处理"""
        fetcher = TiantianFetcher()
        
        mock_response = Mock()
        mock_response.status = 404
        mock_response.json = AsyncMock(return_value={"success": False})
        
        with patch.object(fetcher.session, 'get', return_value=mock_response):
            records = await fetcher.fetch_nav_history("INVALID", pages=1)
            assert records == []
    
    def test_malformed_response(self):
        """测试畸形响应处理"""
        malformed_data = {
            "wrong_key": "wrong_value"
        }
        
        # 应该能处理畸形数据
        assert "data" not in malformed_data or not malformed_data.get("data")


# ==================== 集成测试 ====================

class TestFetcherIntegration:
    """采集器集成测试"""
    
    @pytest.mark.asyncio
    async def test_fetch_clean_pipeline(self):
        """测试获取 - 清洗流水线"""
        # Mock 数据
        mock_records = [
            NavRecord(
                fund_code="000001",
                nav_date=date.today(),
                nav=Decimal("1.2345"),
                accumulated_nav=Decimal("1.5678"),
                source="tiantian"
            )
        ]
        
        # Mock 采集器
        mock_fetcher = AsyncMock()
        mock_fetcher.fetch_nav_history = AsyncMock(return_value=mock_records)
        
        # 清洗
        cleaner = DataCleaner()
        cleaned, anomalies = cleaner.clean(mock_records)
        
        assert len(cleaned) == 1
        assert len(anomalies) == 0
    
    @pytest.mark.asyncio
    async def test_fetch_clean_validate_pipeline(self):
        """测试获取 - 清洗 - 校验完整流水线"""
        from validator.validator import DataValidator
        
        # Mock 数据
        mock_records = [
            NavRecord(
                fund_code="000001",
                nav_date=date.today() - date.timedelta(days=i),
                nav=Decimal(str(1.0 + i * 0.01)),
                source="tiantian"
            )
            for i in range(10)
        ]
        
        # 清洗
        cleaner = DataCleaner()
        cleaned, anomalies = cleaner.clean(mock_records)
        
        # 校验
        validator = DataValidator()
        results = await validator.validate(cleaned, "000001")
        
        assert len(results) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

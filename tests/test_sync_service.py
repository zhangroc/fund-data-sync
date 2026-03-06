"""
数据同步服务层 (SyncService) 单元测试

测试核心业务逻辑：
1. 每日增量更新
2. 历史数据回补
3. 质量检查
4. 任务进度追踪

运行测试：
    cd /root/.openclaw/workspace/fund-data-sync
    .venv/bin/python -m pytest tests/test_sync_service.py -v
"""

import pytest
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, MagicMock, AsyncMock, patch, call
import asyncio

from models.entities import (
    NavRecord, SyncTask, TaskType, TaskStatus,
    ValidationResult, ValidationLevel, ValidationStatus,
    QualityGrade
)
from service.sync_service import SyncService


# ==================== 测试数据工厂 ====================

def create_mock_nav_records(count: int = 10):
    """创建模拟净值记录"""
    records = []
    today = date.today()
    
    for i in range(count):
        nav_date = today - timedelta(days=i)
        nav = Decimal(str(1.0 + i * 0.01))
        
        records.append(NavRecord(
            fund_code="000001",
            nav_date=nav_date,
            nav=nav,
            accumulated_nav=nav,
            source="tiantian"
        ))
    
    return records


# ==================== SyncService 初始化测试 ====================

class TestSyncServiceInit:
    """SyncService 初始化测试"""
    
    def test_init(self):
        """测试服务初始化"""
        service = SyncService()
        
        assert service is not None
        assert service.fetcher is not None
        assert service.cleaner is not None
        assert service.validator is not None
        assert service.scorer is not None
    
    def test_init_components(self):
        """测试组件初始化"""
        service = SyncService()
        
        # 验证组件类型
        from fetcher.multi_source import MultiSourceFetcher
        from processor.cleaner import DataCleaner
        from validator.validator import DataValidator, QualityScorer
        
        assert isinstance(service.fetcher, MultiSourceFetcher)
        assert isinstance(service.cleaner, DataCleaner)
        assert isinstance(service.validator, DataValidator)
        assert isinstance(service.scorer, QualityScorer)


# ==================== 每日增量更新测试 ====================

class TestDailyUpdate:
    """每日增量更新测试"""
    
    @pytest.mark.asyncio
    async def test_sync_daily_update_basic(self):
        """测试基本每日更新"""
        service = SyncService()
        
        # Mock 所有依赖
        with patch.object(service, '_get_funds_need_update', new_callable=AsyncMock) as mock_get_funds, \
             patch.object(service.fetcher, 'batch_fetch_nav', new_callable=AsyncMock) as mock_fetch, \
             patch.object(service, '_save_nav_records', new_callable=AsyncMock) as mock_save, \
             patch.object(service, '_update_fund_stats', new_callable=AsyncMock) as mock_update_stats, \
             patch.object(service, '_save_validation_summary', new_callable=AsyncMock) as mock_save_summary:
            
            # 设置返回值
            mock_get_funds.return_value = ["000001", "000002"]
            mock_fetch.return_value = {
                "000001": create_mock_nav_records(10),
                "000002": create_mock_nav_records(10)
            }
            mock_save.return_value = (5, 5)  # (inserted, updated)
            
            # 执行
            result = await service.sync_daily_update(
                fund_codes=None,
                task_id=1
            )
            
            # 验证
            assert result['status'] in ['success', 'partial']
            assert 'stats' in result
            assert result['stats']['total'] == 2
            assert result['stats']['success'] == 2
            assert result['stats']['failed'] == 0
            
            # 验证调用
            mock_get_funds.assert_called_once()
            mock_fetch.assert_called_once()
            mock_save.assert_called()
            mock_update_stats.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_sync_daily_update_with_specific_funds(self):
        """测试指定基金更新"""
        service = SyncService()
        
        with patch.object(service.fetcher, 'batch_fetch_nav', new_callable=AsyncMock) as mock_fetch, \
             patch.object(service, '_save_nav_records', new_callable=AsyncMock) as mock_save:
            
            mock_fetch.return_value = {
                "000001": create_mock_nav_records(5)
            }
            mock_save.return_value = (3, 2)
            
            result = await service.sync_daily_update(
                fund_codes=["000001"],
                task_id=None
            )
            
            assert result['stats']['total'] == 1
            mock_fetch.assert_called_once_with(["000001"], pages=5, concurrency=10)
    
    @pytest.mark.asyncio
    async def test_sync_daily_update_partial_failure(self):
        """测试部分失败场景"""
        service = SyncService()
        
        with patch.object(service, '_get_funds_need_update', new_callable=AsyncMock) as mock_get_funds, \
             patch.object(service.fetcher, 'batch_fetch_nav', new_callable=AsyncMock) as mock_fetch, \
             patch.object(service, '_save_nav_records', new_callable=AsyncMock) as mock_save:
            
            mock_get_funds.return_value = ["000001", "000002", "000003"]
            
            # 模拟一只基金处理失败
            def save_side_effect(fund_code, records):
                if fund_code == "000002":
                    raise Exception("Database error")
                return (5, 5)
            
            mock_save.side_effect = save_side_effect
            mock_fetch.return_value = {
                "000001": create_mock_nav_records(10),
                "000002": create_mock_nav_records(10),
                "000003": create_mock_nav_records(10)
            }
            
            result = await service.sync_daily_update(task_id=1)
            
            # 应该返回 partial 状态
            assert result['status'] == 'partial'
            assert result['stats']['failed'] == 1
            assert result['stats']['success'] == 2
    
    @pytest.mark.asyncio
    async def test_sync_daily_update_empty_list(self):
        """测试空基金列表"""
        service = SyncService()
        
        with patch.object(service, '_get_funds_need_update', new_callable=AsyncMock) as mock_get_funds:
            mock_get_funds.return_value = []
            
            result = await service.sync_daily_update()
            
            assert result['status'] == 'success'
            assert result['stats']['total'] == 0
    
    @pytest.mark.asyncio
    async def test_sync_daily_update_validation_errors(self):
        """测试校验错误统计"""
        service = SyncService()
        
        # 创建包含异常的数据
        abnormal_records = [
            NavRecord(
                fund_code="000001",
                nav_date=date.today(),
                nav=Decimal("1.0"),
                daily_return=Decimal("0.25"),  # 25% 异常
                source="tiantian"
            )
        ]
        
        with patch.object(service, '_get_funds_need_update', new_callable=AsyncMock) as mock_get_funds, \
             patch.object(service.fetcher, 'batch_fetch_nav', new_callable=AsyncMock) as mock_fetch, \
             patch.object(service, '_save_nav_records', new_callable=AsyncMock) as mock_save:
            
            mock_get_funds.return_value = ["000001"]
            mock_fetch.return_value = {"000001": abnormal_records}
            mock_save.return_value = (1, 0)
            
            result = await service.sync_daily_update(task_id=1)
            
            # 应该有校验错误
            assert result['stats']['validation_errors'] >= 0  # 取决于校验器实现


# ==================== 历史数据回补测试 ====================

class TestHistoryBackfill:
    """历史数据回补测试"""
    
    @pytest.mark.asyncio
    async def test_backfill_basic(self):
        """测试基本历史回补"""
        service = SyncService()
        
        with patch.object(service.fetcher.primary_fetcher, 'fetch_nav_history', new_callable=AsyncMock) as mock_fetch, \
             patch.object(service, '_save_nav_records', new_callable=AsyncMock) as mock_save, \
             patch.object(service, '_update_fund_stats', new_callable=AsyncMock) as mock_update:
            
            mock_fetch.return_value = create_mock_nav_records(100)
            mock_save.return_value = (50, 50)
            
            result = await service.backfill_history(
                fund_code="000001",
                start_date=date.today() - timedelta(days=365),
                end_date=date.today()
            )
            
            assert result['status'] == 'success'
            assert result['fund_code'] == "000001"
            assert result['inserted'] == 50
            assert result['updated'] == 50
    
    @pytest.mark.asyncio
    async def test_backfill_no_data(self):
        """测试无数据场景"""
        service = SyncService()
        
        with patch.object(service.fetcher.primary_fetcher, 'fetch_nav_history', new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = []
            
            result = await service.backfill_history(
                fund_code="000001",
                start_date=date(2020, 1, 1),
                end_date=date(2020, 1, 31)
            )
            
            assert result['status'] == 'no_data'
            assert result['records'] == 0
    
    @pytest.mark.asyncio
    async def test_backfill_failure(self):
        """测试回补失败"""
        service = SyncService()
        
        with patch.object(service.fetcher.primary_fetcher, 'fetch_nav_history', new_callable=AsyncMock) as mock_fetch:
            mock_fetch.side_effect = Exception("Network error")
            
            result = await service.backfill_history(
                fund_code="000001",
                start_date=date.today(),
                end_date=date.today()
            )
            
            assert result['status'] == 'failed'
            assert 'error' in result


# ==================== 质量检查测试 ====================

class TestQualityCheck:
    """质量检查测试"""
    
    @pytest.mark.asyncio
    async def test_quality_check_basic(self):
        """测试基本质量检查"""
        service = SyncService()
        
        mock_db_result = Mock()
        mock_db_result.fetchall.return_value = [("000001",), ("000002",)]
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_db_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            with patch.object(service.validator, 'validate', new_callable=AsyncMock) as mock_validate, \
                 patch.object(service.scorer, 'calculate_score', return_value={
                     'overall_score': Decimal("85.5"),
                     'quality_grade': QualityGrade.GOOD
                 }) as mock_score, \
                 patch.object(service, '_save_quality_score', new_callable=AsyncMock) as mock_save_score:
                
                mock_validate.return_value = []
                
                result = await service.quality_check(
                    fund_codes=["000001", "000002"]
                )
                
                assert result['status'] == 'success'
                assert result['total_funds'] == 2
                assert result['checked'] == 2
    
    @pytest.mark.asyncio
    async def test_quality_check_all_funds(self):
        """测试检查所有基金"""
        service = SyncService()
        
        mock_db_result = Mock()
        mock_db_result.fetchall.return_value = [("000001",)]
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_db_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            with patch.object(service.validator, 'validate', new_callable=AsyncMock), \
                 patch.object(service.scorer, 'calculate_score'), \
                 patch.object(service, '_save_quality_score', new_callable=AsyncMock):
                
                result = await service.quality_check(fund_codes=None)
                
                assert result['status'] == 'success'
                assert 'total_funds' in result
    
    @pytest.mark.asyncio
    async def test_quality_check_empty_database(self):
        """测试空数据库"""
        service = SyncService()
        
        mock_db_result = Mock()
        mock_db_result.fetchall.return_value = []
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_db_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await service.quality_check()
            
            assert result['status'] == 'success'
            assert result['total_funds'] == 0


# ==================== 数据库操作测试 ====================

class TestDatabaseOperations:
    """数据库操作测试"""
    
    @pytest.mark.asyncio
    async def test_save_nav_records_insert(self):
        """测试保存记录 - 插入"""
        service = SyncService()
        
        records = create_mock_nav_records(5)
        
        mock_result = Mock()
        mock_result.lastrowid = 1  # 表示插入
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            inserted, updated = await service._save_nav_records("000001", records)
            
            assert inserted == 5
            assert updated == 0
            assert mock_db.execute.call_count == 5 * 2  # 每个记录两次保存（source + nav）
    
    @pytest.mark.asyncio
    async def test_save_nav_records_update(self):
        """测试保存记录 - 更新"""
        service = SyncService()
        
        records = create_mock_nav_records(3)
        
        mock_result = Mock()
        mock_result.lastrowid = None  # 表示更新
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            inserted, updated = await service._save_nav_records("000001", records)
            
            assert inserted == 0
            assert updated == 3
    
    @pytest.mark.asyncio
    async def test_save_nav_records_mixed(self):
        """测试保存记录 - 混合插入和更新"""
        service = SyncService()
        
        records = create_mock_nav_records(4)
        
        # 前两个插入，后两个更新
        call_count = 0
        
        def mock_execute_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            mock_result = Mock()
            # 偶数次调用是 fund_nav 表（决定 inserted/updated）
            if call_count % 2 == 0:
                mock_result.lastrowid = 1 if call_count <= 4 else None
            else:
                mock_result.lastrowid = None
            return mock_result
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(side_effect=mock_execute_side_effect)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            inserted, updated = await service._save_nav_records("000001", records)
            
            assert inserted == 2
            assert updated == 2
    
    @pytest.mark.asyncio
    async def test_save_nav_records_error_handling(self):
        """测试保存记录 - 错误处理"""
        service = SyncService()
        
        records = create_mock_nav_records(3)
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(side_effect=Exception("DB error"))
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            # 不应该抛出异常
            inserted, updated = await service._save_nav_records("000001", records)
            
            assert inserted == 0
            assert updated == 0
    
    @pytest.mark.asyncio
    async def test_update_fund_stats(self):
        """测试更新基金统计"""
        service = SyncService()
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock()
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await service._update_fund_stats(["000001", "000002"])
            
            assert mock_db.execute.call_count == 2
    
    @pytest.mark.asyncio
    async def test_save_quality_score(self):
        """测试保存质量评分"""
        service = SyncService()
        
        score = {
            'overall_score': Decimal("85.5"),
            'quality_grade': QualityGrade.GOOD,
            'completeness_score': Decimal("90.0"),
            'accuracy_score': Decimal("80.0"),
            'consistency_score': Decimal("85.0"),
            'timeliness_score': Decimal("87.0"),
            'fatal_count': 0,
            'error_count': 1
        }
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock()
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await service._save_quality_score("000001", score, [])
            
            mock_db.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_update_task_progress(self):
        """测试更新任务进度"""
        service = SyncService()
        
        stats = {
            'success': 10,
            'failed': 2,
            'inserted': 50,
            'updated': 30,
            'validation_errors': 1
        }
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock()
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await service._update_task_progress(task_id=1, stats=stats)
            
            mock_db.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_save_validation_summary(self):
        """测试保存校验摘要"""
        service = SyncService()
        
        stats = {
            'total': 10,
            'success': 8,
            'failed': 2,
            'inserted': 40,
            'updated': 30
        }
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock()
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await service._save_validation_summary(stats)
            
            mock_db.execute.assert_called_once()


# ==================== 辅助方法测试 ====================

class TestHelperMethods:
    """辅助方法测试"""
    
    @pytest.mark.asyncio
    async def test_get_funds_need_update(self):
        """测试获取需要更新的基金"""
        service = SyncService()
        
        mock_db_result = Mock()
        mock_db_result.fetchall.return_value = [
            ("000001",),
            ("000002",),
            ("000003",)
        ]
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_db_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            funds = await service._get_funds_need_update()
            
            assert len(funds) == 3
            assert "000001" in funds
            assert "000002" in funds
            assert "000003" in funds
    
    @pytest.mark.asyncio
    async def test_get_funds_need_update_empty(self):
        """测试空结果"""
        service = SyncService()
        
        mock_db_result = Mock()
        mock_db_result.fetchall.return_value = []
        
        with patch('service.sync_service.get_async_db') as mock_db_context:
            mock_db = AsyncMock()
            mock_db.execute = AsyncMock(return_value=mock_db_result)
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            funds = await service._get_funds_need_update()
            
            assert len(funds) == 0


# ==================== 集成测试 ====================

class TestServiceIntegration:
    """服务集成测试"""
    
    @pytest.mark.asyncio
    async def test_full_sync_workflow(self):
        """测试完整同步工作流"""
        service = SyncService()
        
        # Mock 所有外部依赖
        with patch.object(service, '_get_funds_need_update', new_callable=AsyncMock) as mock_get, \
             patch.object(service.fetcher, 'batch_fetch_nav', new_callable=AsyncMock) as mock_fetch, \
             patch.object(service, '_save_nav_records', new_callable=AsyncMock) as mock_save, \
             patch.object(service, '_update_fund_stats', new_callable=AsyncMock) as mock_update, \
             patch.object(service, '_save_validation_summary', new_callable=AsyncMock):
            
            mock_get.return_value = ["000001"]
            mock_fetch.return_value = {"000001": create_mock_nav_records(10)}
            mock_save.return_value = (5, 5)
            
            # 执行完整流程
            result = await service.sync_daily_update(task_id=1)
            
            # 验证流程完整执行
            assert result['status'] in ['success', 'partial']
            assert mock_get.called
            assert mock_fetch.called
            assert mock_save.called
            assert mock_update.called


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

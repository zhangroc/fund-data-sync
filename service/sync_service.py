"""
数据同步服务
"""
from datetime import date, datetime
from typing import List, Optional, Dict
from decimal import Decimal
import json
import asyncio

class DecimalEncoder(json.JSONEncoder):
    """自定义 JSON 编码器，支持 Decimal 类型"""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)

from sqlalchemy import text
from repository.database import get_async_db
from fetcher.multi_source import MultiSourceFetcher
from processor.cleaner import DataCleaner, DataTransformer
from validator.validator import DataValidator, QualityScorer
from models.entities import NavRecord, SyncTask, TaskType, TaskStatus


class SyncService:
    """数据同步服务"""
    
    def __init__(self):
        self.fetcher = MultiSourceFetcher()
        self.cleaner = DataCleaner()
        self.validator = DataValidator()
        self.scorer = QualityScorer()
    
    async def sync_daily_update(
        self,
        fund_codes: Optional[List[str]] = None,
        task_id: Optional[int] = None
    ) -> Dict:
        """
        每日增量更新
        
        Args:
            fund_codes: 指定基金代码列表，None表示全部
            task_id: 任务ID
        """
        start_time = datetime.now()
        stats = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'inserted': 0,
            'updated': 0,
            'validation_errors': 0
        }
        
        try:
            # 1. 获取需要更新的基金列表
            if fund_codes is None:
                fund_codes = await self._get_funds_need_update()
            
            stats['total'] = len(fund_codes)
            
            # 2. 批量获取净值数据
            nav_data = await self.fetcher.batch_fetch_nav(
                fund_codes,
                pages=5,  # 获取最近100条
                concurrency=10
            )
            
            # 3. 处理每只基金
            for fund_code, records in nav_data.items():
                try:
                    # 数据清洗
                    cleaned_records, anomalies = self.cleaner.clean(records)
                    
                    # 计算日收益率
                    cleaned_records = DataTransformer.calculate_daily_return(cleaned_records)
                    
                    # 数据校验
                    validation_results = await self.validator.validate(
                        cleaned_records, fund_code
                    )
                    
                    # 统计校验错误
                    fatal_errors = sum(1 for r in validation_results if r.validation_level == 'fatal')
                    if fatal_errors > 0:
                        stats['validation_errors'] += fatal_errors
                    
                    # 保存数据
                    inserted, updated = await self._save_nav_records(fund_code, cleaned_records)
                    stats['inserted'] += inserted
                    stats['updated'] += updated
                    stats['success'] += 1
                    
                except Exception as e:
                    print(f"处理 {fund_code} 失败: {e}")
                    stats['failed'] += 1
                
                # 更新任务进度
                if task_id:
                    await self._update_task_progress(task_id, stats)
            
            # 4. 更新基金统计信息
            await self._update_fund_stats(fund_codes)
            
            # 5. 保存校验日志
            await self._save_validation_summary(stats)
            
            return {
                'status': 'success' if stats['failed'] == 0 else 'partial',
                'stats': stats,
                'duration': (datetime.now() - start_time).seconds
            }
            
        except Exception as e:
            return {
                'status': 'failed',
                'error': str(e),
                'stats': stats,
                'duration': (datetime.now() - start_time).seconds
            }
    
    async def backfill_history(
        self,
        fund_code: str,
        start_date: date,
        end_date: date,
        task_id: Optional[int] = None
    ) -> Dict:
        """
        历史数据回补
        
        Args:
            fund_code: 基金代码
            start_date: 开始日期
            end_date: 结束日期
            task_id: 任务ID
        """
        start_time = datetime.now()
        
        try:
            # 获取历史净值
            records = await self.fetcher.primary_fetcher.fetch_nav_history(
                fund_code, start_date, end_date, pages=100
            )
            
            if not records:
                return {
                    'status': 'no_data',
                    'fund_code': fund_code,
                    'records': 0
                }
            
            # 清洗和校验
            cleaned, _ = self.cleaner.clean(records)
            cleaned = DataTransformer.calculate_daily_return(cleaned)
            
            # 保存
            inserted, updated = await self._save_nav_records(fund_code, cleaned)
            
            # 更新统计
            await self._update_fund_stats([fund_code])
            
            return {
                'status': 'success',
                'fund_code': fund_code,
                'inserted': inserted,
                'updated': updated,
                'total': len(cleaned),
                'duration': (datetime.now() - start_time).seconds
            }
            
        except Exception as e:
            return {
                'status': 'failed',
                'fund_code': fund_code,
                'error': str(e),
                'duration': (datetime.now() - start_time).seconds
            }
    
    async def quality_check(
        self,
        fund_codes: Optional[List[str]] = None,
        task_id: Optional[int] = None
    ) -> Dict:
        """
        数据质量检查
        
        Args:
            fund_codes: 指定基金代码
            task_id: 任务ID
        """
        start_time = datetime.now()
        
        try:
            if fund_codes is None:
                # 检查所有有数据的基金
                async with get_async_db() as db:
                    result = await db.execute(
                        text("SELECT fund_code FROM fund WHERE nav_record_count > 0")
                    )
                    fund_codes = [row[0] for row in result.fetchall()]
            
            results = []
            
            for fund_code in fund_codes:
                # 获取净值记录
                async with get_async_db() as db:
                    result = await db.execute(
                        text("""
                            SELECT fund_code, nav_date, nav, accumulated_nav, daily_return
                            FROM fund_nav
                            WHERE fund_code = :code
                            ORDER BY nav_date DESC
                            LIMIT 365
                        """),
                        {"code": fund_code}
                    )
                    
                    records = []
                    for row in result.fetchall():
                        records.append(NavRecord(
                            fund_code=row[0],
                            nav_date=row[1],
                            nav=Decimal(str(row[2])),
                            accumulated_nav=Decimal(str(row[3])) if row[3] else None,
                            daily_return=Decimal(str(row[4])) if row[4] else None,
                            source='database'
                        ))
                
                if not records:
                    continue
                
                # 校验
                validation_results = await self.validator.validate(records, fund_code)
                
                # 计算得分
                score = self.scorer.calculate_score(validation_results, len(records))
                
                # 保存评分
                await self._save_quality_score(fund_code, score, validation_results)
                
                results.append({
                    'fund_code': fund_code,
                    'score': score
                })
            
            return {
                'status': 'success',
                'total_funds': len(fund_codes),
                'checked': len(results),
                'duration': (datetime.now() - start_time).seconds
            }
            
        except Exception as e:
            return {
                'status': 'failed',
                'error': str(e),
                'duration': (datetime.now() - start_time).seconds
            }
    
    async def _get_funds_need_update(self) -> List[str]:
        """获取需要更新的基金列表"""
        async with get_async_db() as db:
            # 获取净值数据过期或需要更新的基金
            result = await db.execute(text("""
                SELECT fund_code 
                FROM fund 
                WHERE status = 'active'
                AND (nav_end_date IS NULL 
                     OR nav_end_date < CURDATE()
                     OR DATEDIFF(CURDATE(), nav_end_date) > 0)
                ORDER BY nav_end_date ASC
                LIMIT 500
            """))
            return [row[0] for row in result.fetchall()]
    
    async def _save_nav_records(
        self,
        fund_code: str,
        records: List[NavRecord]
    ) -> tuple:
        """保存净值记录"""
        inserted = 0
        updated = 0
        
        async with get_async_db() as db:
            for record in records:
                try:
                    # 先保存到源数据表
                    await db.execute(text("""
                        INSERT INTO fund_nav_source 
                        (fund_code, nav_date, source, nav, accumulated_nav, daily_return, fetch_time)
                        VALUES (:code, :date, :source, :nav, :acc_nav, :daily_ret, :fetch_time)
                        ON DUPLICATE KEY UPDATE
                        nav = VALUES(nav),
                        accumulated_nav = VALUES(accumulated_nav),
                        daily_return = VALUES(daily_return),
                        fetch_time = VALUES(fetch_time)
                    """), {
                        'code': record.fund_code,
                        'date': record.nav_date,
                        'source': record.source,
                        'nav': float(record.nav),
                        'acc_nav': float(record.accumulated_nav) if record.accumulated_nav else None,
                        'daily_ret': float(record.daily_return) if record.daily_return else None,
                        'fetch_time': record.fetch_time
                    })
                    
                    # 再保存到正式表
                    result = await db.execute(text("""
                        INSERT INTO fund_nav 
                        (fund_code, nav_date, nav, accumulated_nav, daily_return, snapshot_date, source, is_validated)
                        VALUES (:code, :date, :nav, :acc_nav, :daily_ret, :snapshot, :source, 1)
                        ON DUPLICATE KEY UPDATE
                        nav = VALUES(nav),
                        accumulated_nav = VALUES(accumulated_nav),
                        daily_return = VALUES(daily_return),
                        source = VALUES(source),
                        is_validated = 1
                    """), {
                        'code': record.fund_code,
                        'date': record.nav_date,
                        'nav': float(record.nav),
                        'acc_nav': float(record.accumulated_nav) if record.accumulated_nav else None,
                        'daily_ret': float(record.daily_return) if record.daily_return else None,
                        'snapshot': date.today(),
                        'source': record.source
                    })
                    
                    if result.lastrowid:
                        inserted += 1
                    else:
                        updated += 1
                        
                except Exception as e:
                    print(f"保存 {fund_code} {record.nav_date} 失败: {e}")
        
        return inserted, updated
    
    async def _update_fund_stats(self, fund_codes: List[str]):
        """更新基金统计信息"""
        async with get_async_db() as db:
            for code in fund_codes:
                await db.execute(text("""
                    UPDATE fund f
                    SET 
                        nav_record_count = (SELECT COUNT(*) FROM fund_nav WHERE fund_code = f.fund_code),
                        nav_start_date = (SELECT MIN(nav_date) FROM fund_nav WHERE fund_code = f.fund_code),
                        nav_end_date = (SELECT MAX(nav_date) FROM fund_nav WHERE fund_code = f.fund_code),
                        last_nav_update = NOW(),
                        sync_status = 'complete'
                    WHERE fund_code = :code
                """), {'code': code})
    
    async def _save_quality_score(
        self,
        fund_code: str,
        score: dict,
        validation_results: List
    ):
        """保存质量评分"""
        async with get_async_db() as db:
            await db.execute(text("""
                INSERT INTO fund_quality_score
                (fund_code, score_date, completeness_score, accuracy_score, 
                 consistency_score, timeliness_score, overall_score, quality_grade, 
                 anomaly_count, details)
                VALUES (:code, CURDATE(), :comp, :acc, :cons, :time, :overall, :grade, :anomaly, :details)
                ON DUPLICATE KEY UPDATE
                completeness_score = VALUES(completeness_score),
                accuracy_score = VALUES(accuracy_score),
                consistency_score = VALUES(consistency_score),
                timeliness_score = VALUES(timeliness_score),
                overall_score = VALUES(overall_score),
                quality_grade = VALUES(quality_grade),
                anomaly_count = VALUES(anomaly_count),
                details = VALUES(details)
            """), {
                'code': fund_code,
                'comp': float(score['completeness_score']),
                'acc': float(score['accuracy_score']),
                'cons': float(score['consistency_score']),
                'time': float(score['timeliness_score']),
                'overall': float(score['overall_score']),
                'grade': score['quality_grade'],
                'anomaly': score.get('fatal_count', 0) + score.get('error_count', 0),
                'details': json.dumps(score, cls=DecimalEncoder)
            })
    
    async def _update_task_progress(self, task_id: int, stats: Dict):
        """更新任务进度"""
        async with get_async_db() as db:
            await db.execute(text("""
                UPDATE data_sync_task
                SET success_count = :success,
                    failed_count = :failed,
                    records_inserted = :inserted,
                    records_updated = :updated,
                    validation_errors = :validation_errors
                WHERE id = :id
            """), {
                'id': task_id,
                'success': stats['success'],
                'failed': stats['failed'],
                'inserted': stats['inserted'],
                'updated': stats['updated'],
                'validation_errors': stats['validation_errors']
            })
    
    async def _save_validation_summary(self, stats: Dict):
        """保存校验摘要"""
        async with get_async_db() as db:
            await db.execute(text("""
                INSERT INTO data_validation_log
                (validation_type, fund_code, validation_level, status, rule_name, remarks)
                VALUES ('daily_sync_summary', 'ALL', 'info', 'pass', 'sync_complete', :remarks)
            """), {
                'remarks': json.dumps(stats, cls=DecimalEncoder)
            })
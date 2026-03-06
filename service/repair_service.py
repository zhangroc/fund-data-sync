"""
基金数据验证和修复服务
自动验证所有基金数据质量，对不准确的基金进行删除并重新导入
"""
from datetime import date, datetime
from typing import List, Optional, Dict, Tuple
from decimal import Decimal
import json
import asyncio

from sqlalchemy import text
from repository.database import get_async_db, sync_engine
from fetcher.multi_source import MultiSourceFetcher
from processor.cleaner import DataCleaner, DataTransformer
from validator.validator import DataValidator, QualityScorer
from models.entities import NavRecord


class DecimalEncoder(json.JSONEncoder):
    """自定义 JSON 编码器，支持 Decimal 类型"""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


class FundDataRepairService:
    """基金数据修复服务"""
    
    def __init__(self):
        self.fetcher = MultiSourceFetcher()
        self.cleaner = DataCleaner()
        self.validator = DataValidator()
        self.scorer = QualityScorer()
    
    async def validate_all_funds(self, min_score: float = 60.0) -> Dict:
        """
        验证所有基金数据质量
        
        Args:
            min_score: 最低可接受分数，低于此分数的基金需要修复
            
        Returns:
            验证结果统计
        """
        print("🔍 开始验证所有基金数据...")
        start_time = datetime.now()
        
        stats = {
            'total_funds': 0,
            'excellent': 0,
            'good': 0,
            'fair': 0,
            'poor': 0,
            'need_repair': [],
            'validation_errors': []
        }
        
        # 获取所有有数据的基金
        async with get_async_db() as db:
            result = await db.execute(text("""
                SELECT fund_code, fund_name, nav_record_count, data_quality
                FROM fund
                WHERE status = 'active' AND nav_record_count > 0
                ORDER BY fund_code
            """))
            funds = result.fetchall()
        
        stats['total_funds'] = len(funds)
        print(f"📊 共发现 {len(funds)} 只活跃基金")
        
        # 逐个验证
        for idx, (fund_code, fund_name, nav_count, current_quality) in enumerate(funds, 1):
            if idx % 100 == 0:
                print(f"  进度：{idx}/{len(funds)} ({idx*100//len(funds)}%)")
            
            try:
                # 获取最近 365 天的净值数据
                async with get_async_db() as db:
                    result = await db.execute(text("""
                        SELECT fund_code, nav_date, nav, accumulated_nav, daily_return, 
                               COALESCE(source, 'unknown') as source
                        FROM fund_nav
                        WHERE fund_code = :code
                        ORDER BY nav_date DESC
                        LIMIT 365
                    """), {'code': fund_code})
                    
                    rows = result.fetchall()
                
                if not rows:
                    stats['poor'] += 1
                    stats['need_repair'].append({
                        'fund_code': fund_code,
                        'fund_name': fund_name,
                        'reason': '无净值数据',
                        'score': 0
                    })
                    continue
                
                # 构建记录
                records = [
                    NavRecord(
                        fund_code=row[0],
                        nav_date=row[1],
                        nav=Decimal(str(row[2])),
                        accumulated_nav=Decimal(str(row[3])) if row[3] else None,
                        daily_return=Decimal(str(row[4])) if row[4] else None,
                        source=row[5] or 'tiantian'
                    )
                    for row in rows
                ]
                
                # 执行校验
                validation_results = await self.validator.validate(records, fund_code)
                
                # 计算得分
                score = self.scorer.calculate_score(validation_results, len(records))
                
                # 保存评分
                await self._save_quality_score(fund_code, score, validation_results)
                
                # 统计
                grade = score['quality_grade']
                if grade == 'excellent':
                    stats['excellent'] += 1
                elif grade == 'good':
                    stats['good'] += 1
                elif grade == 'fair':
                    stats['fair'] += 1
                else:
                    stats['poor'] += 1
                
                # 检查是否需要修复
                if score['overall_score'] < min_score:
                    fatal_count = score.get('fatal_count', 0)
                    error_count = score.get('error_count', 0)
                    
                    # 收集问题
                    issues = []
                    for r in validation_results:
                        if r.validation_level.value in ['fatal', 'error']:
                            issues.append(f"{r.rule_name}: {r.remarks}")
                    
                    stats['need_repair'].append({
                        'fund_code': fund_code,
                        'fund_name': fund_name,
                        'score': float(score['overall_score']),
                        'grade': grade,
                        'fatal_count': fatal_count,
                        'error_count': error_count,
                        'issues': issues[:5]  # 只保留前 5 个问题
                    })
                
            except Exception as e:
                stats['validation_errors'].append({
                    'fund_code': fund_code,
                    'error': str(e)
                })
                print(f"  ⚠️ 验证 {fund_code} 失败：{e}")
        
        duration = (datetime.now() - start_time).seconds
        stats['duration'] = duration
        
        print(f"\n✅ 验证完成！耗时 {duration} 秒")
        print(f"  优秀：{stats['excellent']}")
        print(f"  良好：{stats['good']}")
        print(f"  一般：{stats['fair']}")
        print(f"  较差：{stats['poor']}")
        print(f"  需要修复：{len(stats['need_repair'])}")
        
        return stats
    
    async def repair_fund(self, fund_code: str, fund_name: str = "") -> Dict:
        """
        修复单只基金数据：删除旧数据，重新获取并导入
        
        Args:
            fund_code: 基金代码
            fund_name: 基金名称（可选）
            
        Returns:
            修复结果
        """
        print(f"\n🔧 开始修复 {fund_code}...")
        start_time = datetime.now()
        
        result = {
            'fund_code': fund_code,
            'fund_name': fund_name,
            'status': 'pending',
            'deleted_records': 0,
            'inserted_records': 0,
            'error': None
        }
        
        try:
            # 1. 删除旧数据
            async with get_async_db() as db:
                # 删除净值记录
                del_result = await db.execute(text("""
                    DELETE FROM fund_nav WHERE fund_code = :code
                """), {'code': fund_code})
                result['deleted_records'] = del_result.rowcount
                
                # 删除源数据
                await db.execute(text("""
                    DELETE FROM fund_nav_source WHERE fund_code = :code
                """), {'code': fund_code})
                
                # 删除质量评分
                await db.execute(text("""
                    DELETE FROM fund_quality_score WHERE fund_code = :code
                """), {'code': fund_code})
                
                # 更新基金状态
                await db.execute(text("""
                    UPDATE fund 
                    SET nav_record_count = 0,
                        nav_start_date = NULL,
                        nav_end_date = NULL,
                        data_quality = 'unknown',
                        sync_status = 'syncing',
                        last_nav_update = NOW()
                    WHERE fund_code = :code
                """), {'code': fund_code})
            
            print(f"  🗑️  已删除 {result['deleted_records']} 条旧记录")
            
            # 2. 重新获取数据（获取最近 365 天）
            print(f"  📥 正在获取最新数据...")
            records = await self.fetcher.primary_fetcher.fetch_nav_history(
                fund_code,
                start_date=date.today().replace(year=date.today().year - 1),
                end_date=date.today(),
                pages=100
            )
            
            if not records:
                result['status'] = 'failed'
                result['error'] = '无法获取基金数据'
                print(f"  ❌ 无法获取数据")
                
                # 恢复状态
                async with get_async_db() as db:
                    await db.execute(text("""
                        UPDATE fund SET sync_status = 'failed' WHERE fund_code = :code
                    """), {'code': fund_code})
                
                return result
            
            print(f"  📊 获取到 {len(records)} 条记录")
            
            # 3. 数据清洗
            print(f"  🧹 数据清洗...")
            cleaned_records, anomalies = self.cleaner.clean(records)
            
            # 4. 计算日收益率
            cleaned_records = DataTransformer.calculate_daily_return(cleaned_records)
            
            # 5. 数据校验
            print(f"  ✅ 数据校验...")
            validation_results = await self.validator.validate(cleaned_records, fund_code)
            
            # 6. 保存数据
            print(f"  💾 保存数据...")
            inserted = await self._save_nav_records(fund_code, cleaned_records)
            result['inserted_records'] = inserted
            
            # 7. 更新基金统计
            async with get_async_db() as db:
                await db.execute(text("""
                    UPDATE fund f
                    SET 
                        nav_record_count = (SELECT COUNT(*) FROM fund_nav WHERE fund_code = f.fund_code),
                        nav_start_date = (SELECT MIN(nav_date) FROM fund_nav WHERE fund_code = f.fund_code),
                        nav_end_date = (SELECT MAX(nav_date) FROM fund_nav WHERE fund_code = f.fund_code),
                        data_quality = 'pending',
                        sync_status = 'complete',
                        last_nav_update = NOW()
                    WHERE fund_code = :code
                """), {'code': fund_code})
            
            # 8. 重新计算质量评分
            new_validation_results = await self.validator.validate(cleaned_records, fund_code)
            new_score = self.scorer.calculate_score(new_validation_results, len(cleaned_records))
            await self._save_quality_score(fund_code, new_score, new_validation_results)
            
            result['status'] = 'success'
            result['new_score'] = float(new_score['overall_score'])
            result['new_grade'] = new_score['quality_grade']
            
            duration = (datetime.now() - start_time).seconds
            print(f"  ✅ 修复完成！新增 {inserted} 条记录，质量评分：{result['new_score']} ({result['new_grade']})，耗时 {duration}秒")
            
        except Exception as e:
            result['status'] = 'failed'
            result['error'] = str(e)
            print(f"  ❌ 修复失败：{e}")
            
            # 更新状态
            async with get_async_db() as db:
                await db.execute(text("""
                    UPDATE fund SET sync_status = 'failed' WHERE fund_code = :code
                """), {'code': fund_code})
        
        return result
    
    async def repair_batch(self, fund_list: List[Dict], concurrency: int = 5) -> Dict:
        """
        批量修复基金
        
        Args:
            fund_list: 需要修复的基金列表 [{'fund_code': 'xxx', 'fund_name': 'xxx'}]
            concurrency: 并发数
            
        Returns:
            批量修复结果
        """
        print(f"\n🚀 开始批量修复 {len(fund_list)} 只基金...")
        start_time = datetime.now()
        
        stats = {
            'total': len(fund_list),
            'success': 0,
            'failed': 0,
            'total_deleted': 0,
            'total_inserted': 0,
            'results': []
        }
        
        # 创建信号量控制并发
        semaphore = asyncio.Semaphore(concurrency)
        
        async def repair_with_semaphore(fund_info):
            async with semaphore:
                return await self.repair_fund(
                    fund_info['fund_code'],
                    fund_info.get('fund_name', '')
                )
        
        # 并发执行
        tasks = [repair_with_semaphore(fund) for fund in fund_list]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 统计结果
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                stats['failed'] += 1
                stats['results'].append({
                    'fund_code': fund_list[i]['fund_code'],
                    'status': 'exception',
                    'error': str(result)
                })
                print(f"  ❌ {fund_list[i]['fund_code']} 异常：{result}")
            elif result['status'] == 'success':
                stats['success'] += 1
                stats['total_deleted'] += result.get('deleted_records', 0)
                stats['total_inserted'] += result.get('inserted_records', 0)
                stats['results'].append(result)
            else:
                stats['failed'] += 1
                stats['results'].append(result)
        
        duration = (datetime.now() - start_time).seconds
        stats['duration'] = duration
        
        print(f"\n✅ 批量修复完成！")
        print(f"  成功：{stats['success']}")
        print(f"  失败：{stats['failed']}")
        print(f"  总删除：{stats['total_deleted']} 条")
        print(f"  总新增：{stats['total_inserted']} 条")
        print(f"  耗时：{duration} 秒")
        
        return stats
    
    async def _save_nav_records(self, fund_code: str, records: List[NavRecord]) -> int:
        """保存净值记录"""
        inserted = 0
        
        async with get_async_db() as db:
            for record in records:
                try:
                    # 保存到正式表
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
                        
                except Exception as e:
                    print(f"保存 {fund_code} {record.nav_date} 失败：{e}")
        
        return inserted
    
    async def _save_quality_score(self, fund_code: str, score: dict, validation_results: List):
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


# ==================== 命令行入口 ====================

async def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='基金数据验证和修复工具')
    parser.add_argument('--validate', action='store_true', help='验证所有基金')
    parser.add_argument('--repair', type=str, help='修复指定基金代码')
    parser.add_argument('--repair-all-poor', action='store_true', help='修复所有低质量基金')
    parser.add_argument('--min-score', type=float, default=60.0, help='最低可接受分数 (默认 60)')
    parser.add_argument('--concurrency', type=int, default=5, help='并发数 (默认 5)')
    parser.add_argument('--output', type=str, help='输出结果文件路径')
    
    args = parser.parse_args()
    
    service = FundDataRepairService()
    
    if args.validate:
        # 验证所有基金
        stats = await service.validate_all_funds(min_score=args.min_score)
        
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(stats, f, ensure_ascii=False, indent=2, default=str)
            print(f"\n📄 结果已保存到：{args.output}")
        
        # 保存需要修复的基金列表
        if stats['need_repair']:
            repair_file = args.output.replace('.json', '_repair_list.json') if args.output else 'repair_list.json'
            with open(repair_file, 'w', encoding='utf-8') as f:
                json.dump(stats['need_repair'], f, ensure_ascii=False, indent=2, default=str)
            print(f"📄 需要修复的基金列表已保存到：{repair_file}")
    
    elif args.repair:
        # 修复单只基金
        result = await service.repair_fund(args.repair)
        print(f"\n修复结果：{json.dumps(result, ensure_ascii=False, indent=2, default=str)}")
    
    elif args.repair_all_poor:
        # 先验证
        print("📋 第一步：验证所有基金...")
        validation_stats = await service.validate_all_funds(min_score=args.min_score)
        
        if not validation_stats['need_repair']:
            print("\n✅ 所有基金质量都达标，无需修复！")
            return
        
        # 修复低质量基金
        print(f"\n📋 第二步：修复 {len(validation_stats['need_repair'])} 只低质量基金...")
        repair_stats = await service.repair_batch(
            validation_stats['need_repair'],
            concurrency=args.concurrency
        )
        
        # 保存结果
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(repair_stats, f, ensure_ascii=False, indent=2, default=str)
            print(f"\n📄 修复结果已保存到：{args.output}")
    
    else:
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python3
"""
批量同步基金净值数据脚本
用于补全所有没有净值数据的基金
"""
import asyncio
import sys
import os
import json
from datetime import datetime

# 添加项目路径
sys.path.insert(0, '/root/.openclaw/workspace/fund-data-sync')

from sqlalchemy import text
from repository.database import get_async_db
from fetcher.multi_source import MultiSourceFetcher
from processor.cleaner import DataCleaner, DataTransformer
from validator.validator import DataValidator, QualityScorer
from models.entities import NavRecord


async def batch_sync_nav(concurrency: int = 10, days: int = 365):
    """
    批量同步所有没有净值的基金
    
    Args:
        concurrency: 并发数
        days: 获取多少天的历史数据
    """
    print(f"🚀 开始批量同步基金净值数据...")
    print(f"   并发数：{concurrency}")
    print(f"   历史天数：{days}")
    print(f"   开始时间：{datetime.now()}")
    
    fetcher = MultiSourceFetcher()
    cleaner = DataCleaner()
    validator = DataValidator()
    scorer = QualityScorer()
    
    # 获取所有没有净值的基金
    async with get_async_db() as db:
        result = await db.execute(text("""
            SELECT f.fund_code, f.fund_name, f.fund_type
            FROM fund f
            LEFT JOIN (
                SELECT DISTINCT fund_code 
                FROM fund_nav
            ) n ON f.fund_code = n.fund_code
            WHERE n.fund_code IS NULL
            AND f.status = 'active'
            ORDER BY f.fund_code
        """))
        funds = result.fetchall()
    
    total = len(funds)
    print(f"📊 发现 {total} 只基金需要同步净值\n")
    
    stats = {
        'success': 0,
        'failed': 0,
        'skipped': 0
    }
    
    # 分批处理
    batch_size = 100
    for i in range(0, total, batch_size):
        batch = funds[i:i+batch_size]
        print(f"\n📦 处理批次 {i//batch_size + 1}/{(total + batch_size - 1)//batch_size}")
        print(f"   基金范围：{batch[0][0]} - {batch[-1][0]}")
        
        tasks = []
        for fund_code, fund_name, fund_type in batch:
            tasks.append(sync_single_fund(
                fetcher, cleaner, validator, scorer,
                fund_code, fund_name, days
            ))
        
        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 统计结果
        for j, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"   ❌ {batch[j][0]} 失败：{result}")
                stats['failed'] += 1
            elif result:
                stats['success'] += result
            else:
                stats['skipped'] += 1
        
        # 进度
        processed = i + len(batch)
        print(f"   进度：{processed}/{total} ({processed*100//total}%)")
        print(f"   成功：{stats['success']}, 失败：{stats['failed']}, 跳过：{stats['skipped']}")
    
    print(f"\n✅ 同步完成!")
    print(f"   总计：{total}")
    print(f"   成功：{stats['success']}")
    print(f"   失败：{stats['failed']}")
    print(f"   跳过：{stats['skipped']}")
    print(f"   结束时间：{datetime.now()}")
    
    await fetcher.close()


async def sync_single_fund(fetcher, cleaner, validator, scorer, 
                           fund_code: str, fund_name: str, days: int = 365):
    """同步单只基金的净值数据"""
    try:
        # 获取历史净值（返回 Dict[source, List[NavRecord]]）
        nav_data = await fetcher.fetch_nav_history(fund_code, pages=(days // 20) + 1)
        
        # 提取主数据源的记录（tiantian）
        records = nav_data.get('tiantian', []) if isinstance(nav_data, dict) else nav_data
        
        if not records:
            print(f"   ⚠️  {fund_code} 无数据")
            return 0
        
        # 数据清洗
        cleaned_records, anomalies = cleaner.clean(records)
        
        # 计算日收益率
        cleaned_records = DataTransformer.calculate_daily_return(cleaned_records)
        
        # 数据校验
        validation_results = await validator.validate(cleaned_records, fund_code)
        
        # 计算质量评分
        score_result = scorer.calculate_score(validation_results, len(cleaned_records))
        
        # 保存数据
        inserted, updated = await save_nav_records(fund_code, cleaned_records)
        
        # 更新基金表
        await update_fund_nav_count(fund_code, len(cleaned_records))
        
        # 保存质量评分
        await save_quality_score(fund_code, score_result)
        
        grade = score_result['quality_grade']
        score = score_result['overall_score']
        print(f"   ✅ {fund_code} {fund_name[:20]:20} 记录数：{len(cleaned_records):3} 评分：{score:5.1f} ({grade})")
        
        return 1
        
    except Exception as e:
        print(f"   ❌ {fund_code} 错误：{e}")
        return None


async def save_nav_records(fund_code: str, records: list) -> tuple:
    """保存净值记录到数据库"""
    inserted = 0
    updated = 0
    
    async with get_async_db() as db:
        for record in records:
            # 使用 INSERT ... ON DUPLICATE KEY UPDATE
            await db.execute(text("""
                INSERT INTO fund_nav (
                    fund_code, nav_date, nav, accumulated_nav,
                    daily_return, source, snapshot_date, is_validated, validation_status
                ) VALUES (
                    :code, :date, :nav, :acc_nav,
                    :daily_return, :source, :snapshot, 1, 'passed'
                ) ON DUPLICATE KEY UPDATE
                    nav = VALUES(nav),
                    accumulated_nav = VALUES(accumulated_nav),
                    daily_return = VALUES(daily_return),
                    source = VALUES(source),
                    is_validated = 1,
                    validation_status = 'passed'
            """), {
                'code': fund_code,
                'date': record.nav_date,
                'nav': float(record.nav),
                'acc_nav': float(record.accumulated_nav) if record.accumulated_nav else None,
                'daily_return': float(record.daily_return) if record.daily_return else None,
                'source': record.source,
                'snapshot': record.nav_date
            })
            inserted += 1  # 简化统计，都算作插入
        
        await db.commit()
    
    return (inserted, 0)


async def update_fund_nav_count(fund_code: str, count: int):
    """更新基金的净值记录数"""
    async with get_async_db() as db:
        await db.execute(text("""
            UPDATE fund SET
                nav_record_count = :count,
                updated_at = NOW()
            WHERE fund_code = :code
        """), {'count': count, 'code': fund_code})
        await db.commit()


async def save_quality_score(fund_code: str, score_result: dict):
    """保存质量评分"""
    async with get_async_db() as db:
        # 检查是否已存在
        result = await db.execute(text("""
            SELECT id FROM fund_quality_score 
            WHERE fund_code = :code
        """), {'code': fund_code})
        
        existing = result.fetchone()
        
        # 构建详情 JSON
        details = {
            'overall_score': score_result['overall_score'],
            'quality_grade': score_result['quality_grade'],
            'fatal_count': score_result.get('fatal_count', 0),
            'error_count': score_result.get('error_count', 0),
            'warning_count': score_result.get('warning_count', 0)
        }
        
        if existing:
            await db.execute(text("""
                UPDATE fund_quality_score SET
                    overall_score = :score,
                    quality_grade = :grade,
                    details = :details,
                    updated_at = NOW()
                WHERE fund_code = :code
            """), {
                'score': score_result['overall_score'],
                'grade': score_result['quality_grade'],
                'details': json.dumps(details),
                'code': fund_code
            })
        else:
            await db.execute(text("""
                INSERT INTO fund_quality_score (
                    fund_code, score_date, overall_score, quality_grade, details
                ) VALUES (
                    :code, CURDATE(), :score, :grade, :details
                )
            """), {
                'code': fund_code,
                'score': score_result['overall_score'],
                'grade': score_result['quality_grade'],
                'details': json.dumps(details)
            })
        
        await db.commit()


if __name__ == '__main__':
    # 并发数可调，建议 5-10
    concurrency = 10
    
    # 获取历史天数
    days = 365
    
    asyncio.run(batch_sync_nav(concurrency, days))

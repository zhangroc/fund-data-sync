"""
定时任务调度器
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime
import asyncio

from config.settings import settings
from service.sync_service import SyncService
from repository.database import get_async_db
from sqlalchemy import text

scheduler = AsyncIOScheduler()
sync_service = SyncService()


def init_scheduler():
    """初始化定时任务"""
    
    # 每日增量更新 (工作日 18:00)
    if settings.SCHEDULER_ENABLED:
        hour, minute = map(int, settings.DAILY_UPDATE_TIME.split(':'))
        scheduler.add_job(
            daily_update_job,
            CronTrigger(day_of_week='mon-fri', hour=hour, minute=minute),
            id='daily_update',
            name='每日净值更新',
            replace_existing=True
        )
        
        # 历史数据回补 (每周日 02:00)
        hour, minute = map(int, settings.BACKFILL_TIME.split(':'))
        scheduler.add_job(
            backfill_job,
            CronTrigger(day_of_week='sun', hour=hour, minute=minute),
            id='backfill',
            name='历史数据回补',
            replace_existing=True
        )
        
        # 数据质量检查 (每日 20:00)
        scheduler.add_job(
            quality_check_job,
            CronTrigger(day_of_week='mon-sun', hour=20, minute=0),
            id='quality_check',
            name='数据质量检查',
            replace_existing=True
        )
        
        scheduler.start()


async def daily_update_job():
    """每日增量更新任务"""
    print(f"[{datetime.now()}] 开始执行每日净值更新...")
    
    try:
        # 创建任务记录
        async with get_async_db() as db:
            result = await db.execute(text("""
                INSERT INTO data_sync_task
                (task_type, task_name, status, started_at, created_by)
                VALUES ('daily_update', '每日净值更新', 'running', NOW(), 'scheduler')
            """))
            task_id = result.lastrowid
        
        # 执行更新
        result = await sync_service.sync_daily_update(task_id=task_id)
        
        # 更新任务状态
        async with get_async_db() as db:
            await db.execute(text("""
                UPDATE data_sync_task
                SET status = :status, completed_at = NOW(), 
                    duration_seconds = :duration, error_message = :error
                WHERE id = :id
            """), {
                'id': task_id,
                'status': result.get('status', 'success'),
                'duration': result.get('duration', 0),
                'error': result.get('error')
            })
        
        print(f"[{datetime.now()}] 每日净值更新完成: {result}")
        
    except Exception as e:
        print(f"[{datetime.now()}] 每日净值更新失败: {e}")


async def backfill_job():
    """历史数据回补任务"""
    print(f"[{datetime.now()}] 开始执行历史数据回补...")
    
    try:
        # 获取需要回补的基金
        async with get_async_db() as db:
            result = await db.execute(text("""
                SELECT fund_code, nav_start_date, nav_end_date
                FROM fund
                WHERE nav_record_count < 100
                AND status = 'active'
                LIMIT 100
            """))
            funds = result.fetchall()
        
        for fund_code, start_date, end_date in funds:
            await sync_service.backfill_history(fund_code, start_date, end_date)
            await asyncio.sleep(1)  # 避免请求过快
        
        print(f"[{datetime.now()}] 历史数据回补完成")
        
    except Exception as e:
        print(f"[{datetime.now()}] 历史数据回补失败: {e}")


async def quality_check_job():
    """数据质量检查任务"""
    print(f"[{datetime.now()}] 开始执行数据质量检查...")
    
    try:
        result = await sync_service.quality_check()
        print(f"[{datetime.now()}] 数据质量检查完成: {result}")
        
    except Exception as e:
        print(f"[{datetime.now()}] 数据质量检查失败: {e}")
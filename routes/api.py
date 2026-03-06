"""
API 路由
"""
from datetime import date, datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Query, HTTPException, BackgroundTasks
from sqlalchemy import text

from api.schemas import (
    ResponseModel, DashboardStatsResponse, TaskResponse, CreateTaskRequest,
    QualityScoreResponse, AlertResponse, FundDetailResponse, FundNavResponse,
    PaginatedResponse, DataSourceStatusResponse
)
from repository.database import get_async_db
from service.sync_service import SyncService

router = APIRouter()
sync_service = SyncService()


# ==================== 仪表盘 ====================

@router.get("/dashboard", response_model=ResponseModel[DashboardStatsResponse])
async def get_dashboard():
    """获取仪表盘统计数据"""
    async with get_async_db() as db:
        # 基本统计
        result = await db.execute(text("""
            SELECT 
                COUNT(*) as total_funds,
                SUM(CASE WHEN data_quality = 'excellent' THEN 1 ELSE 0 END) as excellent,
                SUM(CASE WHEN data_quality = 'good' THEN 1 ELSE 0 END) as good,
                SUM(CASE WHEN data_quality = 'fair' THEN 1 ELSE 0 END) as fair,
                SUM(CASE WHEN data_quality = 'poor' THEN 1 ELSE 0 END) as poor,
                SUM(CASE WHEN data_quality = 'unknown' OR data_quality IS NULL THEN 1 ELSE 0 END) as unknown
            FROM fund
        """))
        row = result.fetchone()
        
        # 净值记录数
        result2 = await db.execute(text("SELECT COUNT(*) FROM fund_nav"))
        total_nav = result2.fetchone()[0]
        
        # 今日更新统计
        result3 = await db.execute(text("""
            SELECT 
                COUNT(DISTINCT fund_code) as funds,
                COUNT(*) as records
            FROM fund_nav
            WHERE DATE(created_at) = CURDATE()
        """))
        today = result3.fetchone()
        
        # 平均质量分
        result4 = await db.execute(text("""
            SELECT AVG(overall_score) FROM fund_quality_score WHERE score_date = CURDATE()
        """))
        avg_score = result4.fetchone()[0]
        
        return ResponseModel(data=DashboardStatsResponse(
            total_funds=row[0],
            total_nav_records=total_nav,
            excellent_count=row[1] or 0,
            good_count=row[2] or 0,
            fair_count=row[3] or 0,
            poor_count=row[4] or 0,
            unknown_count=row[5] or 0,
            today_updated=today[0] or 0,
            today_inserted=today[1] or 0,
            avg_quality_score=float(avg_score) if avg_score else None
        ))


# ==================== 任务管理 ====================

@router.get("/tasks", response_model=ResponseModel[PaginatedResponse[TaskResponse]])
async def get_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    task_type: Optional[str] = None
):
    """获取任务列表"""
    async with get_async_db() as db:
        # 构建查询
        where = "1=1"
        params = {}
        
        if status:
            where += " AND status = :status"
            params['status'] = status
        if task_type:
            where += " AND task_type = :task_type"
            params['task_type'] = task_type
        
        # 总数
        count_result = await db.execute(
            text(f"SELECT COUNT(*) FROM data_sync_task WHERE {where}"),
            params
        )
        total = count_result.fetchone()[0]
        
        # 分页查询
        params['offset'] = (page - 1) * page_size
        params['limit'] = page_size
        
        result = await db.execute(text(f"""
            SELECT id, task_type, task_name, status, total_count, success_count, failed_count,
                   skipped_count, records_inserted, records_updated, records_failed, validation_errors,
                   started_at, completed_at, duration_seconds, error_message, created_at
            FROM data_sync_task
            WHERE {where}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
        """), params)
        
        tasks = []
        for row in result.fetchall():
            total_count = row[4] or 0
            success_count = row[5] or 0
            progress = (success_count / total_count * 100) if total_count > 0 else 0
            
            tasks.append(TaskResponse(
                id=row[0],
                task_type=row[1],
                task_name=row[2],
                status=row[3],
                total_count=total_count,
                success_count=success_count,
                failed_count=row[6] or 0,
                skipped_count=row[7] or 0,
                records_inserted=row[8] or 0,
                records_updated=row[9] or 0,
                records_failed=row[10] or 0,
                validation_errors=row[11] or 0,
                progress_percent=round(progress, 1),
                started_at=row[12],
                completed_at=row[13],
                duration_seconds=row[14],
                error_message=row[15],
                created_at=row[16]
            ))
        
        total_pages = (total + page_size - 1) // page_size
        
        return ResponseModel(data=PaginatedResponse(
            items=tasks,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages
        ))


@router.get("/tasks/{task_id}", response_model=ResponseModel[TaskResponse])
async def get_task_detail(task_id: int):
    """获取任务详情"""
    async with get_async_db() as db:
        result = await db.execute(
            text("""
                SELECT id, task_type, task_name, status, total_count, success_count, failed_count,
                       skipped_count, records_inserted, records_updated, records_failed, validation_errors,
                       started_at, completed_at, duration_seconds, error_message, created_at
                FROM data_sync_task WHERE id = :id
            """),
            {'id': task_id}
        )
        row = result.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="任务不存在")
        
        total_count = row[4] or 0
        success_count = row[5] or 0
        progress = (success_count / total_count * 100) if total_count > 0 else 0
        
        return ResponseModel(data=TaskResponse(
            id=row[0],
            task_type=row[1],
            task_name=row[2],
            status=row[3],
            total_count=total_count,
            success_count=success_count,
            failed_count=row[6] or 0,
            skipped_count=row[7] or 0,
            records_inserted=row[8] or 0,
            records_updated=row[9] or 0,
            records_failed=row[10] or 0,
            validation_errors=row[11] or 0,
            progress_percent=round(progress, 1),
            started_at=row[12],
            completed_at=row[13],
            duration_seconds=row[14],
            error_message=row[15],
            created_at=row[16]
        ))

@router.post("/tasks", response_model=ResponseModel[TaskResponse])
async def create_task(request: CreateTaskRequest, background_tasks: BackgroundTasks):
    """创建同步任务"""
    async with get_async_db() as db:
        # 插入任务记录
        import json
        result = await db.execute(text("""
            INSERT INTO data_sync_task
            (task_type, task_name, fund_codes, date_start, date_end, priority, status, total_count)
            VALUES (:type, :name, :codes, :start, :end, :priority, 'pending', 0)
        """), {
            'type': request.task_type,
            'name': request.task_name,
            'codes': json.dumps(request.fund_codes) if request.fund_codes else None,
            'start': request.date_start,
            'end': request.date_end,
            'priority': request.priority
        })
        
        task_id = result.lastrowid
        
        # 获取刚创建的任务
        result2 = await db.execute(
            text("""
                SELECT id, task_type, task_name, status, total_count, success_count, failed_count,
                       skipped_count, records_inserted, records_updated, records_failed, validation_errors,
                       started_at, completed_at, duration_seconds, error_message, created_at
                FROM data_sync_task WHERE id = :id
            """),
            {'id': task_id}
        )
        row = result2.fetchone()
        
        # 后台执行任务
        background_tasks.add_task(execute_task, task_id, request)
        
        return ResponseModel(
            message="任务已创建",
            data=TaskResponse(
                id=row[0],
                task_type=row[1],
                task_name=row[2],
                status=row[3],
                total_count=row[4] or 0,
                success_count=row[5] or 0,
                failed_count=row[6] or 0,
                skipped_count=row[7] or 0,
                records_inserted=row[8] or 0,
                records_updated=row[9] or 0,
                records_failed=row[10] or 0,
                validation_errors=row[11] or 0,
                progress_percent=0,
                started_at=row[12],
                completed_at=row[13],
                duration_seconds=row[14],
                error_message=row[15],
                created_at=row[16]
            )
        )


async def execute_task(task_id: int, request: CreateTaskRequest):
    """执行任务（后台）"""
    async with get_async_db() as db:
        # 更新状态为运行中
        await db.execute(text("""
            UPDATE data_sync_task 
            SET status = 'running', started_at = NOW()
            WHERE id = :id
        """), {'id': task_id})
    
    # 执行同步
    try:
        if request.task_type == 'daily_update':
            result = await sync_service.sync_daily_update(request.fund_codes, task_id)
        elif request.task_type == 'quality_check':
            result = await sync_service.quality_check(request.fund_codes, task_id)
        elif request.task_type == 'backfill':
            # 历史回补 - 先获取需要回补的基金
            result = await sync_service.backfill_history(
                request.fund_codes[0] if request.fund_codes else '000001',
                request.date_start or date(2020, 1, 1),
                request.date_end or date.today(),
                task_id=task_id
            )
        else:
            result = {'status': 'failed', 'error': f'未知任务类型: {request.task_type}'}
        
        # 更新任务状态
        async with get_async_db() as db:
            error_msg = result.get('error')
            if error_msg and not isinstance(error_msg, str):
                error_msg = str(error_msg)
            await db.execute(text("""
                UPDATE data_sync_task
                SET status = :status, completed_at = NOW(), duration_seconds = :duration,
                    error_message = :error
                WHERE id = :id
            """), {
                'id': task_id,
                'status': result.get('status', 'success'),
                'duration': result.get('duration', 0),
                'error': error_msg
            })
            
    except Exception as e:
        async with get_async_db() as db:
            await db.execute(text("""
                UPDATE data_sync_task
                SET status = 'failed', completed_at = NOW(), error_message = :error
                WHERE id = :id
            """), {'id': task_id, 'error': str(e)})


# ==================== 数据质量 ====================

@router.get("/quality/scores", response_model=ResponseModel[PaginatedResponse[QualityScoreResponse]])
async def get_quality_scores(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    grade: Optional[str] = None
):
    """获取质量评分列表"""
    async with get_async_db() as db:
        where = "1=1"
        params = {}
        
        if min_score is not None:
            where += " AND qs.overall_score >= :min_score"
            params['min_score'] = min_score
        if max_score is not None:
            where += " AND qs.overall_score <= :max_score"
            params['max_score'] = max_score
        if grade:
            where += " AND qs.quality_grade = :grade"
            params['grade'] = grade
        
        # 总数
        count_result = await db.execute(
            text(f"""
                SELECT COUNT(*) FROM fund_quality_score qs
                WHERE qs.score_date = CURDATE() AND {where}
            """),
            params
        )
        total = count_result.fetchone()[0]
        
        # 分页
        params['offset'] = (page - 1) * page_size
        params['limit'] = page_size
        
        result = await db.execute(text(f"""
            SELECT qs.fund_code, f.fund_name, qs.overall_score, qs.quality_grade,
                   qs.completeness_score, qs.accuracy_score, qs.consistency_score, qs.timeliness_score,
                   f.nav_record_count, qs.update_lag_days
            FROM fund_quality_score qs
            LEFT JOIN fund f ON qs.fund_code = f.fund_code
            WHERE qs.score_date = CURDATE() AND {where}
            ORDER BY qs.overall_score DESC
            LIMIT :limit OFFSET :offset
        """), params)
        
        items = []
        for row in result.fetchall():
            items.append(QualityScoreResponse(
                fund_code=row[0],
                fund_name=row[1],
                overall_score=float(row[2]) if row[2] else 0,
                quality_grade=row[3] or 'unknown',
                completeness_score=float(row[4]) if row[4] else 0,
                accuracy_score=float(row[5]) if row[5] else 0,
                consistency_score=float(row[6]) if row[6] else 0,
                timeliness_score=float(row[7]) if row[7] else 0,
                nav_record_count=row[8] or 0,
                update_lag_days=row[9] or 0
            ))
        
        return ResponseModel(data=PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=(total + page_size - 1) // page_size
        ))


# ==================== 告警管理 ====================

@router.get("/alerts", response_model=ResponseModel[PaginatedResponse[AlertResponse]])
async def get_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    level: Optional[str] = None,
    resolved: Optional[bool] = None
):
    """获取告警列表"""
    async with get_async_db() as db:
        where = "1=1"
        params = {}
        
        if level:
            where += " AND v.validation_level = :level"
            params['level'] = level
        if resolved is not None:
            where += " AND v.resolved = :resolved"
            params['resolved'] = resolved
        
        # 总数
        count_result = await db.execute(
            text(f"SELECT COUNT(*) FROM data_validation_log v WHERE {where}"),
            params
        )
        total = count_result.fetchone()[0]
        
        # 分页
        params['offset'] = (page - 1) * page_size
        params['limit'] = page_size
        
        result = await db.execute(text(f"""
            SELECT v.id, v.validation_level, v.fund_code, f.fund_name, v.rule_name,
                   v.nav_date, v.actual_value, v.remarks, v.resolved, v.created_at
            FROM data_validation_log v
            LEFT JOIN fund f ON v.fund_code = f.fund_code
            WHERE {where}
            ORDER BY v.created_at DESC
            LIMIT :limit OFFSET :offset
        """), params)
        
        items = []
        for row in result.fetchall():
            items.append(AlertResponse(
                id=row[0],
                validation_level=row[1],
                fund_code=row[2],
                fund_name=row[3],
                rule_name=row[4] or '',
                nav_date=row[5],
                actual_value=row[6],
                remarks=row[7],
                resolved=bool(row[8]),
                created_at=row[9]
            ))
        
        return ResponseModel(data=PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=(total + page_size - 1) // page_size
        ))


@router.post("/alerts/{alert_id}/resolve")
async def resolve_alert(alert_id: int, remarks: str = ""):
    """处理告警"""
    async with get_async_db() as db:
        await db.execute(text("""
            UPDATE data_validation_log
            SET resolved = 1, resolved_at = NOW(), remarks = CONCAT(COALESCE(remarks, ''), :remarks)
            WHERE id = :id
        """), {'id': alert_id, 'remarks': f"\n处理: {remarks}" if remarks else ""})
        
    return ResponseModel(message="告警已处理")


# ==================== 基金详情 ====================

@router.get("/funds/{fund_code}", response_model=ResponseModel[FundDetailResponse])
async def get_fund_detail(fund_code: str):
    """获取基金详情"""
    async with get_async_db() as db:
        # 基本信息
        result = await db.execute(text("""
            SELECT f.fund_code, f.fund_name, f.fund_type, f.nav_record_count,
                   f.nav_start_date, f.nav_end_date, f.data_quality, f.last_nav_update, f.sync_status,
                   qs.overall_score, qs.quality_grade
            FROM fund f
            LEFT JOIN fund_quality_score qs ON f.fund_code = qs.fund_code AND qs.score_date = CURDATE()
            WHERE f.fund_code = :code
        """), {'code': fund_code})
        
        row = result.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="基金不存在")
        
        # 最近净值
        nav_result = await db.execute(text("""
            SELECT fund_code, nav_date, nav, accumulated_nav, daily_return, source, is_validated
            FROM fund_nav
            WHERE fund_code = :code
            ORDER BY nav_date DESC
            LIMIT 30
        """), {'code': fund_code})
        
        recent_nav = []
        for nav_row in nav_result.fetchall():
            recent_nav.append(FundNavResponse(
                fund_code=nav_row[0],
                nav_date=nav_row[1],
                nav=float(nav_row[2]),
                accumulated_nav=float(nav_row[3]) if nav_row[3] else None,
                daily_return=float(nav_row[4]) if nav_row[4] else None,
                source=nav_row[5],
                is_validated=bool(nav_row[6])
            ))
        
        return ResponseModel(data=FundDetailResponse(
            fund_code=row[0],
            fund_name=row[1],
            fund_type=row[2],
            nav_record_count=row[3] or 0,
            nav_start_date=row[4],
            nav_end_date=row[5],
            data_quality=row[6],
            quality_score=float(row[9]) if row[9] else None,
            quality_grade=row[10],
            last_nav_update=row[7],
            sync_status=row[8] or 'pending',
            recent_nav=recent_nav
        ))


# ==================== 数据源状态 ====================

@router.get("/sources/status", response_model=ResponseModel[List[DataSourceStatusResponse]])
async def get_sources_status():
    """获取数据源状态"""
    async with get_async_db() as db:
        result = await db.execute(text("""
            SELECT source_name, is_available, response_time_ms, success_rate, check_time
            FROM data_source_status
            WHERE check_time >= DATE_SUB(NOW(), INTERVAL 1 HOUR)
            ORDER BY check_time DESC
        """))
        
        sources = []
        seen = set()
        for row in result.fetchall():
            if row[0] not in seen:
                seen.add(row[0])
                sources.append(DataSourceStatusResponse(
                    source_name=row[0],
                    is_available=bool(row[1]),
                    response_time_ms=row[2],
                    success_rate=float(row[3]) if row[3] else None,
                    last_check_time=row[4]
                ))
        
        # 如果没有记录，返回默认数据源
        if not sources:
            sources = [
                DataSourceStatusResponse(source_name="tiantian", is_available=True, last_check_time=None),
                DataSourceStatusResponse(source_name="akshare", is_available=True, last_check_time=None)
            ]
        
        return ResponseModel(data=sources)
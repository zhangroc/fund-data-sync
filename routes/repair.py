"""
数据验证和修复 API 路由
"""
from typing import List, Optional
from fastapi import APIRouter, Query, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import text

from repository.database import get_async_db
from service.repair_service import FundDataRepairService

router = APIRouter()
repair_service = FundDataRepairService()


class ValidateRequest(BaseModel):
    """验证请求"""
    min_score: float = 60.0
    save_result: bool = True


class RepairRequest(BaseModel):
    """修复请求"""
    fund_codes: Optional[List[str]] = None
    repair_all_poor: bool = False
    min_score: float = 60.0
    concurrency: int = 5


class ValidateResponse(BaseModel):
    """验证响应"""
    total_funds: int
    excellent: int
    good: int
    fair: int
    poor: int
    need_repair_count: int
    need_repair_list: List[dict]
    duration: int


class RepairResponse(BaseModel):
    """修复响应"""
    total: int
    success: int
    failed: int
    total_deleted: int
    total_inserted: int
    duration: int
    task_id: Optional[int] = None


@router.post("/validate/all")
async def validate_all_funds(request: ValidateRequest = None):
    """
    验证所有基金数据质量
    
    返回各质量等级的基金数量和需要修复的基金列表
    """
    if request is None:
        request = ValidateRequest()
    
    stats = await repair_service.validate_all_funds(min_score=request.min_score)
    
    return {
        "success": True,
        "message": f"验证完成，{len(stats['need_repair'])} 只基金需要修复",
        "data": {
            "total_funds": stats['total_funds'],
            "excellent": stats['excellent'],
            "good": stats['good'],
            "fair": stats['fair'],
            "poor": stats['poor'],
            "need_repair_count": len(stats['need_repair']),
            "need_repair_list": stats['need_repair'],
            "duration": stats.get('duration', 0)
        }
    }


@router.post("/repair/fund/{fund_code}")
async def repair_single_fund(fund_code: str):
    """
    修复单只基金数据
    
    删除旧数据并重新获取导入
    """
    # 获取基金名称
    async with get_async_db() as db:
        result = await db.execute(text("""
            SELECT fund_name FROM fund WHERE fund_code = :code
        """), {'code': fund_code})
        row = result.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail=f"基金 {fund_code} 不存在")
        
        fund_name = row[0]
    
    # 执行修复
    result = await repair_service.repair_fund(fund_code, fund_name)
    
    if result['status'] == 'success':
        return {
            "success": True,
            "message": f"基金 {fund_code} 修复成功",
            "data": result
        }
    else:
        return {
            "success": False,
            "message": f"基金 {fund_code} 修复失败：{result.get('error')}",
            "data": result
        }


@router.post("/repair/batch")
async def repair_batch_funds(request: RepairRequest, background_tasks: BackgroundTasks):
    """
    批量修复基金数据
    
    可以指定基金代码列表，或修复所有低质量基金
    """
    # 创建任务记录
    async with get_async_db() as db:
        result = await db.execute(text("""
            INSERT INTO data_sync_task
            (task_type, task_name, fund_codes, priority, status, total_count)
            VALUES ('quality_check', '批量数据修复', :codes, 1, 'pending', :total)
        """), {
            'codes': str(request.fund_codes) if request.fund_codes else 'all_poor',
            'total': len(request.fund_codes) if request.fund_codes else 0
        })
        task_id = result.lastrowid
    
    # 后台执行
    async def execute_repair():
        try:
            # 更新状态为运行中
            async with get_async_db() as db:
                await db.execute(text("""
                    UPDATE data_sync_task SET status = 'running', started_at = NOW()
                    WHERE id = :id
                """), {'id': task_id})
            
            # 如果需要修复所有低质量基金，先验证
            if request.repair_all_poor or not request.fund_codes:
                validation_stats = await repair_service.validate_all_funds(
                    min_score=request.min_score
                )
                fund_list = validation_stats['need_repair']
            else:
                # 获取基金名称
                fund_list = []
                async with get_async_db() as db:
                    for code in request.fund_codes:
                        result = await db.execute(text("""
                            SELECT fund_code, fund_name FROM fund WHERE fund_code = :code
                        """), {'code': code})
                        row = result.fetchone()
                        if row:
                            fund_list.append({
                                'fund_code': row[0],
                                'fund_name': row[1]
                            })
            
            # 执行批量修复
            repair_stats = await repair_service.repair_batch(
                fund_list,
                concurrency=request.concurrency
            )
            
            # 更新任务状态
            async with get_async_db() as db:
                await db.execute(text("""
                    UPDATE data_sync_task
                    SET status = :status,
                        completed_at = NOW(),
                        duration_seconds = :duration,
                        success_count = :success,
                        failed_count = :failed,
                        records_inserted = :inserted,
                        records_updated = :deleted
                    WHERE id = :id
                """), {
                    'id': task_id,
                    'status': 'success' if repair_stats['failed'] == 0 else 'partial',
                    'duration': repair_stats['duration'],
                    'success': repair_stats['success'],
                    'failed': repair_stats['failed'],
                    'inserted': repair_stats['total_inserted'],
                    'deleted': repair_stats['total_deleted']
                })
                
        except Exception as e:
            # 更新为失败
            async with get_async_db() as db:
                await db.execute(text("""
                    UPDATE data_sync_task
                    SET status = 'failed',
                        completed_at = NOW(),
                        error_message = :error
                    WHERE id = :id
                """), {
                    'id': task_id,
                    'error': str(e)[:500]
                })
    
    background_tasks.add_task(execute_repair)
    
    return {
        "success": True,
        "message": f"已创建修复任务，共 {len(request.fund_codes) if request.fund_codes else '所有低质量'} 只基金",
        "data": {
            "task_id": task_id,
            "status": "pending"
        }
    }


@router.get("/repair/status/{task_id}")
async def get_repair_status(task_id: int):
    """获取修复任务状态"""
    async with get_async_db() as db:
        result = await db.execute(text("""
            SELECT id, task_type, task_name, status, total_count, success_count,
                   failed_count, records_inserted, records_updated,
                   started_at, completed_at, duration_seconds, error_message
            FROM data_sync_task
            WHERE id = :id
        """), {'id': task_id})
        
        row = result.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="任务不存在")
        
        return {
            "success": True,
            "data": {
                "task_id": row[0],
                "task_type": row[1],
                "task_name": row[2],
                "status": row[3],
                "total_count": row[4],
                "success_count": row[5],
                "failed_count": row[6],
                "records_inserted": row[7],
                "records_updated": row[8],
                "started_at": row[9],
                "completed_at": row[10],
                "duration_seconds": row[11],
                "error_message": row[12]
            }
        }


@router.get("/quality/low-score-funds")
async def get_low_score_funds(
    min_score: float = Query(60.0, description="最低分数"),
    limit: int = Query(100, description="返回数量限制")
):
    """获取低质量评分的基金列表"""
    async with get_async_db() as db:
        result = await db.execute(text("""
            SELECT f.fund_code, f.fund_name, f.nav_record_count,
                   qs.overall_score, qs.quality_grade, qs.anomaly_count
            FROM fund f
            LEFT JOIN fund_quality_score qs ON f.fund_code = qs.fund_code 
                AND qs.score_date = CURDATE()
            WHERE f.status = 'active' AND f.nav_record_count > 0
            AND (qs.overall_score < :score OR qs.overall_score IS NULL)
            ORDER BY qs.overall_score ASC
            LIMIT :limit
        """), {'score': min_score, 'limit': limit})
        
        funds = []
        for row in result.fetchall():
            funds.append({
                'fund_code': row[0],
                'fund_name': row[1],
                'nav_record_count': row[2],
                'quality_score': float(row[3]) if row[3] else None,
                'quality_grade': row[4],
                'anomaly_count': row[5]
            })
        
        return {
            "success": True,
            "data": {
                "total": len(funds),
                "funds": funds
            }
        }

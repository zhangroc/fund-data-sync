"""
API 响应模型
"""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Any, Generic, TypeVar
from pydantic import BaseModel, Field

T = TypeVar('T')


class ResponseModel(BaseModel, Generic[T]):
    """通用响应模型"""
    success: bool = True
    message: str = ""
    data: Optional[T] = None


class DashboardStatsResponse(BaseModel):
    """仪表盘统计响应"""
    total_funds: int
    total_nav_records: int
    excellent_count: int
    good_count: int
    fair_count: int
    poor_count: int
    unknown_count: int
    today_updated: int
    today_inserted: int
    avg_quality_score: Optional[float] = None


class TaskResponse(BaseModel):
    """任务响应"""
    id: int
    task_type: str
    task_name: str
    status: str
    total_count: int
    success_count: int
    failed_count: int
    records_inserted: int
    records_updated: int
    progress_percent: float
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None


class CreateTaskRequest(BaseModel):
    """创建任务请求"""
    task_type: str = Field(..., description="任务类型: daily_update/backfill/quality_check")
    task_name: str = Field(..., description="任务名称")
    fund_codes: Optional[List[str]] = Field(None, description="基金代码列表")
    date_start: Optional[date] = Field(None, description="开始日期")
    date_end: Optional[date] = Field(None, description="结束日期")
    priority: int = Field(5, description="优先级 1-10")


class QualityScoreResponse(BaseModel):
    """质量评分响应"""
    fund_code: str
    fund_name: Optional[str] = None
    overall_score: float
    quality_grade: str
    completeness_score: float
    accuracy_score: float
    consistency_score: float
    timeliness_score: float
    nav_record_count: int
    update_lag_days: int


class AlertResponse(BaseModel):
    """告警响应"""
    id: int
    validation_level: str
    fund_code: str
    fund_name: Optional[str] = None
    rule_name: str
    nav_date: Optional[date] = None
    actual_value: Optional[str] = None
    remarks: Optional[str] = None
    resolved: bool
    created_at: datetime


class FundNavResponse(BaseModel):
    """基金净值响应"""
    fund_code: str
    nav_date: date
    nav: float
    accumulated_nav: Optional[float] = None
    daily_return: Optional[float] = None
    source: Optional[str] = None
    is_validated: bool


class FundDetailResponse(BaseModel):
    """基金详情响应"""
    fund_code: str
    fund_name: str
    fund_type: Optional[str] = None
    nav_record_count: int
    nav_start_date: Optional[date] = None
    nav_end_date: Optional[date] = None
    data_quality: Optional[str] = None
    quality_score: Optional[float] = None
    quality_grade: Optional[str] = None
    last_nav_update: Optional[datetime] = None
    sync_status: str
    recent_nav: List[FundNavResponse] = []


class PaginatedResponse(BaseModel, Generic[T]):
    """分页响应"""
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class DataSourceStatusResponse(BaseModel):
    """数据源状态响应"""
    source_name: str
    is_available: bool
    response_time_ms: Optional[int] = None
    success_rate: Optional[float] = None
    last_check_time: Optional[datetime] = None
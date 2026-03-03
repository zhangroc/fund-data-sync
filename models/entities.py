"""
数据模型定义
"""
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    DAILY_UPDATE = "daily_update"
    BACKFILL = "backfill"
    QUALITY_CHECK = "quality_check"
    CROSS_VALIDATE = "cross_validate"


class ValidationLevel(str, Enum):
    FATAL = "fatal"
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ValidationStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"


class QualityGrade(str, Enum):
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"


class DataSource(str, Enum):
    TIANTIAN = "tiantian"
    AKSHARE = "akshare"
    YINGMI = "yingmi"


# ==================== 净值记录 ====================

class NavRecord(BaseModel):
    """净值记录"""
    fund_code: str
    nav_date: date
    nav: Decimal
    accumulated_nav: Optional[Decimal] = None
    daily_return: Optional[Decimal] = None
    dividend: Decimal = Decimal("0")
    split_ratio: Decimal = Decimal("1")
    source: str
    fetch_time: datetime = Field(default_factory=datetime.now)
    
    class Config:
        json_encoders = {
            Decimal: lambda v: float(v),
            date: lambda v: v.isoformat(),
            datetime: lambda v: v.isoformat()
        }


class NavRecordBatch(BaseModel):
    """批量净值记录"""
    fund_code: str
    records: List[NavRecord]
    source: str


# ==================== 校验结果 ====================

class ValidationResult(BaseModel):
    """校验结果"""
    validation_type: str
    fund_code: str
    nav_date: Optional[date] = None
    validation_level: ValidationLevel
    status: ValidationStatus
    rule_name: Optional[str] = None
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    deviation_rate: Optional[Decimal] = None
    source_records: Optional[List[dict]] = None
    remarks: Optional[str] = None


# ==================== 质量评分 ====================

class QualityScore(BaseModel):
    """基金数据质量评分"""
    fund_code: str
    score_date: date
    
    # 完整性
    completeness_score: Optional[Decimal] = None
    missing_days: int = 0
    total_expected_days: int = 0
    
    # 准确性
    accuracy_score: Optional[Decimal] = None
    anomaly_count: int = 0
    cross_validation_pass_rate: Optional[Decimal] = None
    
    # 一致性
    consistency_score: Optional[Decimal] = None
    nav_accumulated_mismatch: int = 0
    
    # 及时性
    timeliness_score: Optional[Decimal] = None
    latest_nav_date: Optional[date] = None
    update_lag_days: int = 0
    
    # 综合
    overall_score: Optional[Decimal] = None
    quality_grade: Optional[QualityGrade] = None
    
    details: Optional[dict] = None


# ==================== 同步任务 ====================

class SyncTask(BaseModel):
    """同步任务"""
    id: Optional[int] = None
    task_type: TaskType
    task_name: str
    batch_id: Optional[str] = None
    
    # 任务范围
    fund_codes: Optional[List[str]] = None
    date_start: Optional[date] = None
    date_end: Optional[date] = None
    source: Optional[str] = None
    
    # 执行状态
    status: TaskStatus = TaskStatus.PENDING
    priority: int = 5
    
    # 进度统计
    total_count: int = 0
    success_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    
    # 执行信息
    scheduled_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    
    # 错误信息
    error_message: Optional[str] = None
    error_detail: Optional[str] = None
    retry_count: int = 0
    max_retry: int = 3
    
    # 结果统计
    records_inserted: int = 0
    records_updated: int = 0
    records_failed: int = 0
    validation_errors: int = 0
    
    # 审计
    created_by: str = "system"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class CreateTaskRequest(BaseModel):
    """创建任务请求"""
    task_type: TaskType
    task_name: str
    fund_codes: Optional[List[str]] = None
    date_start: Optional[date] = None
    date_end: Optional[date] = None
    source: Optional[str] = None
    priority: int = 5


# ==================== 基金信息 ====================

class FundInfo(BaseModel):
    """基金基本信息"""
    fund_code: str
    fund_name: str
    fund_type: Optional[str] = None
    fund_company: Optional[str] = None
    establishment_date: Optional[date] = None
    is_index_fund: bool = False
    risk_level: Optional[str] = None
    status: str = "active"
    
    # 数据统计
    nav_record_count: int = 0
    nav_start_date: Optional[date] = None
    nav_end_date: Optional[date] = None
    data_quality: Optional[str] = None
    
    # 同步状态
    last_nav_update: Optional[datetime] = None
    sync_status: str = "pending"


# ==================== API 响应模型 ====================

class DashboardStats(BaseModel):
    """仪表盘统计数据"""
    total_funds: int
    total_nav_records: int
    excellent_count: int
    good_count: int
    fair_count: int
    poor_count: int
    unknown_count: int
    today_updated: int
    today_inserted: int
    avg_quality_score: Optional[Decimal] = None


class TaskProgress(BaseModel):
    """任务进度"""
    task_id: int
    task_type: str
    task_name: str
    status: TaskStatus
    progress_percent: float
    success_count: int
    failed_count: int
    total_count: int
    started_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None


class QualityReport(BaseModel):
    """质量报告"""
    report_date: date
    total_funds: int
    avg_score: Decimal
    excellent_count: int
    good_count: int
    fair_count: int
    poor_count: int
    top_issues: List[dict]
    score_trend: List[dict]


class AlertItem(BaseModel):
    """告警项"""
    id: int
    level: ValidationLevel
    fund_code: str
    fund_name: Optional[str] = None
    rule_name: str
    nav_date: Optional[date] = None
    actual_value: Optional[str] = None
    created_at: datetime
    resolved: bool = False


class PaginatedResponse(BaseModel):
    """分页响应"""
    items: List
    total: int
    page: int
    page_size: int
    total_pages: int
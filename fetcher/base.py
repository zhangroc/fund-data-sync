"""
数据采集器基类
"""
from abc import ABC, abstractmethod
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
import asyncio

from models.entities import NavRecord, FundInfo


class BaseFetcher(ABC):
    """数据采集器基类"""
    
    # 数据源名称
    SOURCE_NAME: str = "base"
    
    # 请求间隔（秒）
    RATE_LIMIT: float = 0.3
    
    def __init__(self):
        self._last_request_time: Optional[datetime] = None
    
    @abstractmethod
    async def fetch_fund_list(self) -> List[FundInfo]:
        """获取基金列表"""
        pass
    
    @abstractmethod
    async def fetch_nav_history(
        self, 
        fund_code: str, 
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        pages: int = 10
    ) -> List[NavRecord]:
        """获取历史净值"""
        pass
    
    @abstractmethod
    async def fetch_latest_nav(self, fund_code: str) -> Optional[NavRecord]:
        """获取最新净值"""
        pass
    
    async def _rate_limit(self):
        """限流控制"""
        if self._last_request_time:
            elapsed = (datetime.now() - self._last_request_time).total_seconds()
            if elapsed < self.RATE_LIMIT:
                await asyncio.sleep(self.RATE_LIMIT - elapsed)
        self._last_request_time = datetime.now()
    
    def _parse_decimal(self, value, default: Decimal = Decimal("0")) -> Decimal:
        """安全解析 Decimal"""
        if value is None or value == '' or value == '--':
            return default
        try:
            return Decimal(str(value))
        except:
            return default
    
    def _parse_date(self, value: str) -> Optional[date]:
        """安全解析日期"""
        if not value or value == '--':
            return None
        try:
            return datetime.strptime(value, '%Y-%m-%d').date()
        except:
            try:
                return datetime.strptime(value, '%Y/%m/%d').date()
            except:
                return None
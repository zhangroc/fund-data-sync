"""
akshare 数据采集器
数据来源: akshare 库（聚合多个数据源）
"""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from fetcher.base import BaseFetcher
from models.entities import NavRecord, FundInfo

# 延迟导入 akshare，避免未安装时报错
try:
    import akshare as ak
    AKSHARE_AVAILABLE = True
except ImportError:
    AKSHARE_AVAILABLE = False
    print("警告: akshare 未安装，部分功能不可用")


class AkshareFetcher(BaseFetcher):
    """akshare 数据采集器"""
    
    SOURCE_NAME = "akshare"
    RATE_LIMIT = 0.5  # akshare 限流更严格
    
    def __init__(self):
        super().__init__()
        if not AKSHARE_AVAILABLE:
            raise RuntimeError("akshare 未安装，请运行: pip install akshare")
    
    async def fetch_fund_list(self) -> List[FundInfo]:
        """获取开放式基金列表"""
        try:
            # 使用同步方法，需要在异步环境运行
            import asyncio
            loop = asyncio.get_event_loop()
            df = await loop.run_in_executor(None, ak.fund_name_em)
            
            funds = []
            for _, row in df.iterrows():
                fund = FundInfo(
                    fund_code=str(row['基金代码']),
                    fund_name=row['基金简称'],
                    fund_type=row.get('基金类型'),
                    fund_company=row.get('基金公司')
                )
                funds.append(fund)
            
            return funds
            
        except Exception as e:
            print(f"akshare 获取基金列表失败: {e}")
            return []
    
    async def fetch_nav_history(
        self,
        fund_code: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        pages: int = 10
    ) -> List[NavRecord]:
        """获取历史净值"""
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            
            # 调用 akshare
            df = await loop.run_in_executor(
                None,
                lambda: ak.fund_open_fund_info_em(
                    fund_code,
                    indicator='单位净值走势'
                )
            )
            
            if df is None or df.empty:
                return []
            
            records = []
            for _, row in df.iterrows():
                try:
                    nav_date = self._parse_date(str(row['净值日期']))
                    if not nav_date:
                        continue
                    
                    # 日期过滤
                    if start_date and nav_date < start_date:
                        continue
                    if end_date and nav_date > end_date:
                        continue
                    
                    record = NavRecord(
                        fund_code=fund_code,
                        nav_date=nav_date,
                        nav=self._parse_decimal(row['单位净值']),
                        accumulated_nav=self._parse_decimal(row.get('累计净值')),
                        daily_return=self._parse_decimal(row.get('日增长率')) / Decimal("100") if row.get('日增长率') else None,
                        source=self.SOURCE_NAME,
                        fetch_time=datetime.now()
                    )
                    records.append(record)
                    
                except Exception as e:
                    print(f"解析净值记录失败: {e}")
                    continue
            
            return records
            
        except Exception as e:
            print(f"akshare 获取 {fund_code} 净值历史失败: {e}")
            return []
    
    async def fetch_latest_nav(self, fund_code: str) -> Optional[NavRecord]:
        """获取最新净值"""
        try:
            records = await self.fetch_nav_history(fund_code, pages=1)
            return records[0] if records else None
            
        except Exception as e:
            print(f"akshare 获取 {fund_code} 最新净值失败: {e}")
            return None
    
    async def fetch_realtime_estimate(self, fund_code: str) -> Optional[dict]:
        """获取实时估值"""
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            
            df = await loop.run_in_executor(
                None,
                lambda: ak.fund_etf_spot_em()
            )
            
            row = df[df['代码'] == fund_code]
            if row.empty:
                return None
            
            return {
                'fund_code': fund_code,
                'estimate_nav': Decimal(str(row['最新价'].values[0])),
                'change_percent': Decimal(str(row['涨跌幅'].values[0])),
                'volume': row['成交量'].values[0],
                'amount': row['成交额'].values[0]
            }
            
        except Exception as e:
            print(f"akshare 获取 {fund_code} 实时估值失败: {e}")
            return None
"""
多源数据采集协调器
负责协调多个数据源的数据采集，支持交叉验证
"""
from datetime import date, datetime
from typing import List, Optional, Dict
from decimal import Decimal
import asyncio

from fetcher.base import BaseFetcher
from fetcher.tiantian import TiantianFetcher
from models.entities import NavRecord, FundInfo


class MultiSourceFetcher:
    """多源数据采集协调器"""
    
    def __init__(self, sources: List[str] = None):
        """
        初始化
        
        Args:
            sources: 启用的数据源列表，默认 ['tiantian', 'akshare']
        """
        self.sources = sources or ['tiantian']
        self._fetchers: Dict[str, BaseFetcher] = {}
        
        # 初始化采集器
        if 'tiantian' in self.sources:
            self._fetchers['tiantian'] = TiantianFetcher()
        
        # akshare 可选（需要安装）
        if 'akshare' in self.sources:
            try:
                from fetcher.akshare_fetcher import AkshareFetcher
                self._fetchers['akshare'] = AkshareFetcher()
            except Exception as e:
                print(f"akshare 采集器初始化失败: {e}")
    
    async def close(self):
        """关闭所有采集器"""
        for fetcher in self._fetchers.values():
            if hasattr(fetcher, 'close'):
                await fetcher.close()
    
    @property
    def primary_fetcher(self) -> Optional[BaseFetcher]:
        """主数据源采集器"""
        return self._fetchers.get('tiantian')
    
    async def fetch_nav_history(
        self,
        fund_code: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        pages: int = 10,
        use_all_sources: bool = False
    ) -> Dict[str, List[NavRecord]]:
        """
        获取历史净值（多源）
        
        Args:
            fund_code: 基金代码
            start_date: 开始日期
            end_date: 结束日期
            pages: 每个数据源获取的页数
            use_all_sources: 是否使用所有数据源
        
        Returns:
            Dict[source_name, List[NavRecord]]
        """
        results = {}
        
        if use_all_sources:
            # 并行从所有数据源获取
            tasks = []
            source_names = []
            
            for name, fetcher in self._fetchers.items():
                tasks.append(fetcher.fetch_nav_history(
                    fund_code, start_date, end_date, pages
                ))
                source_names.append(name)
            
            fetched_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for name, result in zip(source_names, fetched_results):
                if isinstance(result, Exception):
                    print(f"{name} 获取失败: {result}")
                    results[name] = []
                else:
                    results[name] = result
        else:
            # 只使用主数据源
            if self.primary_fetcher:
                results['tiantian'] = await self.primary_fetcher.fetch_nav_history(
                    fund_code, start_date, end_date, pages
                )
        
        return results
    
    async def fetch_latest_nav(
        self,
        fund_code: str,
        use_all_sources: bool = False
    ) -> Dict[str, Optional[NavRecord]]:
        """获取最新净值（多源）"""
        results = {}
        
        if use_all_sources:
            tasks = []
            source_names = []
            
            for name, fetcher in self._fetchers.items():
                tasks.append(fetcher.fetch_latest_nav(fund_code))
                source_names.append(name)
            
            fetched_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for name, result in zip(source_names, fetched_results):
                if isinstance(result, Exception):
                    results[name] = None
                else:
                    results[name] = result
        else:
            if self.primary_fetcher:
                results['tiantian'] = await self.primary_fetcher.fetch_latest_nav(fund_code)
        
        return results
    
    async def cross_validate(
        self,
        fund_code: str,
        nav_date: date,
        threshold: Decimal = Decimal("0.001")
    ) -> Dict:
        """
        交叉验证
        
        Args:
            fund_code: 基金代码
            nav_date: 净值日期
            threshold: 差异阈值
        
        Returns:
            验证结果
        """
        # 从所有数据源获取指定日期数据
        results = await self.fetch_nav_history(
            fund_code,
            start_date=nav_date,
            end_date=nav_date,
            use_all_sources=True
        )
        
        # 提取净值
        nav_values = []
        for source, records in results.items():
            for record in records:
                if record.nav_date == nav_date:
                    nav_values.append({
                        'source': source,
                        'nav': record.nav,
                        'accumulated_nav': record.accumulated_nav
                    })
        
        if len(nav_values) < 2:
            return {
                'status': 'insufficient_data',
                'message': '数据源不足，无法交叉验证',
                'records': nav_values
            }
        
        # 计算差异
        navs = [v['nav'] for v in nav_values]
        max_nav = max(navs)
        min_nav = min(navs)
        diff_rate = (max_nav - min_nav) / min_nav if min_nav > 0 else Decimal("0")
        
        if diff_rate > threshold:
            return {
                'status': 'warning',
                'message': f'多源数据差异 {float(diff_rate):.4%} 超过阈值 {float(threshold):.4%}',
                'diff_rate': diff_rate,
                'threshold': threshold,
                'records': nav_values
            }
        
        return {
            'status': 'pass',
            'message': '多源数据一致',
            'diff_rate': diff_rate,
            'records': nav_values
        }
    
    async def batch_fetch_nav(
        self,
        fund_codes: List[str],
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        pages: int = 5,
        concurrency: int = 5
    ) -> Dict[str, List[NavRecord]]:
        """
        批量获取净值数据
        
        Args:
            fund_codes: 基金代码列表
            start_date: 开始日期
            end_date: 结束日期
            pages: 每只基金获取页数
            concurrency: 并发数
        """
        results = {}
        semaphore = asyncio.Semaphore(concurrency)
        
        async def fetch_one(code: str) -> tuple:
            async with semaphore:
                try:
                    records = await self.primary_fetcher.fetch_nav_history(
                        code, start_date, end_date, pages
                    )
                    return code, records
                except Exception as e:
                    print(f"获取 {code} 失败: {e}")
                    return code, []
        
        tasks = [fetch_one(code) for code in fund_codes]
        fetched_results = await asyncio.gather(*tasks)
        
        for code, records in fetched_results:
            results[code] = records
        
        return results
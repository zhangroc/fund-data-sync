"""
天天基金网数据采集器
数据来源: http://fund.eastmoney.com
"""
import httpx
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
import json

from fetcher.base import BaseFetcher
from models.entities import NavRecord, FundInfo


class TiantianFetcher(BaseFetcher):
    """天天基金数据采集器"""
    
    SOURCE_NAME = "tiantian"
    RATE_LIMIT = 0.3
    
    # API 端点
    FUND_LIST_URL = "http://fund.eastmoney.com/js/fundcode_search.js"
    FUND_INFO_URL = "http://fundgz.1234567.com.cn/js/{code}.js"
    NAV_HISTORY_URL = "http://api.fund.eastmoney.com/f10/lsjz"
    FUND_DETAIL_URL = "http://fund.eastmoney.com/pingzhongdata/{code}.js"
    
    def __init__(self):
        super().__init__()
        self.client = httpx.AsyncClient(
            timeout=30,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Referer': 'http://fund.eastmoney.com/'
            }
        )
    
    async def close(self):
        """关闭客户端"""
        await self.client.aclose()
    
    async def fetch_fund_list(self) -> List[FundInfo]:
        """
        获取全部基金列表
        返回基金代码、名称、类型等基本信息
        """
        await self._rate_limit()
        
        try:
            response = await self.client.get(self.FUND_LIST_URL)
            response.encoding = 'utf-8'
            text = response.text
            
            # 解析 JS 格式数据: var r = [["000001","HXCZHH","华夏成长混合","混合型","HUAXIACHENGZHANGHUNHE"],...]
            funds = []
            
            # 提取数组部分
            if 'var r = [[' in text:
                start = text.index('var r = [[') + 9
                end = text.rindex(']];') + 1
                json_str = text[start:end]
                
                data = json.loads(json_str)
                
                for item in data:
                    if len(item) >= 3:
                        fund = FundInfo(
                            fund_code=item[0],
                            fund_name=item[2],
                            fund_type=item[3] if len(item) > 3 else None,
                            fund_company=item[1] if len(item) > 1 else None
                        )
                        funds.append(fund)
            
            return funds
            
        except Exception as e:
            print(f"获取基金列表失败: {e}")
            return []
    
    async def fetch_nav_history(
        self,
        fund_code: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        pages: int = 10
    ) -> List[NavRecord]:
        """
        获取历史净值数据
        
        Args:
            fund_code: 基金代码
            start_date: 开始日期
            end_date: 结束日期
            pages: 获取页数，每页20条
        """
        all_records = []
        
        for page in range(1, pages + 1):
            await self._rate_limit()
            
            params = {
                'fundCode': fund_code,
                'pageIndex': page,
                'pageSize': 20,
                'startDate': start_date.strftime('%Y-%m-%d') if start_date else '',
                'endDate': end_date.strftime('%Y-%m-%d') if end_date else ''
            }
            
            try:
                response = await self.client.get(self.NAV_HISTORY_URL, params=params)
                data = response.json()
                
                if 'Data' not in data or 'LSJZList' not in data['Data']:
                    break
                
                nav_list = data['Data']['LSJZList']
                if not nav_list:
                    break
                
                for item in nav_list:
                    record = self._parse_nav_item(fund_code, item)
                    if record:
                        all_records.append(record)
                
                # 如果返回数据少于20条，说明已经是最后一页
                if len(nav_list) < 20:
                    break
                    
            except Exception as e:
                print(f"获取 {fund_code} 第{page}页净值失败: {e}")
                break
        
        return all_records
    
    def _parse_nav_item(self, fund_code: str, item: dict) -> Optional[NavRecord]:
        """解析净值数据项"""
        try:
            nav_date = self._parse_date(item.get('FSRQ'))
            if not nav_date:
                return None
            
            nav = self._parse_decimal(item.get('DWJZ'))
            accumulated_nav = self._parse_decimal(item.get('LJJZ'))
            
            # 日收益率
            daily_return = Decimal("0")
            jzzzl = item.get('JZZZL')
            if jzzzl and jzzzl != '--':
                try:
                    daily_return = Decimal(str(jzzzl)) / Decimal("100")
                except:
                    pass
            
            # 分红
            dividend = Decimal("0")
            fhsp = item.get('FHSP')
            if fhsp and fhsp != '--':
                try:
                    dividend = Decimal(str(fhsp))
                except:
                    pass
            
            return NavRecord(
                fund_code=fund_code,
                nav_date=nav_date,
                nav=nav,
                accumulated_nav=accumulated_nav,
                daily_return=daily_return,
                dividend=dividend,
                source=self.SOURCE_NAME,
                fetch_time=datetime.now()
            )
            
        except Exception as e:
            print(f"解析净值数据失败: {e}")
            return None
    
    async def fetch_latest_nav(self, fund_code: str) -> Optional[NavRecord]:
        """获取最新净值（实时估值）"""
        await self._rate_limit()
        
        try:
            url = self.FUND_INFO_URL.format(code=fund_code)
            response = await self.client.get(url)
            response.encoding = 'utf-8'
            text = response.text
            
            # 解析 JSONP: jsonpgz({"fundcode":"000001",...})
            if 'jsonpgz(' in text:
                start = text.index('jsonpgz(') + 8
                end = text.rindex(')')
                json_str = text[start:end]
                data = json.loads(json_str)
                
                return NavRecord(
                    fund_code=fund_code,
                    nav_date=self._parse_date(data.get('jzrq')),
                    nav=self._parse_decimal(data.get('gsz')),  # 估值
                    accumulated_nav=self._parse_decimal(data.get('gszzl')),  # 估值增长率
                    daily_return=self._parse_decimal(data.get('gszzl')) / Decimal("100") if data.get('gszzl') else None,
                    source=self.SOURCE_NAME,
                    fetch_time=datetime.now()
                )
            
            return None
            
        except Exception as e:
            print(f"获取 {fund_code} 最新净值失败: {e}")
            return None
    
    async def fetch_fund_detail(self, fund_code: str) -> Optional[dict]:
        """获取基金详细信息"""
        await self._rate_limit()
        
        try:
            url = self.FUND_DETAIL_URL.format(code=fund_code)
            response = await self.client.get(url)
            response.encoding = 'utf-8'
            text = response.text
            
            # 解析 JS 变量
            # var fS_name = "华夏成长混合";
            # var fund_jjlx = "混合型";
            # ...
            detail = {}
            
            import re
            
            # 基金名称
            match = re.search(r'var fS_name = "(.+?)";', text)
            if match:
                detail['fund_name'] = match.group(1)
            
            # 基金类型
            match = re.search(r'var fund_jjlx = "(.+?)";', text)
            if match:
                detail['fund_type'] = match.group(1)
            
            # 基金规模
            match = re.search(r'var fund_gm = "(.+?)";', text)
            if match:
                detail['total_assets'] = match.group(1)
            
            # 成立日期
            match = re.search(r'var fundEstablishmentDate = "(.+?)";', text)
            if match:
                detail['establishment_date'] = match.group(1)
            
            return detail
            
        except Exception as e:
            print(f"获取 {fund_code} 详情失败: {e}")
            return None
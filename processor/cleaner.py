"""
数据清洗器
"""
from datetime import date
from decimal import Decimal
from typing import List, Optional, Tuple
from models.entities import NavRecord


class DataCleaner:
    """数据清洗器"""
    
    def __init__(self):
        # 异常阈值配置
        self.max_daily_return = Decimal("0.20")  # 日收益率最大20%
        self.min_nav = Decimal("0.01")           # 最小净值
        self.max_nav = Decimal("10000")          # 最大净值
    
    def clean(self, records: List[NavRecord]) -> Tuple[List[NavRecord], List[dict]]:
        """
        清洗数据
        
        Returns:
            (清洗后的数据, 异常记录列表)
        """
        cleaned = []
        anomalies = []
        
        for record in records:
            issues = self._check_record(record)
            
            if issues:
                anomalies.append({
                    'fund_code': record.fund_code,
                    'nav_date': record.nav_date,
                    'issues': issues,
                    'record': record
                })
            
            # 即使有异常也保留，但标记
            cleaned.append(record)
        
        return cleaned, anomalies
    
    def _check_record(self, record: NavRecord) -> List[str]:
        """检查单条记录"""
        issues = []
        
        # 1. 净值为空或零
        if record.nav is None or record.nav <= 0:
            issues.append(f"净值无效: {record.nav}")
        
        # 2. 净值范围异常
        if record.nav < self.min_nav:
            issues.append(f"净值过低: {record.nav}")
        elif record.nav > self.max_nav:
            issues.append(f"净值过高: {record.nav}")
        
        # 3. 日收益率异常
        if record.daily_return:
            if abs(record.daily_return) > self.max_daily_return:
                issues.append(f"日收益率异常: {float(record.daily_return):.2%}")
        
        # 4. 累计净值 < 单位净值（非分红日）
        if record.accumulated_nav and record.accumulated_nav < record.nav:
            # 可能是分红导致，标记但不删除
            if record.dividend == 0 or record.dividend is None:
                issues.append(f"累计净值({record.accumulated_nav}) < 单位净值({record.nav})")
        
        return issues
    
    def deduplicate(self, records: List[NavRecord]) -> List[NavRecord]:
        """去重（按基金代码+日期+数据源）"""
        seen = set()
        result = []
        
        for record in records:
            key = (record.fund_code, record.nav_date, record.source)
            if key not in seen:
                seen.add(key)
                result.append(record)
        
        return result
    
    def fill_missing_dates(
        self, 
        records: List[NavRecord],
        start_date: date,
        end_date: date
    ) -> List[NavRecord]:
        """填充缺失日期（用前一日净值）"""
        if not records:
            return []
        
        # 按日期排序
        records = sorted(records, key=lambda r: r.nav_date)
        
        # 构建日期索引
        date_map = {r.nav_date: r for r in records}
        
        filled = []
        current_date = start_date
        last_record = records[0]
        
        while current_date <= end_date:
            if current_date in date_map:
                filled.append(date_map[current_date])
                last_record = date_map[current_date]
            else:
                # 使用前一日数据填充
                filled.append(NavRecord(
                    fund_code=last_record.fund_code,
                    nav_date=current_date,
                    nav=last_record.nav,
                    accumulated_nav=last_record.accumulated_nav,
                    daily_return=Decimal("0"),
                    source=last_record.source + "_filled",
                    fetch_time=last_record.fetch_time
                ))
            current_date = date.fromordinal(current_date.toordinal() + 1)
        
        return filled


class DataTransformer:
    """数据转换器"""
    
    @staticmethod
    def calculate_daily_return(records: List[NavRecord]) -> List[NavRecord]:
        """计算日收益率"""
        if len(records) < 2:
            return records
        
        # 按日期排序
        records = sorted(records, key=lambda r: r.nav_date)
        
        for i in range(1, len(records)):
            prev_nav = records[i-1].nav
            curr_nav = records[i].nav
            
            if prev_nav > 0:
                # 考虑分红
                dividend = records[i].dividend or Decimal("0")
                daily_return = (curr_nav - prev_nav + dividend) / prev_nav
                records[i].daily_return = daily_return
        
        return records
    
    @staticmethod
    def normalize_source(source: str) -> str:
        """标准化数据源名称"""
        source_map = {
            'eastmoney': 'tiantian',
            '天天基金': 'tiantian',
            'fund.eastmoney.com': 'tiantian'
        }
        return source_map.get(source.lower(), source.lower())
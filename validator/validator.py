"""
数据校验器
支持多种校验规则和交叉验证
"""
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Optional, Dict
from enum import Enum

from models.entities import NavRecord, ValidationResult, ValidationLevel, ValidationStatus
from config.settings import settings


class RuleCategory(str, Enum):
    COMPLETENESS = "completeness"
    ACCURACY = "accuracy"
    CONSISTENCY = "consistency"
    TIMELINESS = "timeliness"
    CROSS_SOURCE = "cross_source"


class DataValidator:
    """数据校验器"""
    
    def __init__(self):
        self.max_daily_return_warning = Decimal(str(settings.MAX_DAILY_RETURN_WARNING))
        self.max_daily_return_fatal = Decimal(str(settings.MAX_DAILY_RETURN_FATAL))
        self.max_missing_ratio = Decimal(str(settings.MAX_MISSING_RATIO))
        self.max_source_diff = Decimal(str(settings.MAX_SOURCE_DIFF_RATIO))
    
    async def validate(
        self,
        records: List[NavRecord],
        fund_code: str,
        cross_source_data: Optional[Dict[str, List[NavRecord]]] = None
    ) -> List[ValidationResult]:
        """
        执行完整校验
        
        Args:
            records: 待校验的净值记录
            fund_code: 基金代码
            cross_source_data: 多源数据（用于交叉验证）
        """
        results = []
        
        # 1. 完整性校验
        results.extend(await self._validate_completeness(records, fund_code))
        
        # 2. 准确性校验
        results.extend(await self._validate_accuracy(records, fund_code))
        
        # 3. 一致性校验
        results.extend(await self._validate_consistency(records, fund_code))
        
        # 4. 及时性校验
        results.extend(await self._validate_timeliness(records, fund_code))
        
        # 5. 交叉验证（如果有）
        if cross_source_data:
            results.extend(await self._validate_cross_source(records, fund_code, cross_source_data))
        
        return results
    
    async def _validate_completeness(
        self,
        records: List[NavRecord],
        fund_code: str
    ) -> List[ValidationResult]:
        """完整性校验"""
        results = []
        
        if not records:
            results.append(ValidationResult(
                validation_type=RuleCategory.COMPLETENESS.value,
                fund_code=fund_code,
                validation_level=ValidationLevel.FATAL,
                status=ValidationStatus.FAIL,
                rule_name="no_data",
                expected_value="有数据",
                actual_value="无数据",
                remarks="该基金没有任何净值数据"
            ))
            return results
        
        # 检查日期连续性
        sorted_records = sorted(records, key=lambda r: r.nav_date)
        start_date = sorted_records[0].nav_date
        end_date = sorted_records[-1].nav_date
        
        expected_days = (end_date - start_date).days + 1
        actual_days = len(records)
        missing_days = expected_days - actual_days
        missing_ratio = Decimal(missing_days) / Decimal(expected_days) if expected_days > 0 else Decimal("0")
        
        if missing_ratio > self.max_missing_ratio:
            results.append(ValidationResult(
                validation_type=RuleCategory.COMPLETENESS.value,
                fund_code=fund_code,
                validation_level=ValidationLevel.ERROR,
                status=ValidationStatus.FAIL,
                rule_name="high_missing_ratio",
                expected_value=f"缺失率 < {float(self.max_missing_ratio):.1%}",
                actual_value=f"缺失率 = {float(missing_ratio):.1%} ({missing_days}天)",
                deviation_rate=missing_ratio - self.max_missing_ratio,
                remarks=f"数据缺失{missing_days}天，缺失率{float(missing_ratio):.1%}"
            ))
        
        # 检查最新数据是否过期
        latest_date = sorted_records[-1].nav_date
        days_ago = (date.today() - latest_date).days
        
        if days_ago > 7:  # 超过7天未更新
            results.append(ValidationResult(
                validation_type=RuleCategory.TIMELINESS.value,
                fund_code=fund_code,
                nav_date=latest_date,
                validation_level=ValidationLevel.WARNING,
                status=ValidationStatus.WARNING,
                rule_name="stale_data",
                expected_value="数据在7天内",
                actual_value=f"最新数据距今{days_ago}天",
                remarks=f"数据已{days_ago}天未更新"
            ))
        
        return results
    
    async def _validate_accuracy(
        self,
        records: List[NavRecord],
        fund_code: str
    ) -> List[ValidationResult]:
        """准确性校验"""
        results = []
        
        for record in records:
            # 检查净值有效性
            if record.nav <= 0:
                results.append(ValidationResult(
                    validation_type=RuleCategory.ACCURACY.value,
                    fund_code=fund_code,
                    nav_date=record.nav_date,
                    validation_level=ValidationLevel.FATAL,
                    status=ValidationStatus.FAIL,
                    rule_name="invalid_nav",
                    expected_value="净值 > 0",
                    actual_value=f"净值 = {record.nav}",
                    remarks="净值无效"
                ))
                continue
            
            # 检查日收益率异常
            if record.daily_return is not None:
                abs_return = abs(record.daily_return)
                
                if abs_return > self.max_daily_return_fatal:
                    level = ValidationLevel.FATAL
                    status = ValidationStatus.FAIL
                elif abs_return > self.max_daily_return_warning:
                    level = ValidationLevel.WARNING
                    status = ValidationStatus.WARNING
                else:
                    continue
                
                results.append(ValidationResult(
                    validation_type=RuleCategory.ACCURACY.value,
                    fund_code=fund_code,
                    nav_date=record.nav_date,
                    validation_level=level,
                    status=status,
                    rule_name="abnormal_return",
                    expected_value=f"|收益率| < {float(self.max_daily_return_warning):.0%}",
                    actual_value=f"收益率 = {float(record.daily_return):.2%}",
                    deviation_rate=abs_return - self.max_daily_return_warning,
                    remarks="日收益率异常"
                ))
        
        return results
    
    async def _validate_consistency(
        self,
        records: List[NavRecord],
        fund_code: str
    ) -> List[ValidationResult]:
        """一致性校验"""
        results = []
        
        for i, record in enumerate(records):
            # 检查累计净值与单位净值关系
            if record.accumulated_nav and record.accumulated_nav < record.nav:
                # 检查是否为分红日
                if record.dividend is None or record.dividend == 0:
                    results.append(ValidationResult(
                        validation_type=RuleCategory.CONSISTENCY.value,
                        fund_code=fund_code,
                        nav_date=record.nav_date,
                        validation_level=ValidationLevel.WARNING,
                        status=ValidationStatus.WARNING,
                        rule_name="nav_accumulated_mismatch",
                        expected_value="累计净值 >= 单位净值",
                        actual_value=f"累计净值({record.accumulated_nav}) < 单位净值({record.nav})",
                        remarks="累计净值与单位净值关系异常"
                    ))
            
            # 检查相邻日净值计算
            if i > 0 and records[i-1].nav > 0:
                prev = records[i-1]
                dividend = record.dividend or Decimal("0")
                expected_return = (record.nav - prev.nav + dividend) / prev.nav
                
                if record.daily_return is not None:
                    diff = abs(expected_return - record.daily_return)
                    if diff > Decimal("0.001"):  # 0.1%误差
                        results.append(ValidationResult(
                            validation_type=RuleCategory.CONSISTENCY.value,
                            fund_code=fund_code,
                            nav_date=record.nav_date,
                            validation_level=ValidationLevel.INFO,
                            status=ValidationStatus.WARNING,
                            rule_name="return_calc_mismatch",
                            expected_value=f"计算收益率 = {float(expected_return):.4%}",
                            actual_value=f"记录收益率 = {float(record.daily_return):.4%}",
                            deviation_rate=diff,
                            remarks="收益率计算不一致"
                        ))
        
        return results
    
    async def _validate_timeliness(
        self,
        records: List[NavRecord],
        fund_code: str
    ) -> List[ValidationResult]:
        """及时性校验"""
        results = []
        
        if not records:
            return results
        
        sorted_records = sorted(records, key=lambda r: r.nav_date)
        latest_date = sorted_records[-1].nav_date
        
        # 工作日判断（简化：跳过周末）
        days_ago = (date.today() - latest_date).days
        
        # 如果是周一，最多3天；其他工作日最多1天
        weekday = date.today().weekday()
        max_delay = 3 if weekday == 0 else 1
        
        if days_ago > max_delay:
            results.append(ValidationResult(
                validation_type=RuleCategory.TIMELINESS.value,
                fund_code=fund_code,
                nav_date=latest_date,
                validation_level=ValidationLevel.WARNING,
                status=ValidationStatus.WARNING,
                rule_name="update_delay",
                expected_value=f"延迟 < {max_delay}天",
                actual_value=f"延迟 {days_ago}天",
                remarks="数据更新延迟"
            ))
        
        return results
    
    async def _validate_cross_source(
        self,
        records: List[NavRecord],
        fund_code: str,
        cross_source_data: Dict[str, List[NavRecord]]
    ) -> List[ValidationResult]:
        """多源交叉验证"""
        results = []
        
        # 构建主数据源的日期索引
        main_index = {r.nav_date: r for r in records}
        
        for source_name, source_records in cross_source_data.items():
            if source_name == 'tiantian':
                continue  # 跳过主数据源
            
            source_index = {r.nav_date: r for r in source_records}
            
            # 对比相同日期的数据
            for nav_date, main_record in main_index.items():
                if nav_date in source_index:
                    source_record = source_index[nav_date]
                    
                    # 比较净值
                    if main_record.nav > 0 and source_record.nav > 0:
                        diff = abs(main_record.nav - source_record.nav)
                        diff_rate = diff / main_record.nav
                        
                        if diff_rate > self.max_source_diff:
                            results.append(ValidationResult(
                                validation_type=RuleCategory.CROSS_SOURCE.value,
                                fund_code=fund_code,
                                nav_date=nav_date,
                                validation_level=ValidationLevel.WARNING,
                                status=ValidationStatus.WARNING,
                                rule_name="cross_source_diff",
                                expected_value=f"差异 < {float(self.max_source_diff):.2%}",
                                actual_value=f"差异 = {float(diff_rate):.2%}",
                                deviation_rate=diff_rate,
                                source_records=[
                                    {'source': 'tiantian', 'nav': float(main_record.nav)},
                                    {'source': source_name, 'nav': float(source_record.nav)}
                                ],
                                remarks=f"多源数据差异超过阈值"
                            ))
        
        return results


class QualityScorer:
    """质量评分器"""
    
    def calculate_score(
        self,
        validation_results: List[ValidationResult],
        total_records: int
    ) -> dict:
        """计算质量得分"""
        
        # 统计各类问题
        fatal_count = sum(1 for r in validation_results if r.validation_level == ValidationLevel.FATAL)
        error_count = sum(1 for r in validation_results if r.validation_level == ValidationLevel.ERROR)
        warning_count = sum(1 for r in validation_results if r.validation_level == ValidationLevel.WARNING)
        
        # 完整性得分
        completeness_issues = [r for r in validation_results if r.validation_type == 'completeness']
        completeness_score = max(0, 100 - len(completeness_issues) * 10)
        
        # 准确性得分
        accuracy_issues = [r for r in validation_results if r.validation_type == 'accuracy']
        accuracy_score = max(0, 100 - fatal_count * 20 - error_count * 10 - warning_count * 2)
        
        # 一致性得分
        consistency_issues = [r for r in validation_results if r.validation_type == 'consistency']
        consistency_score = max(0, 100 - len(consistency_issues) * 5)
        
        # 及时性得分
        timeliness_issues = [r for r in validation_results if r.validation_type == 'timeliness']
        timeliness_score = max(0, 100 - len(timeliness_issues) * 10)
        
        # 综合得分（加权平均）
        overall_score = (
            completeness_score * Decimal("0.3") +
            accuracy_score * Decimal("0.35") +
            consistency_score * Decimal("0.2") +
            timeliness_score * Decimal("0.15")
        )
        
        # 质量等级
        if overall_score >= 90:
            quality_grade = 'excellent'
        elif overall_score >= 70:
            quality_grade = 'good'
        elif overall_score >= 50:
            quality_grade = 'fair'
        else:
            quality_grade = 'poor'
        
        return {
            'completeness_score': Decimal(str(completeness_score)),
            'accuracy_score': Decimal(str(accuracy_score)),
            'consistency_score': Decimal(str(consistency_score)),
            'timeliness_score': Decimal(str(timeliness_score)),
            'overall_score': overall_score,
            'quality_grade': quality_grade,
            'fatal_count': fatal_count,
            'error_count': error_count,
            'warning_count': warning_count
        }
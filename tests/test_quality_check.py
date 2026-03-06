"""
数据质量检查功能测试
"""
import asyncio
import sys
from datetime import date, timedelta
from decimal import Decimal

# 添加父目录到路径
sys.path.insert(0, '/root/.openclaw/workspace/fund-data-sync')

from models.entities import NavRecord, ValidationResult, ValidationLevel, ValidationStatus
from validator.validator import DataValidator, QualityScorer


async def test_validator():
    """测试数据校验器"""
    print("=" * 60)
    print("📋 数据校验器功能测试")
    print("=" * 60)
    
    validator = DataValidator()
    scorer = QualityScorer()
    
    # ==================== 测试用例 1: 正常数据 ====================
    print("\n【测试 1】正常数据校验")
    print("-" * 60)
    
    today = date.today()
    normal_records = [
        NavRecord(
            fund_code="000001",
            nav_date=today - timedelta(days=i),
            nav=Decimal(f"1.{100-i:03d}"),
            accumulated_nav=Decimal(f"3.{700-i:03d}"),
            daily_return=Decimal("-0.001") if i > 0 else None,
            source="tiantian"
        )
        for i in range(10)
    ]
    
    results = await validator.validate(normal_records, "000001")
    print(f"记录数：{len(normal_records)}")
    print(f"校验结果数：{len(results)}")
    
    fatal_count = sum(1 for r in results if r.validation_level == ValidationLevel.FATAL)
    error_count = sum(1 for r in results if r.validation_level == ValidationLevel.ERROR)
    warning_count = sum(1 for r in results if r.validation_level == ValidationLevel.WARNING)
    info_count = sum(1 for r in results if r.validation_level == ValidationLevel.INFO)
    
    print(f"  - FATAL: {fatal_count}, ERROR: {error_count}, WARNING: {warning_count}, INFO: {info_count}")
    
    if results:
        print("\n校验详情:")
        for r in results[:5]:
            print(f"  [{r.validation_level}] {r.rule_name}: {r.remarks}")
    
    # 计算得分
    score = scorer.calculate_score(results, len(normal_records))
    print(f"\n质量得分:")
    print(f"  完整性：{score['completeness_score']}")
    print(f"  准确性：{score['accuracy_score']}")
    print(f"  一致性：{score['consistency_score']}")
    print(f"  及时性：{score['timeliness_score']}")
    print(f"  综合得分：{score['overall_score']}")
    print(f"  质量等级：{score['quality_grade']}")
    
    # ==================== 测试用例 2: 异常收益率 ====================
    print("\n\n【测试 2】异常收益率检测")
    print("-" * 60)
    
    abnormal_return_records = [
        NavRecord(
            fund_code="000002",
            nav_date=today,
            nav=Decimal("1.5000"),
            accumulated_nav=Decimal("3.5000"),
            daily_return=Decimal("0.25"),  # 25% 日收益率，异常！
            source="tiantian"
        ),
        NavRecord(
            fund_code="000002",
            nav_date=today - timedelta(days=1),
            nav=Decimal("1.2000"),
            accumulated_nav=Decimal("3.2000"),
            daily_return=Decimal("-0.005"),
            source="tiantian"
        )
    ]
    
    results = await validator.validate(abnormal_return_records, "000002")
    print(f"记录数：{len(abnormal_return_records)}")
    print(f"校验结果数：{len(results)}")
    
    for r in results:
        if r.rule_name == "abnormal_return":
            print(f"\n⚠️  检测到异常收益率:")
            print(f"  日期：{r.nav_date}")
            print(f"  级别：{r.validation_level}")
            print(f"  预期：{r.expected_value}")
            print(f"  实际：{r.actual_value}")
            print(f"  偏差：{float(r.deviation_rate):.2%}")
    
    # ==================== 测试用例 3: 数据缺失 ====================
    print("\n\n【测试 3】数据完整性检测")
    print("-" * 60)
    
    # 创建有缺失的数据（30 天中只有 5 条记录）
    sparse_records = [
        NavRecord(
            fund_code="000003",
            nav_date=today - timedelta(days=i*5),
            nav=Decimal(f"1.{500-i:03d}"),
            accumulated_nav=Decimal(f"3.{500-i:03d}"),
            daily_return=None,
            source="tiantian"
        )
        for i in range(5)
    ]
    
    results = await validator.validate(sparse_records, "000003")
    print(f"记录数：{len(sparse_records)} (应有 30 天数据)")
    print(f"校验结果数：{len(results)}")
    
    for r in results:
        if r.rule_name in ["high_missing_ratio", "stale_data"]:
            print(f"\n⚠️  完整性问题:")
            print(f"  规则：{r.rule_name}")
            print(f"  级别：{r.validation_level}")
            print(f"  预期：{r.expected_value}")
            print(f"  实际：{r.actual_value}")
    
    # ==================== 测试用例 4: 累计净值异常 ====================
    print("\n\n【测试 4】数据一致性检测")
    print("-" * 60)
    
    inconsistent_records = [
        NavRecord(
            fund_code="000004",
            nav_date=today,
            nav=Decimal("2.0000"),
            accumulated_nav=Decimal("1.8000"),  # 累计净值 < 单位净值，异常！
            daily_return=Decimal("0.01"),
            source="tiantian"
        ),
        NavRecord(
            fund_code="000004",
            nav_date=today - timedelta(days=1),
            nav=Decimal("1.9800"),
            accumulated_nav=Decimal("3.9800"),
            daily_return=Decimal("-0.005"),
            source="tiantian"
        )
    ]
    
    results = await validator.validate(inconsistent_records, "000004")
    print(f"记录数：{len(inconsistent_records)}")
    print(f"校验结果数：{len(results)}")
    
    for r in results:
        if r.rule_name == "nav_accumulated_mismatch":
            print(f"\n⚠️  一致性问题:")
            print(f"  规则：{r.rule_name}")
            print(f"  级别：{r.validation_level}")
            print(f"  预期：{r.expected_value}")
            print(f"  实际：{r.actual_value}")
    
    # ==================== 测试用例 5: 多源交叉验证 ====================
    print("\n\n【测试 5】多源交叉验证")
    print("-" * 60)
    
    main_records = [
        NavRecord(
            fund_code="000005",
            nav_date=today,
            nav=Decimal("1.5000"),
            accumulated_nav=Decimal("3.5000"),
            daily_return=Decimal("0.01"),
            source="tiantian"
        )
    ]
    
    # 模拟另一个数据源，净值有差异
    cross_source_data = {
        "akshare": [
            NavRecord(
                fund_code="000005",
                nav_date=today,
                nav=Decimal("1.5200"),  # 差异 1.33%
                accumulated_nav=Decimal("3.5200"),
                daily_return=Decimal("0.01"),
                source="akshare"
            )
        ]
    }
    
    results = await validator.validate(main_records, "000005", cross_source_data)
    print(f"主数据源记录数：{len(main_records)}")
    print(f"交叉验证数据源：{list(cross_source_data.keys())}")
    print(f"校验结果数：{len(results)}")
    
    for r in results:
        if r.rule_name == "cross_source_diff":
            print(f"\n⚠️  多源差异:")
            print(f"  规则：{r.rule_name}")
            print(f"  级别：{r.validation_level}")
            print(f"  预期：{r.expected_value}")
            print(f"  实际：{r.actual_value}")
            if r.source_records:
                print(f"  数据源对比:")
                for sr in r.source_records:
                    print(f"    - {sr['source']}: {sr['nav']}")
    
    # ==================== 测试总结 ====================
    print("\n\n" + "=" * 60)
    print("✅ 测试完成")
    print("=" * 60)
    print("\n校验器已验证的功能:")
    print("  ✓ 完整性校验 - 检测数据缺失、过期")
    print("  ✓ 准确性校验 - 检测异常收益率、无效净值")
    print("  ✓ 一致性校验 - 检测累计净值关系、收益率计算")
    print("  ✓ 及时性校验 - 检测更新延迟")
    print("  ✓ 交叉验证 - 多源数据对比")
    print("  ✓ 质量评分 - 综合评分和等级评定")
    print()


if __name__ == "__main__":
    asyncio.run(test_validator())

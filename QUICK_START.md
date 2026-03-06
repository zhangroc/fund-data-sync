# 基金数据验证和修复 - 快速开始指南

## 🎯 功能概述

本系统可以自动验证所有 26,000+ 只基金的数据质量，对不准确的基金自动删除旧数据并重新从数据源获取导入。

## ✅ 当前状态

- ✅ **核心功能已完成**
- ✅ **API 接口已就绪**
- ✅ **测试验证通过** (110022 修复成功，评分 93.5)
- ✅ **文档齐全**

## 🚀 三种使用方式

### 方式一：Shell 脚本（最简单）

```bash
cd /root/.openclaw/workspace/fund-data-sync/

# 1️⃣ 验证所有基金（查看哪些需要修复）
./repair_funds.sh validate

# 2️⃣ 修复单只基金
./repair_funds.sh repair 110022

# 3️⃣ 批量修复所有低质量基金
./repair_funds.sh repair-all

# 4️⃣ 查看修复任务状态
./repair_funds.sh status <task_id>
```

### 方式二：API 调用

```bash
# 验证所有基金
curl -X POST http://localhost:3390/api/v1/repair/validate/all \
  -H "Content-Type: application/json" \
  -d '{"min_score": 60.0}'

# 修复单只基金
curl -X POST http://localhost:3390/api/v1/repair/repair/fund/110022

# 批量修复
curl -X POST http://localhost:3390/api/v1/repair/repair/batch \
  -H "Content-Type: application/json" \
  -d '{"repair_all_poor": true, "min_score": 60, "concurrency": 5}'
```

### 方式三：Python 直接调用

```python
import asyncio
from service.repair_service import FundDataRepairService

async def main():
    service = FundDataRepairService()
    
    # 验证所有基金
    stats = await service.validate_all_funds(min_score=60.0)
    print(f"需要修复：{len(stats['need_repair'])} 只")
    
    # 修复单只基金
    result = await service.repair_fund('110022')
    print(f"修复结果：{result['status']}, 评分：{result.get('new_score')}")
    
    # 批量修复
    repair_stats = await service.repair_batch(
        stats['need_repair'], 
        concurrency=5
    )
    print(f"成功：{repair_stats['success']}, 失败：{repair_stats['failed']}")

asyncio.run(main())
```

## 📊 质量评分标准

| 等级 | 分数 | 说明 |
|------|------|------|
| **excellent** | ≥90 | 优秀，无需修复 |
| **good** | 70-89 | 良好，可选修复 |
| **fair** | 50-69 | 一般，建议修复 |
| **poor** | <50 | 较差，需要修复 |

## 🔍 校验规则

系统会检查以下问题：

1. **数据完整性** - 缺失率 > 5% 报警
2. **数据准确性** - 单日涨跌 > 10% 警告，> 20% 致命
3. **数据一致性** - 累计净值与单位净值关系
4. **数据及时性** - 超过 7 天未更新报警
5. **多源对比** - 不同数据源差异 > 0.1% 警告

## 📈 修复流程

对于每只基金：

```
1. 删除旧数据 (fund_nav, fund_nav_source, fund_quality_score)
   ↓
2. 从天天基金获取最新历史数据 (最近 365 天)
   ↓
3. 数据清洗和格式化
   ↓
4. 执行 5 大类校验规则
   ↓
5. 保存新数据并计算质量评分
   ↓
6. 更新基金状态和统计信息
```

## 🎯 推荐工作流程

### 场景 1：日常维护

```bash
# 每周执行一次验证
./repair_funds.sh validate

# 查看需要修复的基金
cat repair_results/validation_*.json | python3 -m json.tool

# 手动修复问题严重的基金
./repair_funds.sh repair <fund_code>
```

### 场景 2：全量修复

```bash
# 1. 验证所有基金
./repair_funds.sh validate

# 2. 批量修复所有低质量基金（并发 5 个）
./repair_funds.sh repair-all

# 3. 等待完成后查看结果
./repair_funds.sh status <task_id>
```

### 场景 3：紧急修复特定基金

```bash
# 直接修复单只基金
./repair_funds.sh repair 000001
```

## 📁 输出文件

所有结果保存在：
```
/root/.openclaw/workspace/fund-data-sync/repair_results/
├── validation_20260304_120000.json    # 验证结果
├── repair_task_20260304_120500.json   # 修复任务结果
└── repair_list.json                    # 需要修复的基金列表
```

## ⚙️ 配置参数

### 验证参数
- `min_score`: 最低可接受分数（默认 60）
- `concurrency`: 并发修复数量（默认 5，最大建议 10）

### API 示例
```json
{
  "min_score": 60.0,
  "repair_all_poor": true,
  "fund_codes": ["000001", "000002"],
  "concurrency": 5
}
```

## 📊 监控和日志

### 查看任务列表
```bash
curl http://localhost:3390/api/v1/tasks?page=1 | python3 -m json.tool
```

### 查看应用日志
```bash
tail -f /root/.openclaw/workspace/fund-data-sync/logs/app.log
```

### 查看基金详情
```bash
curl http://localhost:3390/api/v1/funds/110022 | python3 -m json.tool
```

## ⚠️ 注意事项

1. **并发控制**: 建议并发数 ≤ 10，避免对数据源造成压力
2. **执行时间**: 全量验证 26,000+ 基金可能需要 30-60 分钟
3. **网络稳定**: 确保网络连接稳定
4. **数据备份**: 修复会删除旧数据，重要数据请先备份
5. **分批执行**: 大量修复建议分批进行

## 🐛 常见问题

### Q: 修复失败怎么办？
```bash
# 查看错误信息
./repair_funds.sh status <task_id>

# 查看具体错误
curl http://localhost:3390/api/v1/tasks/<task_id> | python3 -m json.tool
```

### Q: 如何查看哪些基金需要修复？
```bash
# 列出低质量基金
./repair_funds.sh list

# 或查看验证结果
cat repair_results/validation_*.json | python3 -c "
import sys,json
d=json.load(sys.stdin)
for f in d['data']['need_repair_list'][:10]:
    print(f\"{f['fund_code']}: {f['score']}分 ({f['grade']})\")
"
```

### Q: 修复需要多长时间？
- 单只基金：约 2-5 秒
- 100 只基金（并发 5）：约 40-100 秒
- 全量 26,000+：约 3-5 小时（建议分批）

## 📞 技术支持

查看详细文档：`REPAIR_TOOL_README.md`

查看 API 文档：http://localhost:3390/docs

---

**最后更新**: 2026-03-04
**状态**: ✅ 生产就绪

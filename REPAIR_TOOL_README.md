# 基金数据验证和修复工具

## 📋 功能说明

本工具用于自动验证所有基金数据质量，对不准确的基金进行删除并重新导入。

### 核心功能

1. **数据验证** - 对所有基金进行质量评分
2. **问题识别** - 识别低质量、有问题的基金
3. **自动修复** - 删除问题数据，重新获取并导入
4. **批量处理** - 支持并发修复多只基金

## 🚀 快速开始

### 方法一：使用 Shell 脚本（推荐）

```bash
cd /root/.openclaw/workspace/fund-data-sync/

# 1. 验证所有基金
./repair_funds.sh validate

# 2. 修复单只基金
./repair_funds.sh repair 000001

# 3. 批量修复所有低质量基金
./repair_funds.sh repair-all

# 4. 查看修复任务状态
./repair_funds.sh status <task_id>

# 5. 列出低质量基金
./repair_funds.sh list
```

### 方法二：使用 API

```bash
# 1. 验证所有基金
curl -X POST http://localhost:3390/api/v1/repair/validate/all \
  -H "Content-Type: application/json" \
  -d '{"min_score": 60.0}'

# 2. 修复单只基金
curl -X POST http://localhost:3390/api/v1/repair/repair/fund/000001

# 3. 批量修复
curl -X POST http://localhost:3390/api/v1/repair/repair/batch \
  -H "Content-Type: application/json" \
  -d '{"repair_all_poor": true, "min_score": 60.0, "concurrency": 5}'

# 4. 查看任务状态
curl http://localhost:3390/api/v1/repair/repair/status/<task_id>

# 5. 获取低质量基金列表
curl "http://localhost:3390/api/v1/repair/quality/low-score-funds?min_score=60&limit=50"
```

### 方法三：使用 Python 脚本

```bash
cd /root/.openclaw/workspace/fund-data-sync/

# 验证所有基金
.venv/bin/python service/repair_service.py --validate --output validation_result.json

# 修复单只基金
.venv/bin/python service/repair_service.py --repair 000001

# 修复所有低质量基金
.venv/bin/python service/repair_service.py --repair-all-poor --concurrency 5 --output repair_result.json
```

## 📊 质量评分标准

基金数据质量评分基于以下 4 个维度：

| 维度 | 权重 | 说明 |
|------|------|------|
| **完整性** | 30% | 数据是否完整，缺失率是否过高 |
| **准确性** | 35% | 净值、收益率是否准确，有无异常值 |
| **一致性** | 20% | 累计净值与单位净值关系是否正确 |
| **及时性** | 15% | 数据是否及时更新 |

### 质量等级

- **excellent** (优秀): ≥90 分
- **good** (良好): 70-89 分
- **fair** (一般): 50-69 分
- **poor** (较差): <50 分

### 需要修复的情况

以下情况的基金会被标记为需要修复：

1. 综合评分 < 60 分（可配置）
2. 存在 FATAL 级别错误
3. 存在多个 ERROR 级别错误
4. 数据缺失率 > 40%
5. 净值收益率异常（单日涨跌 > 20%）

## 🔧 修复流程

对于每只需要修复的基金：

1. **删除旧数据**
   - 删除 `fund_nav` 表中的净值记录
   - 删除 `fund_nav_source` 表中的源数据
   - 删除 `fund_quality_score` 表中的质量评分

2. **重新获取数据**
   - 从数据源（天天基金）获取最近 365 天的历史净值
   - 批量获取，支持并发

3. **数据清洗**
   - 清洗异常值
   - 格式化数据

4. **数据校验**
   - 执行 5 大类校验规则
   - 确保数据质量

5. **保存数据**
   - 插入新的净值记录
   - 更新基金统计信息
   - 计算并保存新的质量评分

## 📈 监控和日志

### 查看修复进度

```bash
# 查看任务列表
curl http://localhost:3390/api/v1/tasks?page=1&page_size=10 | python3 -m json.tool

# 查看特定任务详情
curl http://localhost:3390/api/v1/tasks/<task_id> | python3 -m json.tool
```

### 结果文件

所有验证和修复结果保存在：
```
/root/.openclaw/workspace/fund-data-sync/repair_results/
├── validation_20260304_120000.json    # 验证结果
├── repair_task_20260304_120500.json   # 修复任务结果
└── repair_list.json                    # 需要修复的基金列表
```

## ⚙️ 配置参数

### 验证参数

- `min_score`: 最低可接受分数（默认 60）
- `concurrency`: 并发修复数量（默认 5）

### API 参数

```json
{
  "min_score": 60.0,        // 最低分数
  "repair_all_poor": true,  // 是否修复所有低质量基金
  "fund_codes": ["000001"], // 指定修复的基金代码列表
  "concurrency": 5          // 并发数
}
```

## 📝 使用示例

### 示例 1：完整修复流程

```bash
# 1. 先验证所有基金
./repair_funds.sh validate

# 2. 查看需要修复的基金列表
cat repair_results/validation_*.json | python3 -c "import sys,json; d=json.load(sys.stdin); print('\n'.join([f['fund_code'] for f in d['data']['need_repair_list']]))"

# 3. 批量修复
./repair_funds.sh repair-all

# 4. 等待修复完成后查看结果
./repair_funds.sh status <task_id>
```

### 示例 2：修复特定基金

```bash
# 修复单只基金
./repair_funds.sh repair 000001

# 修复多只基金（使用 API）
curl -X POST http://localhost:3390/api/v1/repair/repair/batch \
  -H "Content-Type: application/json" \
  -d '{"fund_codes": ["000001", "000002", "110022"], "concurrency": 3}'
```

### 示例 3：仅验证不修复

```bash
# 验证并保存结果
./repair_funds.sh validate

# 查看质量分布
cat repair_results/validation_*.json | python3 -c "
import sys,json
d=json.load(sys.stdin)
print(f\"总计：{d['data']['total_funds']}\")
print(f\"优秀：{d['data']['excellent']}\")
print(f\"良好：{d['data']['good']}\")
print(f\"一般：{d['data']['fair']}\")
print(f\"较差：{d['data']['poor']}\")
print(f\"需要修复：{d['data']['need_repair_count']}\")
"
```

## ⚠️ 注意事项

1. **并发控制**: 建议并发数不要超过 10，避免对数据源造成过大压力
2. **执行时间**: 全量验证可能需要较长时间（26,000+ 只基金）
3. **数据备份**: 修复操作会删除旧数据，建议先备份重要数据
4. **网络稳定**: 确保网络连接稳定，避免数据获取失败
5. **监控日志**: 修复过程中注意查看应用日志

## 🐛 故障排查

### 问题 1：修复失败

查看任务错误信息：
```bash
curl http://localhost:3390/api/v1/repair/repair/status/<task_id> | python3 -m json.tool
```

### 问题 2：验证时间过长

可以分批验证：
```python
# 修改 service/repair_service.py 中的 validate_all_funds 方法
# 添加分页或分批处理逻辑
```

### 问题 3：数据获取失败

检查数据源连接：
```bash
curl -I http://api.fund.eastmoney.com/f10/lsjz?fundcode=000001
```

## 📞 支持

如有问题，请查看应用日志：
```bash
# 查看应用日志
tail -f /root/.openclaw/workspace/fund-data-sync/logs/app.log
```

或查看任务执行记录：
```bash
curl http://localhost:3390/api/v1/tasks?page=1 | python3 -m json.tool
```

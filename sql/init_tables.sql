-- ============================================================
-- Fund Data Sync - 数据库表结构
-- 执行前请确保已备份数据库
-- ============================================================

-- 1. 多源净值原始数据表
CREATE TABLE IF NOT EXISTS fund_nav_source (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    fund_code VARCHAR(10) NOT NULL COMMENT '基金代码',
    nav_date DATE NOT NULL COMMENT '净值日期',
    source VARCHAR(20) NOT NULL COMMENT '数据来源: tiantian/akshare/yingmi',
    nav DECIMAL(10,4) NOT NULL COMMENT '单位净值',
    accumulated_nav DECIMAL(12,4) COMMENT '累计净值',
    daily_return DECIMAL(8,6) COMMENT '日收益率',
    dividend DECIMAL(10,4) DEFAULT 0 COMMENT '分红',
    split_ratio DECIMAL(10,6) DEFAULT 1 COMMENT '拆分比例',
    fetch_time DATETIME NOT NULL COMMENT '采集时间',
    raw_data JSON COMMENT '原始数据',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    
    UNIQUE KEY uk_fund_date_source (fund_code, nav_date, source),
    KEY idx_fund_date (fund_code, nav_date),
    KEY idx_fetch_time (fetch_time),
    KEY idx_source (source)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='多源净值原始数据';

-- 2. 数据校验日志表
CREATE TABLE IF NOT EXISTS data_validation_log (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    validation_type VARCHAR(30) NOT NULL COMMENT '校验类型',
    fund_code VARCHAR(10) NOT NULL COMMENT '基金代码',
    nav_date DATE COMMENT '净值日期',
    validation_level ENUM('fatal', 'error', 'warning', 'info') NOT NULL COMMENT '校验级别',
    status ENUM('pass', 'fail', 'warning') NOT NULL COMMENT '校验状态',
    rule_name VARCHAR(50) COMMENT '规则名称',
    expected_value VARCHAR(100) COMMENT '期望值',
    actual_value VARCHAR(100) COMMENT '实际值',
    deviation_rate DECIMAL(8,6) COMMENT '偏差率',
    source_records JSON COMMENT '涉及的源数据',
    resolved TINYINT(1) DEFAULT 0 COMMENT '是否已处理',
    resolved_at DATETIME COMMENT '处理时间',
    resolved_by VARCHAR(50) COMMENT '处理人',
    remarks TEXT COMMENT '备注',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    
    KEY idx_validation_type (validation_type),
    KEY idx_fund_date (fund_code, nav_date),
    KEY idx_status (status),
    KEY idx_level (validation_level),
    KEY idx_resolved (resolved),
    KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据校验日志';

-- 3. 基金数据质量评分表
CREATE TABLE IF NOT EXISTS fund_quality_score (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    fund_code VARCHAR(10) NOT NULL COMMENT '基金代码',
    score_date DATE NOT NULL COMMENT '评分日期',
    
    -- 完整性
    completeness_score DECIMAL(5,2) COMMENT '完整性得分(0-100)',
    missing_days INT DEFAULT 0 COMMENT '缺失天数',
    total_expected_days INT DEFAULT 0 COMMENT '预期总天数',
    
    -- 准确性
    accuracy_score DECIMAL(5,2) COMMENT '准确性得分(0-100)',
    anomaly_count INT DEFAULT 0 COMMENT '异常数据点数',
    cross_validation_pass_rate DECIMAL(5,2) COMMENT '交叉验证通过率',
    
    -- 一致性
    consistency_score DECIMAL(5,2) COMMENT '一致性得分(0-100)',
    nav_accumulated_mismatch INT DEFAULT 0 COMMENT '净值累计净值不匹配数',
    
    -- 及时性
    timeliness_score DECIMAL(5,2) COMMENT '及时性得分(0-100)',
    latest_nav_date DATE COMMENT '最新净值日期',
    update_lag_days INT DEFAULT 0 COMMENT '更新延迟天数',
    
    -- 综合
    overall_score DECIMAL(5,2) COMMENT '综合得分(0-100)',
    quality_grade ENUM('excellent', 'good', 'fair', 'poor') COMMENT '质量等级',
    
    details JSON COMMENT '详细评分明细',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    
    UNIQUE KEY uk_fund_date (fund_code, score_date),
    KEY idx_score_date (score_date),
    KEY idx_quality_grade (quality_grade),
    KEY idx_overall_score (overall_score)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='基金数据质量评分';

-- 4. 数据同步任务表
CREATE TABLE IF NOT EXISTS data_sync_task (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    task_type VARCHAR(30) NOT NULL COMMENT '任务类型: daily_update/backfill/quality_check/cross_validate',
    task_name VARCHAR(100) NOT NULL COMMENT '任务名称',
    batch_id VARCHAR(50) COMMENT '批次ID',
    
    -- 任务范围
    fund_codes TEXT COMMENT '基金代码列表(JSON)',
    date_start DATE COMMENT '开始日期',
    date_end DATE COMMENT '结束日期',
    source VARCHAR(20) COMMENT '指定数据源',
    
    -- 执行状态
    status ENUM('pending', 'running', 'success', 'failed', 'partial', 'cancelled') DEFAULT 'pending' COMMENT '状态',
    priority INT DEFAULT 5 COMMENT '优先级(1-10)',
    
    -- 进度统计
    total_count INT DEFAULT 0 COMMENT '总数',
    success_count INT DEFAULT 0 COMMENT '成功数',
    failed_count INT DEFAULT 0 COMMENT '失败数',
    skipped_count INT DEFAULT 0 COMMENT '跳过数',
    
    -- 执行信息
    scheduled_at DATETIME COMMENT '计划执行时间',
    started_at DATETIME COMMENT '实际开始时间',
    completed_at DATETIME COMMENT '完成时间',
    duration_seconds INT COMMENT '执行时长(秒)',
    
    -- 错误信息
    error_message TEXT COMMENT '错误信息',
    error_detail TEXT COMMENT '错误详情',
    retry_count INT DEFAULT 0 COMMENT '重试次数',
    max_retry INT DEFAULT 3 COMMENT '最大重试次数',
    
    -- 结果统计
    records_inserted INT DEFAULT 0 COMMENT '插入记录数',
    records_updated INT DEFAULT 0 COMMENT '更新记录数',
    records_failed INT DEFAULT 0 COMMENT '失败记录数',
    validation_errors INT DEFAULT 0 COMMENT '校验错误数',
    
    -- 审计
    created_by VARCHAR(50) DEFAULT 'system' COMMENT '创建人',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    
    KEY idx_task_type (task_type),
    KEY idx_status (status),
    KEY idx_batch_id (batch_id),
    KEY idx_scheduled (scheduled_at),
    KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据同步任务';

-- 5. 数据源状态表
CREATE TABLE IF NOT EXISTS data_source_status (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    source_name VARCHAR(20) NOT NULL COMMENT '数据源名称',
    check_time DATETIME NOT NULL COMMENT '检查时间',
    is_available TINYINT(1) DEFAULT 1 COMMENT '是否可用',
    response_time_ms INT COMMENT '响应时间(毫秒)',
    success_rate DECIMAL(5,2) COMMENT '成功率',
    error_message TEXT COMMENT '错误信息',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    
    KEY idx_source_time (source_name, check_time),
    KEY idx_check_time (check_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据源状态';

-- 6. 系统配置表
CREATE TABLE IF NOT EXISTS system_config (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
    config_key VARCHAR(50) NOT NULL COMMENT '配置键',
    config_value TEXT COMMENT '配置值',
    config_type VARCHAR(20) DEFAULT 'string' COMMENT '配置类型: string/int/float/bool/json',
    description VARCHAR(255) COMMENT '配置说明',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    
    UNIQUE KEY uk_config_key (config_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统配置';

-- ============================================================
-- 初始化系统配置
-- ============================================================
INSERT INTO system_config (config_key, config_value, config_type, description) VALUES
('daily_update_enabled', 'true', 'bool', '是否启用每日自动更新'),
('daily_update_time', '18:00', 'string', '每日更新时间'),
('backfill_enabled', 'true', 'bool', '是否启用历史回补'),
('backfill_time', '02:00', 'string', '历史回补时间'),
('quality_check_enabled', 'true', 'bool', '是否启用质量检查'),
('max_retry_count', '3', 'int', '最大重试次数'),
('alert_qq_enabled', 'true', 'bool', '是否启用QQ告警'),
('alert_threshold_fatal', '1', 'int', '致命告警阈值'),
('alert_threshold_error', '5', 'int', '错误告警阈值')
ON DUPLICATE KEY UPDATE updated_at = NOW();

-- ============================================================
-- 创建视图
-- ============================================================

-- 数据质量概览视图
CREATE OR REPLACE VIEW v_data_quality_overview AS
SELECT 
    f.fund_code,
    f.fund_name,
    f.fund_type,
    f.nav_record_count,
    f.nav_start_date,
    f.nav_end_date,
    f.data_quality,
    COALESCE(qs.overall_score, 0) as quality_score,
    COALESCE(qs.quality_grade, 'unknown') as quality_grade,
    COALESCE(qs.completeness_score, 0) as completeness_score,
    COALESCE(qs.accuracy_score, 0) as accuracy_score,
    COALESCE(qs.timeliness_score, 0) as timeliness_score,
    f.last_nav_update,
    DATEDIFF(CURDATE(), f.nav_end_date) as update_lag_days
FROM fund f
LEFT JOIN fund_quality_score qs ON f.fund_code = qs.fund_code 
    AND qs.score_date = CURDATE();

-- 同步任务统计视图
CREATE OR REPLACE VIEW v_sync_task_stats AS
SELECT 
    DATE(created_at) as task_date,
    task_type,
    COUNT(*) as total_tasks,
    SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success_count,
    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed_count,
    SUM(CASE WHEN status = 'partial' THEN 1 ELSE 0 END) as partial_count,
    SUM(records_inserted) as total_inserted,
    SUM(records_updated) as total_updated,
    AVG(duration_seconds) as avg_duration
FROM data_sync_task
GROUP BY DATE(created_at), task_type
ORDER BY task_date DESC;
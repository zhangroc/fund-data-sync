// API 基础地址 - 通过 Nginx 代理
const API_BASE = '/datasync/api/v1';

// 格式化数字
function formatNumber(num) {
    if (num === null || num === undefined) return '-';
    if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
    if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
    return num.toLocaleString();
}

// 格式化时间
function formatTime(dateStr) {
    if (!dateStr) return '-';
    const date = new Date(dateStr);
    const now = new Date();
    const diff = now - date;
    
    if (diff < 60000) return '刚刚';
    if (diff < 3600000) return Math.floor(diff / 60000) + '分钟前';
    if (diff < 86400000) return Math.floor(diff / 3600000) + '小时前';
    return date.toLocaleDateString();
}

// 格式化持续时间
function formatDuration(seconds) {
    if (!seconds) return '-';
    if (seconds < 60) return seconds + '秒';
    if (seconds < 3600) return Math.floor(seconds / 60) + '分' + (seconds % 60) + '秒';
    return Math.floor(seconds / 3600) + '小时' + Math.floor((seconds % 3600) / 60) + '分';
}

// 状态图标
const STATUS_ICONS = {
    success: '✅',
    failed: '❌',
    running: '⏳',
    partial: '⚠️',
    pending: '⏸️'
};

const LEVEL_ICONS = {
    fatal: '🔴',
    error: '🟠',
    warning: '🟡',
    info: '🔵'
};

// 刷新仪表盘
async function refreshDashboard() {
    await Promise.all([
        loadDashboardStats(),
        loadRecentAlerts(),
        loadSourceStatus(),
        loadRecentTasks(),
        loadTaskStats()
    ]);
}

// 加载仪表盘统计
async function loadDashboardStats() {
    try {
        const response = await fetch(`${API_BASE}/dashboard`);
        const result = await response.json();
        
        if (result.success && result.data) {
            const data = result.data;
            
            // 更新统计卡片
            document.getElementById('total-funds').textContent = formatNumber(data.total_funds);
            document.getElementById('total-nav').textContent = formatNumber(data.total_nav_records);
            document.getElementById('excellent-count').textContent = formatNumber(data.excellent_count);
            document.getElementById('today-updated').textContent = formatNumber(data.today_updated);
            
            // 更新质量分布条
            const total = data.total_funds || 1;
            const excellentPct = (data.excellent_count / total * 100).toFixed(1);
            const goodPct = (data.good_count / total * 100).toFixed(1);
            const fairPct = (data.fair_count / total * 100).toFixed(1);
            const poorPct = (data.poor_count / total * 100).toFixed(1);
            
            document.getElementById('excellent-bar').style.width = excellentPct + '%';
            document.getElementById('excellent-pct').textContent = excellentPct + '%';
            
            document.getElementById('good-bar').style.width = goodPct + '%';
            document.getElementById('good-pct').textContent = goodPct + '%';
            
            document.getElementById('fair-bar').style.width = fairPct + '%';
            document.getElementById('fair-pct').textContent = fairPct + '%';
            
            document.getElementById('poor-bar').style.width = poorPct + '%';
            document.getElementById('poor-pct').textContent = poorPct + '%';
        }
    } catch (error) {
        console.error('加载统计数据失败:', error);
    }
}

// 加载最近告警
async function loadRecentAlerts() {
    try {
        const response = await fetch(`${API_BASE}/alerts?page_size=5`);
        const result = await response.json();
        
        const container = document.getElementById('alert-list');
        
        if (result.success && result.data && result.data.items.length > 0) {
            container.innerHTML = result.data.items.map(alert => `
                <div class="alert-item" onclick="window.location.href='/alerts'">
                    <span class="level">${LEVEL_ICONS[alert.validation_level] || '⚪'}</span>
                    <div class="content">
                        <div class="fund-code">${alert.fund_code} - ${alert.fund_name || ''}</div>
                        <div class="message">${alert.rule_name}</div>
                    </div>
                    <span class="time">${formatTime(alert.created_at)}</span>
                </div>
            `).join('');
        } else {
            container.innerHTML = '<div class="empty">暂无告警</div>';
        }
    } catch (error) {
        console.error('加载告警失败:', error);
        document.getElementById('alert-list').innerHTML = '<div class="empty">加载失败</div>';
    }
}

// 加载数据源状态
async function loadSourceStatus() {
    try {
        const response = await fetch(`${API_BASE}/sources/status`);
        const result = await response.json();
        
        const container = document.getElementById('source-list');
        
        if (result.success && result.data) {
            container.innerHTML = result.data.map(source => `
                <div class="source-item">
                    <span class="status ${source.is_available ? 'online' : 'offline'}"></span>
                    <span class="name">${source.source_name}</span>
                    <span class="meta">
                        ${source.response_time_ms ? source.response_time_ms + 'ms' : ''}
                        ${source.success_rate ? '· ' + source.success_rate + '%' : ''}
                    </span>
                </div>
            `).join('');
        }
    } catch (error) {
        console.error('加载数据源状态失败:', error);
        document.getElementById('source-list').innerHTML = '<div class="empty">加载失败</div>';
    }
}

// 加载最近任务
async function loadRecentTasks() {
    try {
        const response = await fetch(`${API_BASE}/tasks?page_size=10`);
        const result = await response.json();
        
        const tbody = document.getElementById('recent-tasks');
        
        if (result.success && result.data && result.data.items.length > 0) {
            tbody.innerHTML = result.data.items.map(task => `
                <tr>
                    <td>#${task.id}</td>
                    <td>${task.task_type}</td>
                    <td>${task.task_name}</td>
                    <td><span class="status-badge ${task.status}">${task.status}</span></td>
                    <td>
                        <div style="display: flex; align-items: center; gap: 8px;">
                            <div class="progress-bar" style="width: 80px;">
                                <div class="fill" style="width: ${task.progress_percent}%"></div>
                            </div>
                            <span>${task.progress_percent}%</span>
                        </div>
                    </td>
                    <td>${task.records_inserted}/${task.records_updated}</td>
                    <td>${formatDuration(task.duration_seconds)}</td>
                    <td>${formatTime(task.created_at)}</td>
                </tr>
            `).join('');
        } else {
            tbody.innerHTML = '<tr><td colspan="8" class="empty">暂无任务</td></tr>';
        }
    } catch (error) {
        console.error('加载任务失败:', error);
        document.getElementById('recent-tasks').innerHTML = '<tr><td colspan="8" class="empty">加载失败</td></tr>';
    }
}

// 加载任务统计
async function loadTaskStats() {
    try {
        const response = await fetch(`${API_BASE}/tasks?page_size=100`);
        const result = await response.json();
        
        if (result.success && result.data) {
            const tasks = result.data.items;
            const today = new Date().toDateString();
            
            const todayTasks = tasks.filter(t => new Date(t.created_at).toDateString() === today);
            
            document.getElementById('running-count').textContent = 
                tasks.filter(t => t.status === 'running').length;
            document.getElementById('success-count').textContent = 
                todayTasks.filter(t => t.status === 'success').length;
            document.getElementById('partial-count').textContent = 
                todayTasks.filter(t => t.status === 'partial').length;
            document.getElementById('failed-count').textContent = 
                todayTasks.filter(t => t.status === 'failed').length;
        }
    } catch (error) {
        console.error('加载任务统计失败:', error);
    }
}

// 显示创建任务弹窗
function showCreateTaskModal() {
    document.getElementById('create-task-modal').classList.add('show');
}

// 关闭弹窗
function closeModal() {
    document.getElementById('create-task-modal').classList.remove('show');
}

// 创建任务表单提交
document.getElementById('create-task-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const form = e.target;
    const formData = new FormData(form);
    
    const data = {
        task_type: formData.get('task_type'),
        task_name: formData.get('task_name'),
        fund_codes: formData.get('fund_codes') ? formData.get('fund_codes').split(',').map(s => s.trim()) : null
    };
    
    try {
        const response = await fetch(`${API_BASE}/tasks`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(data)
        });
        
        const result = await response.json();
        
        if (result.success) {
            alert('任务创建成功！');
            closeModal();
            form.reset();
            refreshDashboard();
        } else {
            alert('创建失败: ' + result.message);
        }
    } catch (error) {
        console.error('创建任务失败:', error);
        alert('创建失败: ' + error.message);
    }
});

// 页面加载完成后初始化
document.addEventListener('DOMContentLoaded', () => {
    refreshDashboard();
    
    // 自动刷新
    setInterval(refreshDashboard, 30000);
});
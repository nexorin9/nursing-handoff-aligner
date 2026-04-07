/**
 * 护理交班语义对齐异常检测系统 - 前端交互逻辑
 */

const API_BASE = '';

// 状态管理
const state = {
  reports: [],
  loading: false,
  currentReport: null,
};

// DOM 元素
const elements = {
  reportList: document.getElementById('report-list'),
  statsCards: document.getElementById('stats-cards'),
  analyzeBtn: document.getElementById('analyze-btn'),
  wardSelect: document.getElementById('ward-select'),
  refreshBtn: document.getElementById('refresh-btn'),
  modal: document.getElementById('report-modal'),
  modalTitle: document.getElementById('modal-title'),
  modalContent: document.getElementById('modal-content'),
};

/**
 * API 请求封装
 */
async function apiRequest(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  const config = {
    headers: {
      'Content-Type': 'application/json',
    },
    ...options,
  };

  if (options.body && typeof options.body === 'object') {
    config.body = JSON.stringify(options.body);
  }

  const response = await fetch(url, config);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || '请求失败');
  }

  return data;
}

/**
 * 加载报告列表
 */
async function loadReports() {
  if (elements.reportList) {
    elements.reportList.innerHTML = '<div class="loading"><div class="spinner"></div>加载中...</div>';
  }

  try {
    const data = await apiRequest('/api/reports');
    state.reports = data.reports || [];
    renderReportList();
    updateStats();
  } catch (err) {
    console.error('加载报告失败:', err);
    if (elements.reportList) {
      elements.reportList.innerHTML = `<div class="empty-state">
        <div class="empty-state-icon">⚠️</div>
        <p>加载报告失败: ${err.message}</p>
        <button class="btn btn-primary" onclick="loadReports()">重试</button>
      </div>`;
    }
  }
}

/**
 * 渲染报告列表
 */
function renderReportList() {
  if (!elements.reportList) return;

  if (state.reports.length === 0) {
    elements.reportList.innerHTML = `<div class="empty-state">
      <div class="empty-state-icon">📋</div>
      <p>暂无报告</p>
      <p>点击上方「执行分析」按钮生成第一份报告</p>
    </div>`;
    return;
  }

  const html = state.reports.map((report) => {
    const sizeKB = (report.size / 1024).toFixed(1);
    const modified = new Date(report.modified).toLocaleString('zh-CN');
    const typeBadge = report.type === 'html'
      ? '<span class="badge badge-primary">HTML</span>'
      : '<span class="badge badge-success">JSON</span>';

    return `
      <li class="report-item">
        <div class="report-info">
          <div class="report-name">${escapeHtml(report.name)} ${typeBadge}</div>
          <div class="report-meta">${sizeKB} KB · ${modified}</div>
        </div>
        <div class="report-actions">
          ${report.type === 'html' ? `
            <button class="btn btn-secondary" onclick="previewReport('${escapeHtml(report.name)}')">预览</button>
            <a class="btn btn-primary" href="/report/${encodeURIComponent(report.name)}" download>下载</a>
          ` : `
            <button class="btn btn-secondary" onclick="viewJson('${escapeHtml(report.name)}')">查看</button>
          `}
          <button class="btn btn-danger" onclick="deleteReport('${escapeHtml(report.name)}')">删除</button>
        </div>
      </li>
    `;
  }).join('');

  elements.reportList.innerHTML = `<ul class="report-list">${html}</ul>`;
}

/**
 * 更新统计卡片
 */
function updateStats() {
  if (!elements.statsCards) return;

  const totalReports = state.reports.length;
  const htmlReports = state.reports.filter(r => r.type === 'html').length;
  const jsonReports = state.reports.filter(r => r.type === 'json').length;
  const latestReport = state.reports.length > 0
    ? new Date(state.reports[0].modified).toLocaleDateString('zh-CN')
    : '无';

  elements.statsCards.innerHTML = `
    <div class="stat-card">
      <div class="stat-value">${totalReports}</div>
      <div class="stat-label">报告总数</div>
    </div>
    <div class="stat-card">
      <div class="stat-value success">${htmlReports}</div>
      <div class="stat-label">HTML 报告</div>
    </div>
    <div class="stat-card">
      <div class="stat-value warning">${jsonReports}</div>
      <div class="stat-label">JSON 数据</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">${latestReport}</div>
      <div class="stat-label">最新报告</div>
    </div>
  `;
}

/**
 * 执行分析
 */
async function runAnalyze() {
  if (elements.analyzeBtn) {
    elements.analyzeBtn.disabled = true;
    elements.analyzeBtn.innerHTML = '<div class="spinner"></div>分析中...';
  }

  try {
    const ward = elements.wardSelect?.value || 'ALL';
    await apiRequest('/api/analyze', {
      method: 'POST',
      body: { ward },
    });

    await loadReports();
    showToast('分析完成！', 'success');
  } catch (err) {
    console.error('分析失败:', err);
    showToast(`分析失败: ${err.message}`, 'error');
  } finally {
    if (elements.analyzeBtn) {
      elements.analyzeBtn.disabled = false;
      elements.analyzeBtn.textContent = '执行分析';
    }
  }
}

/**
 * 预览报告
 */
async function previewReport(reportName) {
  try {
    const content = await apiRequest(`/report/${encodeURIComponent(reportName)}`);
    showModal('报告预览', content);
  } catch (err) {
    showToast(`预览失败: ${err.message}`, 'error');
  }
}

/**
 * 查看 JSON
 */
async function viewJson(reportName) {
  try {
    const content = await apiRequest(`/report/${encodeURIComponent(reportName)}`);
    const formatted = JSON.stringify(JSON.parse(content), null, 2);
    showModal('JSON 数据', `<pre style="max-height: 60vh; overflow: auto;">${escapeHtml(formatted)}</pre>`);
  } catch (err) {
    showToast(`查看失败: ${err.message}`, 'error');
  }
}

/**
 * 删除报告
 */
async function deleteReport(reportName) {
  if (!confirm(`确定要删除报告「${reportName}」吗？`)) {
    return;
  }

  try {
    // 通过服务端删除（如果实现了的话）或者前端移除
    showToast('删除功能需要服务器支持', 'warning');
  } catch (err) {
    showToast(`删除失败: ${err.message}`, 'error');
  }
}

/**
 * 显示模态框
 */
function showModal(title, content) {
  if (!elements.modal) return;

  elements.modalTitle.textContent = title;
  elements.modalContent.innerHTML = content;
  elements.modal.classList.add('active');
}

/**
 * 关闭模态框
 */
function closeModal() {
  if (!elements.modal) return;
  elements.modal.classList.remove('active');
}

/**
 * 显示提示消息
 */
function showToast(message, type = 'info') {
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.style.cssText = `
    position: fixed;
    bottom: 20px;
    right: 20px;
    padding: 12px 20px;
    border-radius: 6px;
    color: white;
    font-size: 0.875rem;
    z-index: 2000;
    animation: slideIn 0.3s ease;
  `;

  const colors = {
    success: '#388e3c',
    error: '#d32f2f',
    warning: '#f57c00',
    info: '#1976d2',
  };
  toast.style.background = colors[type] || colors.info;
  toast.textContent = message;

  document.body.appendChild(toast);

  setTimeout(() => {
    toast.style.animation = 'slideOut 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

/**
 * HTML 转义
 */
function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

/**
 * 初始化
 */
function init() {
  // 绑定事件
  if (elements.analyzeBtn) {
    elements.analyzeBtn.addEventListener('click', runAnalyze);
  }

  if (elements.refreshBtn) {
    elements.refreshBtn.addEventListener('click', loadReports);
  }

  // 模态框关闭
  const modalClose = document.querySelector('.modal-close');
  if (modalClose) {
    modalClose.addEventListener('click', closeModal);
  }

  // 点击遮罩关闭
  if (elements.modal) {
    elements.modal.addEventListener('click', (e) => {
      if (e.target === elements.modal) {
        closeModal();
      }
    });
  }

  // 加载报告列表
  loadReports();
}

// 页面加载完成后初始化
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}

// 添加动画样式
const style = document.createElement('style');
style.textContent = `
  @keyframes slideIn {
    from { transform: translateX(100%); opacity: 0; }
    to { transform: translateX(0); opacity: 1; }
  }
  @keyframes slideOut {
    from { transform: translateX(0); opacity: 1; }
    to { transform: translateX(100%); opacity: 0; }
  }
  .toast {
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
  }
`;
document.head.appendChild(style);

// 导出给全局使用
window.loadReports = loadReports;
window.previewReport = previewReport;
window.viewJson = viewJson;
window.deleteReport = deleteReport;
window.runAnalyze = runAnalyze;
window.showToast = showToast;

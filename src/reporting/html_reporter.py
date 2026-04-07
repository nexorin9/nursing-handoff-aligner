"""HTML 报告生成器

生成可视化 HTML 报告，包含：
- 摘要统计（各病区缺口数、缺口类型分布）
- 患者明细列表（可筛选/排序）
- 时间线可视化
"""
import os
from pathlib import Path
from typing import Any, Optional


class HTMLReporter:
    """HTML 报告生成器

    Attributes:
        output_dir: 报告输出目录
        template_path: 模板文件路径
    """

    def __init__(self, output_dir: str = "data/output"):
        """初始化 HTMLReporter

        Args:
            output_dir: 报告输出目录
        """
        self.output_dir = output_dir
        self.template_dir = Path(__file__).parent.parent.parent / "templates"
        self._ensure_output_dir()

    def _ensure_output_dir(self):
        """确保输出目录存在"""
        os.makedirs(self.output_dir, exist_ok=True)

    def _load_template(self) -> str:
        """加载 HTML 模板

        Returns:
            HTML 模板字符串
        """
        template_path = self.template_dir / "report_template.html"
        if template_path.exists():
            with open(template_path, "r", encoding="utf-8") as f:
                return f.read()

        # 如果模板不存在，返回默认模板
        return self._get_default_template()

    def _get_default_template(self) -> str:
        """获取默认 HTML 模板

        Returns:
            默认 HTML 模板字符串
        """
        return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>护理交班语义对齐异常检测报告</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Microsoft YaHei", sans-serif; line-height: 1.6; color: #333; background: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; padding: 20px; }
        h1 { color: #2c3e50; margin-bottom: 20px; font-size: 24px; }
        h2 { color: #34495e; margin: 20px 0 10px; font-size: 18px; border-bottom: 2px solid #3498db; padding-bottom: 5px; }
        .summary { background: white; border-radius: 8px; padding: 20px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-top: 15px; }
        .stat-card { background: #f8f9fa; padding: 15px; border-radius: 6px; text-align: center; }
        .stat-value { font-size: 28px; font-weight: bold; color: #2c3e50; }
        .stat-label { color: #7f8c8d; font-size: 14px; margin-top: 5px; }
        .stat-card.critical .stat-value { color: #e74c3c; }
        .stat-card.warning .stat-value { color: #f39c12; }
        .stat-card.info .stat-value { color: #3498db; }
        .filter-bar { background: white; border-radius: 8px; padding: 15px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); display: flex; gap: 10px; flex-wrap: wrap; }
        .filter-bar select, .filter-bar input { padding: 8px 12px; border: 1px solid #ddd; border-radius: 4px; font-size: 14px; }
        .filter-bar select { min-width: 150px; }
        .gap-list { background: white; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .gap-item { padding: 15px 20px; border-bottom: 1px solid #eee; }
        .gap-item:last-child { border-bottom: none; }
        .gap-item:hover { background: #f8f9fa; }
        .gap-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
        .gap-title { font-weight: 600; color: #2c3e50; }
        .gap-badges { display: flex; gap: 8px; }
        .badge { padding: 3px 10px; border-radius: 12px; font-size: 12px; font-weight: 500; }
        .badge-critical { background: #fdeaea; color: #e74c3c; }
        .badge-warning { background: #fef5e7; color: #f39c12; }
        .badge-info { background: #ebf5fb; color: #3498db; }
        .badge-time { background: #f5f5f5; color: #7f8c8d; }
        .badge-semantic { background: #e8f8f5; color: #27ae60; }
        .badge-quantity { background: #fdf2e9; color: #d35400; }
        .gap-desc { color: #555; font-size: 14px; margin: 5px 0; }
        .gap-meta { color: #999; font-size: 12px; display: flex; gap: 15px; }
        .no-data { text-align: center; padding: 40px; color: #999; }
        .timestamp { color: #999; font-size: 12px; text-align: right; margin-top: 20px; }
    </style>
</head>
<body>
    <div class="container">
        <h1>护理交班语义对齐异常检测报告</h1>

        <div class="summary">
            <h2>检测摘要</h2>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-value" id="total-gaps">-</div>
                    <div class="stat-label">总缺口数</div>
                </div>
                <div class="stat-card critical">
                    <div class="stat-value" id="critical-count">-</div>
                    <div class="stat-label">危急</div>
                </div>
                <div class="stat-card warning">
                    <div class="stat-value" id="warning-count">-</div>
                    <div class="stat-label">警告</div>
                </div>
                <div class="stat-card info">
                    <div class="stat-value" id="info-count">-</div>
                    <div class="stat-label">提示</div>
                </div>
            </div>
        </div>

        <div class="filter-bar">
            <select id="filter-ward">
                <option value="">全部病区</option>
            </select>
            <select id="filter-severity">
                <option value="">全部级别</option>
                <option value="CRITICAL">危急</option>
                <option value="WARNING">警告</option>
                <option value="INFO">提示</option>
            </select>
            <select id="filter-type">
                <option value="">全部类型</option>
                <option value="time_chain_break">时间链断裂</option>
                <option value="semantic_chain_break">语义链断裂</option>
                <option value="quantity_anomaly">数量链异常</option>
                <option value="transfer_gap">转科衔接缺口</option>
            </select>
        </div>

        <div class="gap-list" id="gap-list">
            <div class="no-data">暂无数据</div>
        </div>

        <div class="timestamp" id="timestamp"></div>
    </div>

    <script>
        const DATA = {{data_json}};

        function init() {
            // 填充统计数据
            document.getElementById('total-gaps').textContent = DATA.metadata.total_gaps || 0;
            const summary = DATA.summary || {};
            const bySeverity = summary.by_severity || {};
            document.getElementById('critical-count').textContent = bySeverity.CRITICAL || 0;
            document.getElementById('warning-count').textContent = bySeverity.WARNING || 0;
            document.getElementById('info-count').textContent = bySeverity.INFO || 0;

            // 填充病区筛选下拉框
            const wardSelect = document.getElementById('filter-ward');
            const wards = Object.keys(summary.by_ward || {});
            wards.forEach(ward => {
                const opt = document.createElement('option');
                opt.value = ward;
                opt.textContent = ward + ' (' + summary.by_ward[ward] + ')';
                wardSelect.appendChild(opt);
            });

            // 填充时间戳
            document.getElementById('timestamp').textContent = '生成时间: ' + (DATA.metadata.analyzed_at || new Date().toISOString());

            // 渲染缺口列表
            renderGaps(DATA.gaps || []);

            // 绑定筛选事件
            wardSelect.addEventListener('change', applyFilters);
            document.getElementById('filter-severity').addEventListener('change', applyFilters);
            document.getElementById('filter-type').addEventListener('change', applyFilters);
        }

        function applyFilters() {
            const ward = document.getElementById('filter-ward').value;
            const severity = document.getElementById('filter-severity').value;
            const type = document.getElementById('filter-type').value;

            let filtered = DATA.gaps || [];

            if (ward) filtered = filtered.filter(g => g.ward_id === ward);
            if (severity) filtered = filtered.filter(g => g.severity === severity);
            if (type) filtered = filtered.filter(g => g.gap_type === type);

            renderGaps(filtered);
        }

        function renderGaps(gaps) {
            const container = document.getElementById('gap-list');

            if (gaps.length === 0) {
                container.innerHTML = '<div class="no-data">暂无数据</div>';
                return;
            }

            container.innerHTML = gaps.map(gap => {
                const severityClass = 'badge-' + gap.severity.toLowerCase();
                const typeClass = 'badge-' + gap.gap_type.replace('_', '-').split('-')[0];
                const typeLabel = gap.gap_type_display || gap.gap_type;
                const severityLabel = gap.severity_display || gap.severity;

                return `
                    <div class="gap-item">
                        <div class="gap-header">
                            <span class="gap-title">${gap.patient_id} - ${gap.ward_id}</span>
                            <div class="gap-badges">
                                <span class="badge ${severityClass}">${severityLabel}</span>
                                <span class="badge ${typeClass}">${typeLabel}</span>
                            </div>
                        </div>
                        <div class="gap-desc">${gap.description}</div>
                        <div class="gap-meta">
                            <span>记录时间: ${gap.record_time || '-'}</span>
                            <span>缺口ID: ${gap.gap_id}</span>
                        </div>
                    </div>
                `;
            }).join('');
        }

        init();
    </script>
</body>
</html>"""

    def generate(self, result: dict[str, Any]) -> str:
        """生成 HTML 报告

        Args:
            result: 分析结果字典，包含 metadata, summary, gaps

        Returns:
            HTML 报告文件路径
        """
        import json

        output_path = os.path.join(self.output_dir, "report.html")

        # 加载模板
        template = self._load_template()

        # 将结果数据注入到模板
        # 使用简单的模板替换，因为默认模板使用 {{data_json}}
        data_json = json.dumps(result, ensure_ascii=False)

        # 如果模板中有 {{data_json}} 占位符，替换它
        if "{{data_json}}" in template:
            html_content = template.replace("{{data_json}}", data_json)
        else:
            # 如果是默认模板，数据已经嵌入
            html_content = template.replace("const DATA = {{data_json}};", f"const DATA = {data_json};")

        # 写入文件
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return output_path

    def generate_standalone(self, result: dict[str, Any], standalone_path: str) -> str:
        """生成完全独立的单文件 HTML 报告（内嵌所有资源）

        Args:
            result: 分析结果字典
            standalone_path: 输出文件路径

        Returns:
            HTML 报告文件路径
        """
        import json

        # 生成带时间线的完整模板内容
        template = self._load_template()
        data_json = json.dumps(result, ensure_ascii=False)

        if "{{data_json}}" in template:
            html_content = template.replace("{{data_json}}", data_json)
        else:
            html_content = template.replace("const DATA = {{data_json}};", f"const DATA = {data_json};")

        with open(standalone_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return standalone_path

    def generate_from_file(self, json_path: str) -> str:
        """从 JSON 文件生成 HTML 报告

        Args:
            json_path: 分析结果 JSON 文件路径

        Returns:
            HTML 报告文件路径
        """
        import json

        with open(json_path, "r", encoding="utf-8") as f:
            result = json.load(f)

        return self.generate(result)
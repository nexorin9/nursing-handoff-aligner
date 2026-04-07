/**
 * 护理交班语义对齐异常检测系统 - Node.js Web 服务
 *
 * 提供 HTML 报告在线预览，支持多份报告管理、下载、分享链接
 */
import { createServer } from 'http';
import { readFile, writeFile, readdir, stat } from 'fs/promises';
import { existsSync } from 'fs';
import { join, extname, basename } from 'path';
import { fileURLToPath } from 'url';
import { spawn } from 'child_process';
import { parse as parseUrl } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = join(__filename, '..');
const PROJECT_ROOT = __dirname;
const PORT = process.env.PORT || 3000;
const REPORTS_DIR = join(PROJECT_ROOT, 'data', 'output');

// MIME 类型映射
const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.gif': 'image/gif',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
};

/**
 * 获取报告列表
 */
async function getReportList() {
  if (!existsSync(REPORTS_DIR)) {
    return [];
  }

  const files = await readdir(REPORTS_DIR);
  const reports = [];

  for (const file of files) {
    if (file.endsWith('.html') || file === 'gaps.json') {
      const filePath = join(REPORTS_DIR, file);
      const stats = await stat(filePath);
      reports.push({
        name: file,
        path: file,
        size: stats.size,
        modified: stats.mtime.toISOString(),
        type: file.endsWith('.html') ? 'html' : 'json',
      });
    }
  }

  return reports.sort((a, b) => new Date(b.modified) - new Date(a.modified));
}

/**
 * 运行 Python 分析
 */
function runPythonAnalyze(options = {}) {
  return new Promise((resolve, reject) => {
    const args = ['-m', 'src.cli', 'analyze'];
    if (options.ward && options.ward !== 'ALL') {
      args.push('--filter-ward', options.ward);
    }
    if (options.output) {
      args.push('--output', options.output);
    }

    const proc = spawn('python', args, {
      cwd: PROJECT_ROOT,
      shell: true,
    });

    let stdout = '';
    let stderr = '';

    proc.stdout.on('data', (data) => {
      stdout += data.toString();
    });
    proc.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    proc.on('close', (code) => {
      if (code === 0) {
        resolve({ success: true, stdout, stderr });
      } else {
        reject(new Error(`Python 分析失败 (${code}): ${stderr}`));
      }
    });

    proc.on('error', (err) => {
      reject(err);
    });
  });
}

/**
 * 运行 Python 导出报告
 */
function runPythonExport(options = {}) {
  return new Promise((resolve, reject) => {
    const args = ['-m', 'src.cli', 'export'];
    if (options.input) {
      args.push('--input', options.input);
    }
    if (options.outputDir) {
      args.push('--output-dir', options.outputDir);
    }

    const proc = spawn('python', args, {
      cwd: PROJECT_ROOT,
      shell: true,
    });

    let stdout = '';
    let stderr = '';

    proc.stdout.on('data', (data) => {
      stdout += data.toString();
    });
    proc.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    proc.on('close', (code) => {
      if (code === 0) {
        resolve({ success: true, stdout, stderr });
      } else {
        reject(new Error(`Python 导出失败 (${code}): ${stderr}`));
      }
    });

    proc.on('error', (err) => {
      reject(err);
    });
  });
}

/**
 * 处理 API 请求
 */
async function handleApiRequest(req, res, url) {
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  const pathname = url.pathname;

  // GET /api/reports - 列出已有报告
  if (req.method === 'GET' && pathname === '/api/reports') {
    try {
      const reports = await getReportList();
      res.writeHead(200);
      res.end(JSON.stringify({ success: true, reports }));
    } catch (err) {
      res.writeHead(500);
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  // POST /api/analyze - 调用 Python 分析
  if (req.method === 'POST' && pathname === '/api/analyze') {
    let body = '';
    req.on('data', (chunk) => {
      body += chunk.toString();
    });
    req.on('end', async () => {
      try {
        const options = body ? JSON.parse(body) : {};
        await runPythonAnalyze(options);
        await runPythonExport(options);
        const reports = await getReportList();
        res.writeHead(200);
        res.end(JSON.stringify({ success: true, reports }));
      } catch (err) {
        res.writeHead(500);
        res.end(JSON.stringify({ success: false, error: err.message }));
      }
    });
    return;
  }

  // GET /report/:name - 返回 HTML 报告
  const reportMatch = pathname.match(/^\/report\/(.+)$/);
  if (req.method === 'GET' && reportMatch) {
    const reportName = reportMatch[1];
    const reportPath = join(REPORTS_DIR, reportName);

    if (!existsSync(reportPath)) {
      res.writeHead(404);
      res.end(JSON.stringify({ success: false, error: '报告不存在' }));
      return;
    }

    try {
      const content = await readFile(reportPath, 'utf-8');
      const ext = extname(reportName);
      const mimeType = MIME_TYPES[ext] || 'application/octet-stream';
      res.writeHead(200, { 'Content-Type': mimeType });
      res.end(content);
    } catch (err) {
      res.writeHead(500);
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  // 未匹配的路由
  res.writeHead(404);
  res.end(JSON.stringify({ success: false, error: 'Not Found' }));
}

/**
 * 处理静态文件请求
 */
async function handleStaticRequest(req, res, url) {
  let filePath;

  if (url.pathname === '/' || url.pathname === '/index.html') {
    filePath = join(PROJECT_ROOT, 'public', 'index.html');
  } else if (url.pathname === '/app.js') {
    filePath = join(PROJECT_ROOT, 'public', 'js', 'app.js');
  } else if (url.pathname === '/style.css') {
    filePath = join(PROJECT_ROOT, 'public', 'css', 'style.css');
  } else {
    // 尝试直接在 public 目录查找
    filePath = join(PROJECT_ROOT, 'public', url.pathname);
  }

  // 安全检查：防止路径遍历
  if (!filePath.startsWith(join(PROJECT_ROOT, 'public'))) {
    res.writeHead(403);
    res.end('Forbidden');
    return;
  }

  if (!existsSync(filePath)) {
    res.writeHead(404);
    res.end('Not Found');
    return;
  }

  try {
    const content = await readFile(filePath);
    const ext = extname(filePath);
    const mimeType = MIME_TYPES[ext] || 'application/octet-stream';
    res.writeHead(200, { 'Content-Type': mimeType });
    res.end(content);
  } catch (err) {
    res.writeHead(500);
    res.end('Server Error');
  }
}

/**
 * 主服务器
 */
async function startServer() {
  // 确保报告目录存在
  if (!existsSync(REPORTS_DIR)) {
    const { mkdir } = await import('fs/promises');
    await mkdir(REPORTS_DIR, { recursive: true });
  }

  const server = createServer(async (req, res) => {
    const url = parseUrl(req.url, true);

    // API 路由
    if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/report/')) {
      await handleApiRequest(req, res, url);
      return;
    }

    // 报告数据文件（gaps.json）
    if (url.pathname === '/data/gaps.json' || url.pathname === '/gaps.json') {
      const gapsPath = join(REPORTS_DIR, 'gaps.json');
      if (existsSync(gapsPath)) {
        try {
          const content = await readFile(gapsPath, 'utf-8');
          res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
          res.end(content);
          return;
        } catch (err) {
          res.writeHead(500);
          res.end(JSON.stringify({ error: err.message }));
          return;
        }
      }
    }

    // 静态文件
    if (
      url.pathname === '/' ||
      url.pathname === '/index.html' ||
      url.pathname === '/app.js' ||
      url.pathname === '/style.css' ||
      url.pathname.startsWith('/public/')
    ) {
      await handleStaticRequest(req, res, url);
      return;
    }

    // 默认返回 index.html（SPA 风格）
    const indexPath = join(PROJECT_ROOT, 'public', 'index.html');
    if (existsSync(indexPath)) {
      const content = await readFile(indexPath, 'utf-8');
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(content);
    } else {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(`<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <title>护理交班语义对齐异常检测系统</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; }
    h1 { color: #1976d2; }
    .info { background: #e3f2fd; padding: 15px; border-radius: 8px; margin: 20px 0; }
    a { color: #1976d2; }
  </style>
</head>
<body>
  <h1>护理交班语义对齐异常检测系统</h1>
  <div class="info">
    <p>Web 服务已启动</p>
    <p>访问 <a href="/api/reports">/api/reports</a> 查看报告列表</p>
    <p>POST <a href="/api/analyze">/api/analyze</a> 执行分析</p>
  </div>
</body>
</html>`);
    }
  });

  server.listen(PORT, () => {
    console.log(`护理交班语义对齐异常检测系统 - Web 服务已启动`);
    console.log(`访问地址: http://localhost:${PORT}`);
    console.log(`报告目录: ${REPORTS_DIR}`);
  });
}

startServer().catch((err) => {
  console.error('启动服务器失败:', err);
  process.exit(1);
});

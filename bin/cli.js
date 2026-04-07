#!/usr/bin/env node
/**
 * 护理交班语义对齐异常检测系统 - TypeScript/Node.js CLI 封装层
 *
 * 提供中文交互式菜单，调用 Python CLI 完成实际分析
 */
import { Command } from 'commander';
import inquirer from 'inquirer';
import { spawn } from 'child_process';
import { existsSync } from 'fs';
import { resolve, dirname } from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);
const PROJECT_ROOT = resolve(__dirname, '..');

// 颜色输出
const colors = {
  reset: '\x1b[0m',
  bright: '\x1b[1m',
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  blue: '\x1b[34m',
  magenta: '\x1b[35m',
  cyan: '\x1b[36m',
  red: '\x1b[31m',
  white: '\x1b[37m',
};

function colorize(text, color) {
  return `${colors[color] || colors.reset}${text}${colors.reset}`;
}

function log(msg, color = 'white') {
  console.log(colorize(msg, color));
}

// 错误码定义
const ERROR_CODES = {
  E001: 'Python 环境未找到，请确认已安装 Python',
  E002: '数据文件读取失败，请检查文件路径',
  E003: '病区 ID 不存在，请检查输入',
  E004: '日期格式错误，请使用 YYYY-MM-DD 格式',
  E005: '输出目录无写入权限',
  E006: 'Python CLI 执行失败',
  E007: '报告生成失败',
  E008: 'HTTP 服务启动失败，端口可能被占用',
  E009: '网络请求超时',
  E010: '配置文件格式错误',
  E011: '数据格式验证失败',
  E012: '用户取消操作',
};

function logError(msg, code = null) {
  if (code && ERROR_CODES[code]) {
    console.error(colorize(`[错误 ${code}] ${ERROR_CODES[code]}`, 'red'));
    if (msg) console.error(colorize(`  详情: ${msg}`, 'yellow'));
  } else {
    console.error(colorize(`[错误] ${msg}`, 'red'));
  }
}

function logSuccess(msg) {
  console.log(colorize(`[成功] ${msg}`, 'green'));
}

function logInfo(msg) {
  console.log(colorize(`[信息] ${msg}`, 'blue'));
}

function logProgress(msg) {
  process.stdout.write(colorize(`[进度] ${msg}`, 'cyan'));
}

/**
 * 调用 Python CLI
 */
function runPythonCLI(args, options = {}) {
  return new Promise((resolve, reject) => {
    const { verbose = false } = options;
    const pythonArgs = ['-m', 'src.cli', ...args];

    logInfo(`执行: python ${pythonArgs.join(' ')}`);

    const proc = spawn('python', pythonArgs, {
      cwd: PROJECT_ROOT,
      stdio: verbose ? 'inherit' : ['pipe', 'pipe', 'pipe'],
      shell: true,
    });

    let stdout = '';
    let stderr = '';

    if (!verbose) {
      proc.stdout.on('data', (data) => {
        stdout += data.toString();
      });
      proc.stderr.on('data', (data) => {
        stderr += data.toString();
      });
    }

    proc.on('close', (code) => {
      if (code === 0) {
        resolve({ code, stdout, stderr });
      } else {
        const err = new Error(`Python CLI 返回码 ${code}: ${stderr}`);
        err.code = 'E006';
        reject(err);
      }
    });

    proc.on('error', (err) => {
      if (err.message.includes('ENOENT') || err.message.includes('not found')) {
        const e = new Error(err.message);
        e.code = 'E001';
        reject(e);
      } else {
        reject(err);
      }
    });
  });
}

/**
 * 获取可用病区列表（从 data/sample 或配置中读取）
 */
async function getAvailableWards() {
  // 尝试从 YAML 配置读取病区列表
  // 默认返回示例病区
  return [
    { id: 'W001', name: '心内科' },
    { id: 'W002', name: '呼吸内科' },
    { id: 'W003', name: 'ICU' },
    { id: 'W004', name: '神经内科' },
    { id: 'W005', name: '骨科' },
  ];
}

/**
 * 交互式菜单：选择病区（支持多选/单选切换）
 */
async function selectWard() {
  const wards = await getAvailableWards();

  const wardChoices = wards.map((ward) => ({
    name: `${ward.id} - ${ward.name}`,
    value: ward.id,
    checked: false,
  }));

  // 先询问选择模式
  const { selectMode } = await inquirer.prompt([
    {
      type: 'list',
      name: 'selectMode',
      message: '请选择病区选择模式：',
      choices: [
        { name: '单选（选择一个病区）', value: 'single' },
        { name: '多选（选择多个病区）', value: 'multi' },
        { name: '所有病区', value: 'all' },
      ],
      default: 'all',
    },
  ]);

  if (selectMode === 'all') {
    return 'ALL';
  }

  if (selectMode === 'single') {
    const { selectedWard } = await inquirer.prompt([
      {
        type: 'list',
        name: 'selectedWard',
        message: '请选择病区：',
        choices: wardChoices.map((c) => ({ name: c.name, value: c.value })),
        default: wardChoices[0].value,
      },
    ]);
    return selectedWard;
  }

  // 多选模式
  const { selectedWards } = await inquirer.prompt([
    {
      type: 'checkbox',
      name: 'selectedWards',
      message: '请选择要分析的病区（按空格键勾选，回车确认）：',
      choices: wardChoices,
      validate: (answer) => {
        if (answer.length < 1) {
          return '请至少选择一个病区，或选择"所有病区"模式';
        }
        return true;
      },
    },
  ]);

  return selectedWards;
}

/**
 * 交互式菜单：选择日期范围
 */
async function selectDateRange() {
  const { startDate, endDate } = await inquirer.prompt([
    {
      type: 'input',
      name: 'startDate',
      message: '请输入开始日期 (YYYY-MM-DD)：',
      default: '2024-01-01',
      validate: (input) => {
        if (/^\d{4}-\d{2}-\d{2}$/.test(input)) {
          return true;
        }
        return '请输入正确格式的日期 (YYYY-MM-DD)';
      },
    },
    {
      type: 'input',
      name: 'endDate',
      message: '请输入结束日期 (YYYY-MM-DD)：',
      default: '2024-01-31',
      validate: (input) => {
        if (/^\d{4}-\d{2}-\d{2}$/.test(input)) {
          return true;
        }
        return '请输入正确格式的日期 (YYYY-MM-DD)';
      },
    },
  ]);

  return { startDate, endDate };
}

/**
 * 交互式菜单：选择输出格式
 */
async function selectOutputFormat() {
  const { format } = await inquirer.prompt([
    {
      type: 'list',
      name: 'format',
      message: '请选择输出格式：',
      choices: [
        { name: 'HTML 报告 (推荐)', value: 'html' },
        { name: 'JSON 数据', value: 'json' },
        { name: '控制台输出', value: 'console' },
      ],
      default: 'html',
    },
  ]);

  return format;
}

/**
 * 显示进度动画
 */
function showProgress(message) {
  const frames = ['|', '/', '-', '\\'];
  let i = 0;
  const interval = setInterval(() => {
    process.stdout.write(`\r${colorize(`[${frames[i++ % 4]}] ${message}`, 'cyan')}`);
  }, 100);

  return () => {
    clearInterval(interval);
    process.stdout.write('\r' + ' '.repeat(50) + '\r');
  };
}

/**
 * 交互式分析流程
 */
async function interactiveAnalyze() {
  console.log('\n' + colorize('='.repeat(50), 'magenta'));
  log('护理交班语义对齐异常检测系统 - 交互式分析', 'bright');
  console.log(colorize('='.repeat(50), 'magenta') + '\n');

  try {
    // 1. 选择病区
    log('Step 1: 选择病区', 'cyan');
    const ward = await selectWard();
    logSuccess(`已选择: ${ward === 'ALL' ? '所有病区' : Array.isArray(ward) ? ward.join(', ') : ward}`);

    // 2. 选择日期范围
    log('\nStep 2: 选择日期范围', 'cyan');
    const { startDate, endDate } = await selectDateRange();
    logSuccess(`已选择: ${startDate} 至 ${endDate}`);

    // 3. 选择输出格式
    log('\nStep 3: 选择输出格式', 'cyan');
    const format = await selectOutputFormat();
    logSuccess(`已选择: ${format.toUpperCase()}`);

    // 4. 确认并执行
    log('\n' + colorize('-'.repeat(50), 'cyan'));
    const { confirm } = await inquirer.prompt([
      {
        type: 'confirm',
        name: 'confirm',
        message: '确认开始分析？',
        default: true,
      },
    ]);

    if (!confirm) {
      logInfo('已取消分析');
      return;
    }

    // 5. 执行分析
    log('\n开始分析...', 'yellow');
    const stopProgress = showProgress('正在执行缺口检测分析，请稍候...');

    const pythonArgs = ['analyze'];
    if (ward === 'ALL') {
      // 所有病区，不加过滤参数
    } else if (Array.isArray(ward)) {
      // 多选模式：每个病区单独添加参数
      for (const w of ward) {
        pythonArgs.push('--filter-ward', w);
      }
    } else {
      // 单选模式
      pythonArgs.push('--filter-ward', ward);
    }
    // 日期范围暂未传递给 Python CLI（需要扩展 CLI 支持）

    try {
      const result = await runPythonCLI(pythonArgs);
      stopProgress();
      logSuccess('分析完成!\n');

      // 解析输出
      if (result.stdout) {
        console.log(result.stdout);
      }

      // 6. 生成报告
      if (format === 'html' || format === 'json') {
        log('\n正在生成报告...', 'yellow');
        const reportStopProgress = showProgress('正在生成报告...');

        await runPythonCLI(['export']);
        reportStopProgress();
        logSuccess('报告生成完成!');

        // 打开浏览器（仅 HTML）
        if (format === 'html') {
          const htmlPath = resolve(PROJECT_ROOT, 'data/output/report.html');
          if (existsSync(htmlPath)) {
            logInfo('正在打开浏览器预览报告...');
            const openCmd = process.platform === 'win32' ? 'start' : 'open';
            spawn(openCmd, [htmlPath], { detached: true, shell: true });
          }
        }
      }
    } catch (err) {
      stopProgress();
      throw err;
    }

    log('\n' + colorize('='.repeat(50), 'magenta'));
    log('分析流程结束', 'bright');
    console.log(colorize('='.repeat(50), 'magenta') + '\n');
  } catch (err) {
    logError(err.message, err.code);
    if (err.stack) {
      console.error(colorize(err.stack, 'yellow'));
    }
    process.exit(1);
  }
}

/**
 * 直接调用 Python CLI（无交互）
 */
async function directCLI() {
  // 将参数传递给 Python CLI
  const pythonArgs = process.argv.slice(3); // 跳过 node bin/cli.js
  if (pythonArgs.length === 0) {
    logError('请提供要执行的命令');
    process.exit(1);
  }

  try {
    await runPythonCLI(pythonArgs, { verbose: true });
  } catch (err) {
    logError(err.message, err.code);
    process.exit(1);
  }
}

// Commander.js 程序定义
const program = new Command();

program
  .name('nursing-handoff-aligner')
  .description('护理交班语义对齐异常检测系统 - TypeScript CLI')
  .version('1.0.0');

// analyze 子命令
program
  .command('analyze')
  .description('执行缺口检测分析')
  .option('-w, --ward <ward_id>', '指定病区')
  .option('-o, --output <path>', '输出文件路径')
  .option('-v, --verbose', '显示详细输出')
  .action(async (options) => {
    if (options.ward || options.output) {
      // 非交互模式
      const args = ['analyze'];
      if (options.ward) args.push('--filter-ward', options.ward);
      if (options.output) args.push('--output', options.output);
      if (options.verbose) args.push('--verbose');

      try {
        await runPythonCLI(args, { verbose: options.verbose });
      } catch (err) {
        logError(err.message, err.code);
        process.exit(1);
      }
    } else {
      // 交互模式
      await interactiveAnalyze();
    }
  });

// report 子命令
program
  .command('report')
  .description('生成 HTML 报告')
  .option('-i, --input <path>', '输入 JSON 路径')
  .option('-o, --output <path>', '输出目录')
  .option('--open', '生成后打开浏览器')
  .action(async (options) => {
    const args = ['export'];
    if (options.input) args.push('--input', options.input);
    if (options.output) args.push('--output-dir', options.output);

    try {
      await runPythonCLI(args, { verbose: true });

      if (options.open) {
        const htmlPath = resolve(PROJECT_ROOT, 'data/output/report.html');
        if (existsSync(htmlPath)) {
          logInfo('正在打开浏览器...');
          const openCmd = process.platform === 'win32' ? 'start' : 'open';
          spawn(openCmd, [htmlPath], { detached: true, shell: true });
        }
      }
    } catch (err) {
      logError(err.message, err.code || 'E007');
      process.exit(1);
    }
  });

// 交互式菜单入口（无子命令时）
program.action(async () => {
  const choices = [
    {
      name: '1. 执行缺口检测分析',
      value: 'analyze',
    },
    {
      name: '2. 生成 HTML 报告',
      value: 'report',
    },
    {
      name: '3. 启动 HTTP 服务预览',
      value: 'serve',
    },
    {
      name: '4. 退出',
      value: 'exit',
    },
  ];

  const { action } = await inquirer.prompt([
    {
      type: 'list',
      name: 'action',
      message: '请选择操作：',
      choices: choices,
    },
  ]);

  switch (action) {
    case 'analyze':
      await interactiveAnalyze();
      break;
    case 'report':
      await runPythonCLI(['export'], { verbose: true });
      const htmlPath = resolve(PROJECT_ROOT, 'data/output/report.html');
      if (existsSync(htmlPath)) {
        logInfo('正在打开浏览器...');
        const openCmd = process.platform === 'win32' ? 'start' : 'open';
        spawn(openCmd, [htmlPath], { detached: true, shell: true });
      }
      break;
    case 'serve':
      logInfo('启动 HTTP 服务...');
      await runPythonCLI(['serve', '--port', '8080'], { verbose: true });
      break;
    case 'exit':
      logInfo('感谢使用!');
      process.exit(0);
      break;
  }
});

// 解析命令行参数
program.parse(process.argv);
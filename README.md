# 护理交班语义对齐异常检测系统

## 项目简介

护理交班语义对齐异常检测系统（Nursing Handoff Aligner）用于自动检测护理记录与医生医嘱之间的语义对齐异常，帮助质控护士快速定位交班记录与医嘱的不一致，替代人工逐条比对。

**适用对象**：质控护士、护士长、信息科、医保办

**核心价值**：将人工逐条比对转变为自动化批量检测，按患者+时间线视图快速定位缺口，输出可直接给科长/医保办汇报的 HTML 清单。

## 核心功能

- **时间线对齐**：将护理记录和医嘱按患者 ID + 时间线对齐，构建统一时间序列
- **语义对齐**：基于名词字典将护理记录内容与医嘱内容映射到标准化语义空间
- **异常检测**：
  - 名词链断裂检测（护理记录提到某药但医嘱无对应记录）
  - 时间链断裂检测（时间空缺、时间顺序异常）
  - 数量链异常检测（生命体征数值与医嘱剂量逻辑异常）
- **转科专项检测**：ICU→普通病房转科场景的药品方案衔接缺口

## 技术架构

```
Python 数据适配层 + 语义对齐引擎 + 规则检测层
TypeScript/Node.js CLI + HTML 报告
```

### 核心模块

| 模块 | 说明 |
|------|------|
| `src/adapters/` | 数据适配层（护理记录、医嘱、患者数据） |
| `src/alignment/` | 对齐引擎（时间线、语义、数量链） |
| `src/detection/` | 异常检测规则层 |
| `src/reporting/` | HTML 报告生成器 |
| `src/models/` | Python 数据模型 |

## 安装说明

### 环境要求

- **Python**：3.10+
- **Node.js**：18+

### 安装步骤

```bash
# 1. 克隆项目
git clone <repo_url>
cd nursing-handoff-aligner

# 2. 安装 Python 依赖
pip install -r requirements.txt

# 3. 安装 Node.js 依赖
npm install
```

### 依赖说明

**Python 依赖（requirements.txt）**：

| 依赖 | 版本 | 用途 |
|------|------|------|
| pandas | - | 数据处理 |
| openpyxl | - | Excel 文件读取 |
| pyyaml | - | YAML 配置文件读写 |
| jinja2 | - | HTML 模板渲染 |

**Node.js 依赖（package.json）**：

| 依赖 | 用途 |
|------|------|
| commander | CLI 框架 |
| inquirer | 交互式菜单 |
| cross-spawn | 跨平台进程调用 |

## 快速开始（3 步上手）

### Step 1：准备数据

将以下文件放入 `data/sample/` 目录：

| 文件 | 必填 | 说明 |
|------|------|------|
| `nursing_records.csv` | 是 | 护理记录（患者ID、病区ID、记录时间、记录内容） |
| `physician_orders.csv` | 是 | 医嘱数据（患者ID、医嘱内容、药品、剂量、频次、执行时间） |
| `patients.csv` | 是 | 患者主索引（患者ID、病区ID、床位号、入院时间） |
| `wards.yaml` | 是 | 病区映射表（病区ID ↔ 病区名称） |

> 数据格式参考 `data/sample/` 目录下的示例文件。

### Step 2：运行分析

**方式 A - 交互式菜单（推荐新手）**：

```bash
node bin/cli.js
```

**方式 B - 直接 CLI**：

```bash
# 完整分析流程
python -m src.cli analyze --input data/sample --output data/output/gaps.json

# 分析完成后导出 HTML
python -m src.cli export --input data/output/gaps.json --output-dir data/output
```

### Step 3：查看报告

HTML 报告生成在 `data/output/report.html`，可直接用浏览器打开：

```bash
# 自动用浏览器打开
start data/output/report.html   # Windows
open data/output/report.html     # macOS
```

或启动 HTTP 服务在线预览：

```bash
python -m src.cli serve --port 8080
# 访问 http://127.0.0.1:8080/report.html
```

## 命令行参考

### Python CLI

```bash
python -m src.cli [子命令] [选项]
```

**子命令**：

| 子命令 | 说明 |
|--------|------|
| `analyze` | 执行缺口检测分析 |
| `export` | 导出 HTML 报告 |
| `serve` | 启动 HTTP 服务预览报告 |

**全局选项**：

| 选项 | 说明 |
|------|------|
| `-v, --verbose` | 输出详细日志 |
| `-c, --config <path>` | 指定配置文件路径 |

**analyze 子命令**：

| 选项 | 说明 |
|------|------|
| `--nursing-records <path>` | 护理记录 CSV 文件路径 |
| `--physician-orders <path>` | 医嘱 CSV 文件路径 |
| `--patients <path>` | 患者 CSV 文件路径 |
| `--wards <path>` | 病区 YAML 文件路径 |
| `--rules <path>` | 缺口规则 YAML 文件路径 |
| `-o, --output <path>` | 输出 JSON 文件路径（默认：data/output/gaps.json） |
| `--time-gap-threshold <minutes>` | 时间空缺阈值（分钟），默认 120 |
| `--filter-ward <ward_id>` | 只分析指定病区 |
| `--filter-patient <patient_id>` | 只分析指定患者 |

**export 子命令**：

| 选项 | 说明 |
|------|------|
| `-i, --input <path>` | 输入 JSON 文件路径（默认：data/output/gaps.json） |
| `-o, --output-dir <path>` | 输出目录（默认：data/output） |

**serve 子命令**：

| 选项 | 说明 |
|------|------|
| `--host <addr>` | 服务地址（默认：127.0.0.1） |
| `-p, --port <port>` | 服务端口（默认：8080） |
| `--output-dir <path>` | 报告目录（默认：data/output） |

**完整示例**：

```bash
# 基础分析
python -m src.cli analyze

# 指定数据路径 + 详细输出
python -m src.cli analyze --nursing-records data/sample/nursing_records.csv \
    --physician-orders data/sample/physician_orders.csv \
    --patients data/sample/patients.csv \
    --wards data/sample/wards.yaml \
    --output data/output/gaps.json -v

# 只分析心内科（W001）患者
python -m src.cli analyze --filter-ward W001 -o data/output/w001_gaps.json

# 指定时间空缺阈值（3 小时）
python -m src.cli analyze --time-gap-threshold 180

# 导出 HTML
python -m src.cli export --input data/output/gaps.json --output-dir data/output

# 启动预览服务
python -m src.cli serve --port 8080
```

### TypeScript CLI（交互式菜单）

```bash
node bin/cli.js [子命令] [选项]
```

**子命令**：

| 子命令 | 说明 |
|--------|------|
| `analyze` | 执行缺口检测分析（无参数时进入交互模式） |
| `report` | 生成 HTML 报告 |

**analyze 选项**：

| 选项 | 说明 |
|------|------|
| `-w, --ward <ward_id>` | 指定病区（非交互模式） |
| `-o, --output <path>` | 输出文件路径（非交互模式） |
| `-v, --verbose` | 显示详细输出 |

**report 选项**：

| 选项 | 说明 |
|------|------|
| `-i, --input <path>` | 输入 JSON 路径 |
| `-o, --output <path>` | 输出目录 |
| `--open` | 生成后自动打开浏览器 |

**交互模式操作流程**：

1. 选择病区（单选/多选/所有）
2. 输入日期范围
3. 选择输出格式（HTML / JSON / 控制台）
4. 确认并执行

## 配置文件说明

### config/gap_rules.yaml（缺口检测规则）

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enable_time_chain` | bool | true | 启用时间链断裂检测 |
| `enable_semantic_chain` | bool | true | 启用语义链断裂检测 |
| `enable_quantity_chain` | bool | true | 启用数量链异常检测 |
| `enable_transfer_gap` | bool | false | 启用转科专项检测 |
| `time_gap_threshold_minutes` | int | 120 | 时间空缺阈值（分钟），超过认定有空缺 |

**severity_weights（缺口类型权重）**：

| 类型 | 默认权重 | 说明 |
|------|----------|------|
| `time_chain_break` | 1.0 | 时间链断裂 |
| `semantic_chain_break` | 1.5 | 语义链断裂（名词链断裂） |
| `quantity_anomaly` | 2.0 | 数量链异常 |
| `transfer_gap` | 1.8 | 转科缺口 |

> 权重 ≥ 2.0 时，WARNING 升级为 CRITICAL。

**high_risk_medications（高危药品）**：涉及以下药品时，相关缺口严重级别提升：

胰岛素、硝苯地平、多巴胺、去甲肾上腺素、肾上腺素、胺碘酮、西地兰、吗啡、杜冷丁、肝素、抗凝药、溶栓药、降糖药

**quantity_thresholds（数量链异常阈值）**：

| 指标 | 阈值项 | 默认值 | 说明 |
|------|--------|--------|------|
| 血糖 | high | 11.1 mmol/L | 高血糖阈值 |
| 血糖 | low | 3.9 mmol/L | 低血糖阈值 |
| 血糖 | significant_change | 2.0 mmol/L | 显著变化量 |
| 血糖 | no_effect_window_hours | 4 h | 药效观察窗口 |
| 血压（收缩压）| systolic_high | 140 mmHg | 高血压阈值 |
| 血压（舒张压）| diastolic_high | 90 mmHg | 高血压阈值 |
| 尿量 | oliguria_threshold | 400 ml/day | 少尿阈值 |

**semantic_chain（语义链配置）**：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `include_order_no_nursing` | true | 是否检测"医嘱有但护理未记录" |
| `high_risk_weight` | 2.0 | 高危药品语义断裂的权重倍数 |

## 报告解读指南

### 缺口类型说明

| 缺口类型 | 代码 | 含义 | 典型场景 |
|----------|------|------|----------|
| **时间链断裂** | `TIME_CHAIN_BREAK` | 护理记录与医嘱之间出现超过阈值的时间空白 | 某时段无护理记录且无停止医嘱 |
| **语义链断裂（名词链）** | `SEMANTIC_CHAIN_BREAK` | 护理记录提及某药品/检查，但医嘱系统中无对应记录 | 护理记录写了"监测血糖"，但无血糖监测医嘱 |
| **数量链异常** | `QUANTITY_ANOMALY` | 生命体征与医嘱剂量之间存在逻辑矛盾 | 胰岛素医嘱持续但血糖值持续偏高 |
| **转科缺口** | `TRANSFER_GAP` | 转科后原方案未续用、无停医嘱说明 | ICU 转普通病房后原静脉药停用但无说明 |

### 严重级别说明

| 级别 | 颜色标识 | 含义 | 处理建议 |
|------|----------|------|----------|
| **CRITICAL** | 红色 | 高危药品语义断裂或权重 ≥ 2.0 的缺口 | 立即核查，优先处理 |
| **WARNING** | 黄色 | 一般性缺口，建议当日核查 | 纳入交班清单 |
| **INFO** | 蓝色 | 信息提示类缺口，可后续跟进 | 记录备查 |

### 报告阅读顺序

1. **摘要区**：查看各病区缺口总数和类型分布柱状图，先定位高缺口病区
2. **患者明细**：按严重级别排序（CRITICAL → WARNING → INFO），逐条查看
3. **时间线**：点击患者查看其护理记录与医嘱的甘特图，对齐异常点
4. **转科专表**（如启用）：查看转科患者原方案与新方案的衔接情况

### 处理建议示例

| 缺口类型 | 建议动作 |
|----------|----------|
| 语义链断裂（药品） | 核查是否漏开医嘱或漏记账，如已执行但系统未录入则补录 |
| 时间链断裂 | 核查该时段是否真的无操作，如护理记录缺失则补录 |
| 数量链异常（血糖） | 核查胰岛素剂量是否足够、注射时间是否正确、患者依从性 |
| 转科缺口 | 核查转科交接单，原方案是否已在新病区续开或明确停用 |

## 常见问题（FAQ）

**Q1：分析时提示"数据文件读取失败"？**

A：检查文件路径是否正确，CSV 编码是否为 UTF-8。Windows 下 Excel 导出的 CSV 可能为 GBK 编码，可用记事本另存为 UTF-8。

**Q2：分析结果为空，提示"共发现 0 个缺口"？**

A：可能原因：① 示例数据本身无异常（正常）；② 数据时间范围不重叠；③ 缺口阈值设置过宽松。尝试调低 `--time-gap-threshold`。

**Q3：HTML 报告生成失败？**

A：确保已先运行 `analyze` 生成 JSON 结果，再运行 `export`。报告依赖 `data/output/gaps.json`。

**Q4：如何只分析某个病区？**

A：使用 `--filter-ward` 参数，如 `python -m src.cli analyze --filter-ward W001`

**Q5：转科专项检测如何启用？**

A：在 `config/gap_rules.yaml` 中设置 `enable_transfer_gap: true`，并确保患者数据中包含转科记录（`transfer_time`、`ward_change` 字段）。

**Q6：交互式菜单无法选择病区？**

A：确保 `data/sample/wards.yaml` 存在且格式正确。病区列表从此文件读取。

**Q7：如何提高缺口检测灵敏度？**

A：在 `config/gap_rules.yaml` 中：① 调低 `time_gap_threshold_minutes`（如改为 60）；② 将 `high_risk_medications` 列表扩大；③ 提高 `severity_weights` 权重值。

**Q8：数据量大时程序卡顿？**

A：Task 25 提供了性能优化。如仍慢，可使用 `--dry-run` 验证数据格式，或分病区多次分析。

## 项目结构

```
nursing-handoff-aligner/
├── src/
│   ├── adapters/       # 数据适配层（护理记录、医嘱、患者）
│   ├── alignment/      # 对齐引擎（时间线、语义、数量链）
│   ├── detection/      # 异常检测规则层
│   ├── reporting/      # HTML 报告生成器
│   ├── models/         # Python 数据模型
│   ├── dictionaries/   # 医疗名词标准字典
│   ├── config/         # 配置管理
│   ├── utils/          # 工具函数（日志等）
│   └── cli.py          # Python CLI 入口
├── bin/
│   └── cli.js          # Node.js CLI 入口
├── templates/
│   └── report_template.html
├── data/
│   └── sample/         # 示例数据
├── config/
│   └── gap_rules.yaml  # 缺口检测规则配置
├── package.json
├── requirements.txt
└── README.md
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |

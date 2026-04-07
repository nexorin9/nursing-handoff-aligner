# Nursing Handoff Semantic Alignment Anomaly Detection System

## Project Overview

The Nursing Handoff Aligner automatically detects semantic alignment anomalies between nursing records and physician orders, helping quality control nurses quickly locate inconsistencies between shift records and orders, replacing manual item-by-item comparison.

**Target Users**: Quality Control Nurses, Head Nurses, IT Department, Medical Insurance Office

**Core Value**: Transforms manual item-by-item comparison into automated batch detection, quickly locating gaps via patient + timeline view, outputting HTML reports directly usable for reporting to department heads or medical insurance offices.

## Core Features

- **Timeline Alignment**: Aligns nursing records and physician orders by patient ID + timeline, constructing a unified time series
- **Semantic Alignment**: Maps nursing record content and order content to a standardized semantic space based on medical term dictionaries
- **Anomaly Detection**:
  - Noun chain break detection (nursing record mentions a drug but no corresponding order exists)
  - Time chain break detection (time gaps, time sequence anomalies)
  - Quantity chain anomaly detection (vital sign values inconsistent with order dosage logic)
- **Transfer Specialty Detection**: Drug regimen continuity gaps in ICU → general ward transfer scenarios

## Technical Architecture

```
Python Data Adapter Layer + Semantic Alignment Engine + Rule Detection Layer
TypeScript/Node.js CLI + HTML Report
```

### Core Modules

| Module | Description |
|--------|-------------|
| `src/adapters/` | Data adapter layer (nursing records, physician orders, patient data) |
| `src/alignment/` | Alignment engine (timeline, semantic, quantity chain) |
| `src/detection/` | Anomaly detection rule layer |
| `src/reporting/` | HTML report generator |
| `src/models/` | Python data models |

## Installation

### Requirements

- **Python**: 3.10+
- **Node.js**: 18+

### Installation Steps

```bash
# 1. Clone the project
git clone <repo_url>
cd nursing-handoff-aligner

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Install Node.js dependencies
npm install
```

### Dependencies

**Python Dependencies (requirements.txt)**:

| Dependency | Version | Purpose |
|------------|---------|---------|
| pandas | - | Data processing |
| openpyxl | - | Excel file reading |
| pyyaml | - | YAML configuration file I/O |
| jinja2 | - | HTML template rendering |

**Node.js Dependencies (package.json)**:

| Dependency | Purpose |
|------------|---------|
| commander | CLI framework |
| inquirer | Interactive menu |
| cross-spawn | Cross-platform process invocation |

## Quick Start (3 Steps)

### Step 1: Prepare Data

Place the following files in the `data/sample/` directory:

| File | Required | Description |
|------|----------|-------------|
| `nursing_records.csv` | Yes | Nursing records (patient ID, ward ID, record time, record content) |
| `physician_orders.csv` | Yes | Physician orders (patient ID, order content, drug, dosage, frequency, execution time) |
| `patients.csv` | Yes | Patient master index (patient ID, ward ID, bed number, admission time) |
| `wards.yaml` | Yes | Ward mapping table (ward ID ↔ ward name) |

> Refer to the sample files in the `data/sample/` directory for format reference.

### Step 2: Run Analysis

**Method A - Interactive Menu (Recommended for Beginners)**:

```bash
node bin/cli.js
```

**Method B - Direct CLI**:

```bash
# Full analysis workflow
python -m src.cli analyze --input data/sample --output data/output/gaps.json

# Export HTML after analysis
python -m src.cli export --input data/output/gaps.json --output-dir data/output
```

### Step 3: View Report

HTML report is generated at `data/output/report.html`, openable directly in a browser:

```bash
# Auto-open in browser
start data/output/report.html   # Windows
open data/output/report.html     # macOS
```

Or start an HTTP server for online preview:

```bash
python -m src.cli serve --port 8080
# Visit http://127.0.0.1:8080/report.html
```

## Command Line Reference

### Python CLI

```bash
python -m src.cli [subcommand] [options]
```

**Subcommands**:

| Subcommand | Description |
|------------|-------------|
| `analyze` | Execute gap detection analysis |
| `export` | Export HTML report |
| `serve` | Start HTTP server to preview report |

**Global Options**:

| Option | Description |
|--------|-------------|
| `-v, --verbose` | Output detailed logs |
| `-c, --config <path>` | Specify configuration file path |

**analyze Subcommand**:

| Option | Description |
|--------|-------------|
| `--nursing-records <path>` | Nursing records CSV file path |
| `--physician-orders <path>` | Physician orders CSV file path |
| `--patients <path>` | Patients CSV file path |
| `--wards <path>` | Wards YAML file path |
| `--rules <path>` | Gap rules YAML file path |
| `-o, --output <path>` | Output JSON file path (default: data/output/gaps.json) |
| `--time-gap-threshold <minutes>` | Time gap threshold in minutes, default 120 |
| `--filter-ward <ward_id>` | Only analyze specified ward |
| `--filter-patient <patient_id>` | Only analyze specified patient |

**export Subcommand**:

| Option | Description |
|--------|-------------|
| `-i, --input <path>` | Input JSON file path (default: data/output/gaps.json) |
| `-o, --output-dir <path>` | Output directory (default: data/output) |

**serve Subcommand**:

| Option | Description |
|--------|-------------|
| `--host <addr>` | Server address (default: 127.0.0.1) |
| `-p, --port <port>` | Server port (default: 8080) |
| `--output-dir <path>` | Report directory (default: data/output) |

**Full Examples**:

```bash
# Basic analysis
python -m src.cli analyze

# Specify data paths + verbose output
python -m src.cli analyze --nursing-records data/sample/nursing_records.csv \
    --physician-orders data/sample/physician_orders.csv \
    --patients data/sample/patients.csv \
    --wards data/sample/wards.yaml \
    --output data/output/gaps.json -v

# Only analyze cardiology ward (W001) patients
python -m src.cli analyze --filter-ward W001 -o data/output/w001_gaps.json

# Specify time gap threshold (3 hours)
python -m src.cli analyze --time-gap-threshold 180

# Export HTML
python -m src.cli export --input data/output/gaps.json --output-dir data/output

# Start preview server
python -m src.cli serve --port 8080
```

### TypeScript CLI (Interactive Menu)

```bash
node bin/cli.js [subcommand] [options]
```

**Subcommands**:

| Subcommand | Description |
|------------|-------------|
| `analyze` | Execute gap detection analysis (enters interactive mode when no arguments provided) |
| `report` | Generate HTML report |

**analyze Options**:

| Option | Description |
|--------|-------------|
| `-w, --ward <ward_id>` | Specify ward (non-interactive mode) |
| `-o, --output <path>` | Output file path (non-interactive mode) |
| `-v, --verbose` | Show verbose output |

**report Options**:

| Option | Description |
|--------|-------------|
| `-i, --input <path>` | Input JSON path |
| `-o, --output <path>` | Output directory |
| `--open` | Auto-open browser after generation |

**Interactive Mode Flow**:

1. Select ward (single/multi/all)
2. Enter date range
3. Select output format (HTML / JSON / Console)
4. Confirm and execute

## Configuration Guide

### config/gap_rules.yaml (Gap Detection Rules)

| Config Item | Type | Default | Description |
|-------------|------|---------|-------------|
| `enable_time_chain` | bool | true | Enable time chain break detection |
| `enable_semantic_chain` | bool | true | Enable semantic chain break detection |
| `enable_quantity_chain` | bool | true | Enable quantity chain anomaly detection |
| `enable_transfer_gap` | bool | false | Enable transfer specialty detection |
| `time_gap_threshold_minutes` | int | 120 | Time gap threshold in minutes; exceeds this = gap |

**severity_weights (Gap Type Weights)**:

| Type | Default Weight | Description |
|------|----------------|-------------|
| `time_chain_break` | 1.0 | Time chain break |
| `semantic_chain_break` | 1.5 | Semantic chain break (noun chain break) |
| `quantity_anomaly` | 2.0 | Quantity chain anomaly |
| `transfer_gap` | 1.8 | Transfer gap |

> When weight ≥ 2.0, WARNING escalates to CRITICAL.

**high_risk_medications**: When the following drugs are involved, the severity level of related gaps is elevated:

Insulin, Nifedipine, Dopamine, Norepinephrine, Epinephrine, Amiodarone, Cedilanid, Morphine, Meperidine, Heparin, Anticoagulants, Thrombolytics, Hypoglycemics

**quantity_thresholds (Quantity Chain Anomaly Thresholds)**:

| Indicator | Threshold Item | Default | Description |
|-----------|----------------|---------|-------------|
| Blood Glucose | high | 11.1 mmol/L | Hyperglycemia threshold |
| Blood Glucose | low | 3.9 mmol/L | Hypoglycemia threshold |
| Blood Glucose | significant_change | 2.0 mmol/L | Significant change amount |
| Blood Glucose | no_effect_window_hours | 4 h | Drug effect observation window |
| Blood Pressure (Systolic) | systolic_high | 140 mmHg | Hypertension threshold |
| Blood Pressure (Diastolic) | diastolic_high | 90 mmHg | Hypertension threshold |
| Urine Output | oliguria_threshold | 400 ml/day | Oliguria threshold |

**semantic_chain (Semantic Chain Configuration)**:

| Config Item | Default | Description |
|-------------|---------|-------------|
| `include_order_no_nursing` | true | Whether to detect "order exists but nursing not recorded" |
| `high_risk_weight` | 2.0 | Weight multiplier for high-risk drug semantic breaks |

## Report Interpretation Guide

### Gap Type Descriptions

| Gap Type | Code | Meaning | Typical Scenario |
|----------|------|---------|------------------|
| **Time Chain Break** | `TIME_CHAIN_BREAK` | Time gap exceeding threshold between nursing record and order | No nursing record and no stop order for a certain period |
| **Semantic Chain Break (Noun Chain)** | `SEMANTIC_CHAIN_BREAK` | Nursing record mentions a drug/exam but no corresponding record in order system | Nursing record says "monitor blood glucose" but no blood glucose monitoring order exists |
| **Quantity Chain Anomaly** | `QUANTITY_ANOMALY` | Logical contradiction between vital signs and order dosage | Insulin order continues but blood glucose values remain persistently high |
| **Transfer Gap** | `TRANSFER_GAP` | Original regimen not continued after transfer, no stop order explanation | After ICU to general ward transfer, original IV medications stopped without explanation |

### Severity Level Guide

| Level | Color | Meaning | Handling Recommendation |
|-------|-------|---------|------------------------|
| **CRITICAL** | Red | High-risk drug semantic break or weight ≥ 2.0 gap | Verify immediately, handle with priority |
| **WARNING** | Yellow | General gap, recommend verification within the day | Include in shift handover list |
| **INFO** | Blue | Information tip gap, can be followed up later | Record for reference |

### Report Reading Sequence

1. **Summary Area**: View total gap counts and type distribution bar charts for each ward; first locate high-gap wards
2. **Patient Details**: Sort by severity level (CRITICAL → WARNING → INFO), review each item
3. **Timeline**: Click on a patient to view the Gantt chart of their nursing records and orders, aligning anomaly points
4. **Transfer Special Table** (if enabled): View continuity of original and new regimens for transferred patients

### Handling Recommendation Examples

| Gap Type | Recommended Action |
|----------|-------------------|
| Semantic Chain Break (Drug) | Verify if order was missed or charge not recorded; if already executed but not entered in system, complete the entry |
| Time Chain Break | Verify if there truly was no operation during that period; if nursing record is missing, complete the entry |
| Quantity Chain Anomaly (Blood Glucose) | Verify if insulin dosage was sufficient, injection time was correct, patient compliance |
| Transfer Gap | Verify transfer handover sheet; confirm if original regimen was continued in new ward or explicitly stopped |

## FAQ

**Q1: Analysis shows "Data file read failed"?**

A: Check if the file path is correct and if CSV encoding is UTF-8. CSV files exported from Excel on Windows may use GBK encoding; save as UTF-8 using Notepad.

**Q2: Analysis result is empty, shows "0 gaps found"?**

A: Possible reasons: ① Sample data itself has no anomalies (normal); ② Data time ranges do not overlap; ③ Gap threshold set too loose. Try lowering `--time-gap-threshold`.

**Q3: HTML report generation failed?**

A: Ensure you have run `analyze` first to generate JSON results, then run `export`. The report depends on `data/output/gaps.json`.

**Q4: How to analyze only a specific ward?**

A: Use the `--filter-ward` parameter, e.g., `python -m src.cli analyze --filter-ward W001`

**Q5: How to enable transfer specialty detection?**

A: Set `enable_transfer_gap: true` in `config/gap_rules.yaml`, and ensure patient data contains transfer records (`transfer_time`, `ward_change` fields).

**Q6: Interactive menu cannot select wards?**

A: Ensure `data/sample/wards.yaml` exists and is in the correct format. The ward list is read from this file.

**Q7: How to improve gap detection sensitivity?**

A: In `config/gap_rules.yaml`: ① Lower `time_gap_threshold_minutes` (e.g., change to 60); ② Expand `high_risk_medications` list; ③ Increase `severity_weights` values.

**Q8: Program hangs when processing large data volumes?**

A: Task 25 provides performance optimization. If still slow, use `--dry-run` to validate data format, or analyze by ward in multiple runs.

## Project Structure

```
nursing-handoff-aligner/
├── src/
│   ├── adapters/       # Data adapter layer (nursing records, orders, patients)
│   ├── alignment/      # Alignment engine (timeline, semantic, quantity chain)
│   ├── detection/      # Anomaly detection rule layer
│   ├── reporting/      # HTML report generator
│   ├── models/         # Python data models
│   ├── dictionaries/   # Medical term standard dictionaries
│   ├── config/         # Configuration management
│   ├── utils/          # Utility functions (logging, etc.)
│   └── cli.py          # Python CLI entry point
├── bin/
│   └── cli.js          # Node.js CLI entry point
├── templates/
│   └── report_template.html
├── data/
│   └── sample/         # Sample data
├── config/
│   └── gap_rules.yaml  # Gap detection rule configuration
├── package.json
├── requirements.txt
└── README.md
```

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |

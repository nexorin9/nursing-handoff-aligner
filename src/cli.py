"""护理交班语义对齐异常检测系统 - Python CLI 入口

支持 analyze / export / serve 三个子命令。
"""
import argparse
import json
import sys
import os
from pathlib import Path
from datetime import datetime
from typing import Optional

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.adapters.data_loader import DataLoader
from src.detection.gap_detector import GapDetector, GapDetectorConfig


def setup_logging(verbose: bool = False):
    """配置日志输出

    Args:
        verbose: 是否输出详细日志
    """
    import logging

    level = logging.DEBUG if verbose else logging.INFO
    format_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    logging.basicConfig(
        level=level,
        format=format_str,
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )


def load_config(config_path: Optional[str]) -> dict:
    """加载配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典
    """
    import yaml

    default_config = {
        "data": {
            "nursing_records": "data/sample/nursing_records.csv",
            "physician_orders": "data/sample/physician_orders.csv",
            "patients": "data/sample/patients.csv",
            "wards": "data/sample/wards.yaml",
        },
        "rules": {
            "gap_rules": "config/gap_rules.yaml",
        },
        "output": {
            "json": "data/output/gaps.json",
            "html": "data/output/report.html",
        },
        "detection": {
            "enable_time_chain": True,
            "enable_semantic_chain": True,
            "enable_quantity_chain": True,
            "time_gap_threshold_minutes": 120.0,
        }
    }

    if config_path and os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            user_config = yaml.safe_load(f)
            if user_config:
                # 深度合并
                for key, value in user_config.items():
                    if key in default_config and isinstance(value, dict):
                        default_config[key].update(value)
                    else:
                        default_config[key] = value

    return default_config


def cmd_analyze(args):
    """执行缺口检测分析

    Args:
        args: 命令行参数
    """
    import logging

    logger = logging.getLogger(__name__)
    logger.info("开始执行缺口检测分析...")

    # 加载配置
    config = load_config(args.config)

    # 创建数据加载器
    data_loader = DataLoader(
        nursing_record_path=args.nursing_records or config["data"]["nursing_records"],
        physician_order_path=args.physician_orders or config["data"]["physician_orders"],
        patient_path=args.patients or config["data"]["patients"],
        ward_mapping_path=args.wards or config["data"]["wards"],
        chunk_size=args.chunk_size,
    )

    # Dry-run 模式
    if args.dry_run:
        data_loader.set_dry_run(True)
        try:
            nursing_records, physician_orders, patients = data_loader.load_all()
            print("\nDry-run 完成！数据验证通过。")
            return
        except Exception as e:
            logger.error(f"Dry-run 验证失败: {e}")
            if args.verbose:
                import traceback
                traceback.print_exc()
            sys.exit(1)

    # 加载数据
    try:
        nursing_records, physician_orders, patients = data_loader.load_all()
        logger.info(f"加载数据完成: {len(nursing_records)} 条护理记录, {len(physician_orders)} 条医嘱, {len(patients)} 名患者")
    except FileNotFoundError as e:
        logger.error(f"数据文件不存在: {e}")
        print(f"\n错误: 数据文件不存在，请检查文件路径是否正确")
        print(f"  护理记录: {args.nursing_records or config['data']['nursing_records']}")
        print(f"  医嘱: {args.physician_orders or config['data']['physician_orders']}")
        print(f"  患者: {args.patients or config['data']['patients']}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"加载数据失败: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    # 执行数据验证
    validation_result = data_loader.validate()
    if not validation_result.is_valid:
        logger.warning("数据验证发现问题:")
        for warning in validation_result.warnings:
            logger.warning(f"  - {warning}")
        for error in validation_result.errors:
            logger.error(f"  - {error}")

    # 创建缺口检测器
    rules_path = args.rules or config["rules"]["gap_rules"]
    gap_detector = GapDetector(rules_path=rules_path if os.path.exists(rules_path) else None)

    # 如果有命令行参数覆盖配置
    if hasattr(args, 'time_gap_threshold') and args.time_gap_threshold:
        gap_config = gap_detector.get_config()
        gap_config.time_gap_threshold_minutes = args.time_gap_threshold
        gap_detector.update_config(gap_config)

    # 执行缺口检测
    try:
        gaps = gap_detector.detect(nursing_records, physician_orders, patients)
        logger.info(f"缺口检测完成: 发现 {len(gaps)} 个缺口")
    except Exception as e:
        logger.error(f"缺口检测失败: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    # 获取摘要统计
    summary = gap_detector.get_summary()

    # 按严重级别统计
    critical_count = summary["by_severity"].get("CRITICAL", 0)
    warning_count = summary["by_severity"].get("WARNING", 0)
    info_count = summary["by_severity"].get("INFO", 0)

    logger.info(f"缺口分布: 危急={critical_count}, 警告={warning_count}, 提示={info_count}")

    # 构建输出结果
    result = {
        "metadata": {
            "analyzed_at": datetime.now().isoformat(),
            "nursing_record_count": len(nursing_records),
            "physician_order_count": len(physician_orders),
            "patient_count": len(patients),
            "total_gaps": len(gaps),
            "config": {
                "time_gap_threshold_minutes": gap_detector.get_config().time_gap_threshold_minutes,
                "enable_time_chain": gap_detector.get_config().enable_time_chain,
                "enable_semantic_chain": gap_detector.get_config().enable_semantic_chain,
                "enable_quantity_chain": gap_detector.get_config().enable_quantity_chain,
            }
        },
        "summary": summary,
        "gaps": gap_detector.to_dict()
    }

    # 输出到文件或stdout
    output_path = args.output or config["output"]["json"]
    output_dir = os.path.dirname(output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    logger.info(f"结果已保存到: {output_path}")

    # 如果指定了 --filter-ward 或 --filter-patient，在 verbose 模式下打印详情
    if args.verbose:
        if args.filter_ward:
            ward_gaps = gap_detector.get_gaps_by_ward(args.filter_ward)
            logger.info(f"病区 {args.filter_ward} 缺口数: {len(ward_gaps)}")
        if args.filter_patient:
            patient_gaps = gap_detector.get_gaps_by_patient(args.filter_patient)
            logger.info(f"患者 {args.filter_patient} 缺口数: {len(patient_gaps)}")

    print(f"\n分析完成! 共发现 {len(gaps)} 个缺口")
    print(f"  - 危急: {critical_count}")
    print(f"  - 警告: {warning_count}")
    print(f"  - 提示: {info_count}")
    print(f"\n结果文件: {output_path}")


def cmd_export(args):
    """导出 HTML 报告

    Args:
        args: 命令行参数
    """
    import logging

    logger = logging.getLogger(__name__)
    logger.info("开始导出 HTML 报告...")

    # 检查 HTMLReporter 是否可用
    try:
        from src.reporting.html_reporter import HTMLReporter
    except ImportError:
        logger.error("HTMLReporter 模块未实现，请先完成 Task 13")
        print("错误: HTMLReporter 模块未实现 (Task 13)")
        sys.exit(1)

    # 加载配置
    config = load_config(args.config)

    # 读取已有的分析结果
    json_path = args.input or config["output"]["json"]
    if not os.path.exists(json_path):
        logger.error(f"分析结果文件不存在: {json_path}")
        print(f"错误: 分析结果文件不存在，请先运行 analyze 子命令")
        sys.exit(1)

    with open(json_path, "r", encoding="utf-8") as f:
        result = json.load(f)

    # 生成 HTML 报告
    try:
        reporter = HTMLReporter(output_dir=args.output_dir or "data/output")
        html_path = reporter.generate(result)
        logger.info(f"HTML 报告已生成: {html_path}")
        print(f"\nHTML 报告已生成: {html_path}")
    except Exception as e:
        logger.error(f"生成 HTML 报告失败: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


def cmd_serve(args):
    """启动本地 HTTP 服务预览报告

    Args:
        args: 命令行参数
    """
    import logging

    logger = logging.getLogger(__name__)

    # 检查 HTMLReporter 是否可用
    try:
        from src.reporting.html_reporter import HTMLReporter
    except ImportError:
        logger.error("HTMLReporter 模块未实现，请先完成 Task 13")
        print("错误: HTMLReporter 模块未实现 (Task 13)")
        sys.exit(1)

    port = args.port or 8080
    host = args.host or "127.0.0.1"

    logger.info(f"启动 HTTP 服务用于预览报告...")
    logger.info(f"访问地址: http://{host}:{port}")
    logger.info(f"按 Ctrl+C 停止服务")

    # 启动简单的 HTTP 服务器
    import http.server
    import socketserver

    output_dir = args.output_dir or "data/output"
    os.chdir(output_dir)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            logger.info(f"{self.address_string()} - {format % args}")

    with socketserver.TCPServer((host, port), Handler) as httpd:
        logger.info(f"服务运行中 on http://{host}:{port}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            logger.info("服务已停止")
            sys.exit(0)


def main():
    """主入口函数"""
    parser = argparse.ArgumentParser(
        description="护理交班语义对齐异常检测系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m src.cli analyze --input data/sample
  python -m src.cli analyze --output data/output/gaps.json --verbose
  python -m src.cli export --input data/output/gaps.json
  python -m src.cli serve --port 8080
        """
    )

    # 全局参数
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="输出详细日志"
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        help="配置文件路径 (YAML)"
    )

    # 子命令
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # analyze 子命令
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="执行缺口检测分析"
    )
    analyze_parser.add_argument(
        "--nursing-records",
        type=str,
        help="护理记录文件路径 (CSV)"
    )
    analyze_parser.add_argument(
        "--physician-orders",
        type=str,
        help="医嘱文件路径 (CSV)"
    )
    analyze_parser.add_argument(
        "--patients",
        type=str,
        help="患者文件路径 (CSV)"
    )
    analyze_parser.add_argument(
        "--wards",
        type=str,
        help="病区映射文件路径 (YAML)"
    )
    analyze_parser.add_argument(
        "--rules",
        type=str,
        help="缺口规则配置文件路径 (YAML)"
    )
    analyze_parser.add_argument(
        "--output", "-o",
        type=str,
        help="输出 JSON 文件路径"
    )
    analyze_parser.add_argument(
        "--time-gap-threshold",
        type=float,
        help="时间空缺阈值（分钟）"
    )
    analyze_parser.add_argument(
        "--filter-ward",
        type=str,
        help="只分析指定病区"
    )
    analyze_parser.add_argument(
        "--filter-patient",
        type=str,
        help="只分析指定患者"
    )
    analyze_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅验证数据文件，不执行分析（用于检查数据格式和完整性）"
    )
    analyze_parser.add_argument(
        "--chunk-size",
        type=int,
        default=5000,
        help="大文件分块加载的块大小（行数），默认 5000"
    )
    analyze_parser.set_defaults(func=cmd_analyze)

    # export 子命令
    export_parser = subparsers.add_parser(
        "export",
        help="导出 HTML 报告"
    )
    export_parser.add_argument(
        "--input", "-i",
        type=str,
        help="分析结果 JSON 文件路径"
    )
    export_parser.add_argument(
        "--output-dir", "-o",
        type=str,
        help="输出目录"
    )
    export_parser.set_defaults(func=cmd_export)

    # serve 子命令
    serve_parser = subparsers.add_parser(
        "serve",
        help="启动 HTTP 服务预览报告"
    )
    serve_parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="服务地址 (默认: 127.0.0.1)"
    )
    serve_parser.add_argument(
        "--port", "-p",
        type=int,
        default=8080,
        help="服务端口 (默认: 8080)"
    )
    serve_parser.add_argument(
        "--output-dir",
        type=str,
        default="data/output",
        help="报告目录 (默认: data/output)"
    )
    serve_parser.set_defaults(func=cmd_serve)

    # 解析参数
    args = parser.parse_args()

    # 配置日志
    setup_logging(args.verbose)

    # 如果没有子命令，显示帮助
    if not args.command:
        parser.print_help()
        sys.exit(0)

    # 执行对应子命令
    args.func(args)


if __name__ == "__main__":
    main()
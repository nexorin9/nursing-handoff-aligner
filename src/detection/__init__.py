"""语义缺口检测规则层

整合时间线对齐、语义对齐、数量链检测结果，
输出标准化的 Gap 列表。
"""
from src.detection.gap_detector import GapDetector

__all__ = ["GapDetector"]
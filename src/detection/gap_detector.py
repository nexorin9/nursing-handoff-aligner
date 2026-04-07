"""语义缺口检测规则层

整合时间线对齐、语义对齐、数量链检测结果，
输出标准化的 Gap 列表（gap_type、patient_id、ward_id、record_time、description、severity）。
支持规则配置化。
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Any
import yaml
from pathlib import Path

from src.models.gap import Gap
from src.alignment.time_line_aligner import TimeLineAligner
from src.alignment.semantic_aligner import SemanticAligner
from src.alignment.quantity_chain_detector import QuantityChainDetector


@dataclass
class GapDetectorConfig:
    """缺口检测器配置

    Attributes:
        enable_time_chain: 是否启用时间链断裂检测
        enable_semantic_chain: 是否启用语义链断裂检测
        enable_quantity_chain: 是否启用数量链异常检测
        enable_transfer_gap: 是否启用转科衔接缺口检测
        time_gap_threshold_minutes: 时间空缺阈值（分钟）
        severity_weights: 缺口类型权重配置
        high_risk_medications: 高危药品列表
    """
    enable_time_chain: bool = True
    enable_semantic_chain: bool = True
    enable_quantity_chain: bool = True
    enable_transfer_gap: bool = False  # 转科检测需要 TransferCaseDetector
    time_gap_threshold_minutes: float = 120.0
    severity_weights: dict[str, float] = field(default_factory=lambda: {
        "time_chain_break": 1.0,
        "semantic_chain_break": 1.5,
        "quantity_anomaly": 2.0,
        "transfer_gap": 1.8,
    })
    high_risk_medications: list[str] = field(default_factory=lambda: [
        "胰岛素", "硝苯地平", "多巴胺", "去甲肾上腺素", "肾上腺素",
        "胺碘酮", "西地兰", "吗啡", "杜冷丁", "肝素"
    ])

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GapDetectorConfig":
        """从字典创建配置"""
        return cls(
            enable_time_chain=data.get("enable_time_chain", True),
            enable_semantic_chain=data.get("enable_semantic_chain", True),
            enable_quantity_chain=data.get("enable_quantity_chain", True),
            enable_transfer_gap=data.get("enable_transfer_gap", False),
            time_gap_threshold_minutes=data.get("time_gap_threshold_minutes", 120.0),
            severity_weights=data.get("severity_weights", cls().severity_weights),
            high_risk_medications=data.get("high_risk_medications", cls().high_risk_medications),
        )

    def to_dict(self) -> dict[str, Any]:
        """转换为字典"""
        return {
            "enable_time_chain": self.enable_time_chain,
            "enable_semantic_chain": self.enable_semantic_chain,
            "enable_quantity_chain": self.enable_quantity_chain,
            "enable_transfer_gap": self.enable_transfer_gap,
            "time_gap_threshold_minutes": self.time_gap_threshold_minutes,
            "severity_weights": self.severity_weights,
            "high_risk_medications": self.high_risk_medications,
        }


class GapDetector:
    """语义缺口检测规则层

    整合时间线对齐、语义对齐、数量链检测结果，输出标准化的 Gap 列表。

    支持：
    - 三种缺口的统一检测接口
    - Gap 结果标准化（类型/级别/描述/时间）
    - gap_rules.yaml 规则配置（阈值、权重、可配置开关）
    """

    def __init__(
        self,
        config: Optional[GapDetectorConfig] = None,
        rules_path: Optional[str] = None
    ):
        """初始化缺口检测器

        Args:
            config: 缺口检测器配置，默认创建新实例
            rules_path: 规则配置文件路径（YAML），默认使用 config/gap_rules.yaml
        """
        # 加载配置
        if rules_path:
            self._config = self._load_config(rules_path)
        else:
            self._config = config or GapDetectorConfig()

        # 创建各个检测器
        self._time_aligner: Optional[TimeLineAligner] = None
        self._semantic_aligner: Optional[SemanticAligner] = None
        self._quantity_detector: Optional[QuantityChainDetector] = None

        # 检测结果缓存
        self._gaps: list[Gap] = []
        self._last_detection_time: Optional[datetime] = None

    def _load_config(self, rules_path: str) -> GapDetectorConfig:
        """从 YAML 文件加载配置

        Args:
            rules_path: 规则配置文件路径

        Returns:
            GapDetectorConfig 配置对象
        """
        try:
            with open(rules_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if data:
                return GapDetectorConfig.from_dict(data)
        except FileNotFoundError:
            pass
        except yaml.YAMLError:
            pass
        return GapDetectorConfig()

    def detect(
        self,
        nursing_records: list,
        physician_orders: list,
        patients: Optional[list] = None
    ) -> list[Gap]:
        """执行缺口检测

        整合三种检测器的结果，输出统一的 Gap 列表。

        Args:
            nursing_records: 护理记录列表
            physician_orders: 医嘱列表
            patients: 患者列表（可选，用于转科检测）

        Returns:
            Gap 对象列表
        """
        self._gaps = []
        self._last_detection_time = datetime.now()

        # 时间链断裂检测
        if self._config.enable_time_chain:
            self._detect_time_chain_gaps(nursing_records, physician_orders)

        # 语义链断裂检测
        if self._config.enable_semantic_chain:
            self._detect_semantic_chain_gaps(nursing_records, physician_orders)

        # 数量链异常检测
        if self._config.enable_quantity_chain:
            self._detect_quantity_chain_gaps(nursing_records, physician_orders)

        # 按严重级别排序
        self._gaps.sort(key=lambda g: self._severity_sort_key(g.severity))

        return self._gaps

    def _detect_time_chain_gaps(
        self,
        nursing_records: list,
        physician_orders: list
    ) -> None:
        """检测时间链断裂缺口"""
        if self._time_aligner is None:
            self._time_aligner = TimeLineAligner(
                gap_threshold_minutes=self._config.time_gap_threshold_minutes
            )

        # 执行时间线对齐
        self._time_aligner.align(
            nursing_records,
            physician_orders,
            gap_threshold_minutes=self._config.time_gap_threshold_minutes
        )

        # 转换为 Gap 并添加
        time_gaps = self._time_aligner.to_gaps()
        self._apply_severity_weights(time_gaps, "time_chain_break")
        self._gaps.extend(time_gaps)

    def _detect_semantic_chain_gaps(
        self,
        nursing_records: list,
        physician_orders: list
    ) -> None:
        """检测语义链断裂缺口"""
        if self._semantic_aligner is None:
            self._semantic_aligner = SemanticAligner()

        # 执行语义对齐
        self._semantic_aligner.align(nursing_records, physician_orders)

        # 转换为 Gap 并添加
        semantic_gaps = self._semantic_aligner.to_gaps()
        self._apply_severity_weights(semantic_gaps, "semantic_chain_break")
        self._gaps.extend(semantic_gaps)

    def _detect_quantity_chain_gaps(
        self,
        nursing_records: list,
        physician_orders: list
    ) -> None:
        """检测数量链异常缺口"""
        if self._quantity_detector is None:
            self._quantity_detector = QuantityChainDetector()

        # 执行数量链检测
        self._quantity_detector.detect(nursing_records, physician_orders)

        # 转换为 Gap 并添加
        quantity_gaps = self._quantity_detector.to_gaps()
        self._apply_severity_weights(quantity_gaps, "quantity_anomaly")
        self._gaps.extend(quantity_gaps)

    def _apply_severity_weights(self, gaps: list[Gap], gap_type: str) -> None:
        """根据权重配置调整缺口严重级别

        Args:
            gaps: Gap 列表
            gap_type: 缺口类型
        """
        weight = self._config.severity_weights.get(gap_type, 1.0)

        # 权重 >= 2.0 时，将 WARNING 升级为 CRITICAL
        if weight >= 2.0:
            for gap in gaps:
                if gap.severity == Gap.SEVERITY_WARNING:
                    gap.severity = Gap.SEVERITY_CRITICAL

    def _severity_sort_key(self, severity: str) -> int:
        """严重级别排序键

        CRITICAL > WARNING > INFO
        """
        severity_order = {
            Gap.SEVERITY_CRITICAL: 0,
            Gap.SEVERITY_WARNING: 1,
            Gap.SEVERITY_INFO: 2,
        }
        return severity_order.get(severity, 3)

    def get_gaps_by_patient(self, patient_id: str) -> list[Gap]:
        """获取指定患者的缺口列表

        Args:
            patient_id: 患者ID

        Returns:
            该患者的 Gap 列表
        """
        return [g for g in self._gaps if g.patient_id == patient_id]

    def get_gaps_by_ward(self, ward_id: str) -> list[Gap]:
        """获取指定病区的缺口列表

        Args:
            ward_id: 病区ID

        Returns:
            该病区的 Gap 列表
        """
        return [g for g in self._gaps if g.ward_id == ward_id]

    def get_gaps_by_type(self, gap_type: str) -> list[Gap]:
        """获取指定类型的缺口列表

        Args:
            gap_type: 缺口类型

        Returns:
            该类型的 Gap 列表
        """
        return [g for g in self._gaps if g.gap_type == gap_type]

    def get_gaps_by_severity(self, severity: str) -> list[Gap]:
        """获取指定严重级别的缺口列表

        Args:
            severity: 严重级别（INFO/WARNING/CRITICAL）

        Returns:
            该级别的 Gap 列表
        """
        return [g for g in self._gaps if g.severity == severity]

    def get_critical_gaps(self) -> list[Gap]:
        """获取所有危急级别缺口

        Returns:
            危急级别 Gap 列表
        """
        return self.get_gaps_by_severity(Gap.SEVERITY_CRITICAL)

    def get_warning_gaps(self) -> list[Gap]:
        """获取所有警告级别缺口

        Returns:
            警告级别 Gap 列表
        """
        return self.get_gaps_by_severity(Gap.SEVERITY_WARNING)

    def get_summary(self) -> dict[str, Any]:
        """获取缺口检测摘要统计

        Returns:
            包含各类型、各级别缺口数量的字典
        """
        summary = {
            "total": len(self._gaps),
            "by_type": {},
            "by_severity": {
                Gap.SEVERITY_CRITICAL: 0,
                Gap.SEVERITY_WARNING: 0,
                Gap.SEVERITY_INFO: 0,
            },
            "by_ward": {},
            "detection_time": self._last_detection_time.isoformat() if self._last_detection_time else None,
        }

        for gap in self._gaps:
            # 按类型统计
            if gap.gap_type not in summary["by_type"]:
                summary["by_type"][gap.gap_type] = 0
            summary["by_type"][gap.gap_type] += 1

            # 按级别统计
            if gap.severity in summary["by_severity"]:
                summary["by_severity"][gap.severity] += 1

            # 按病区统计
            if gap.ward_id not in summary["by_ward"]:
                summary["by_ward"][gap.ward_id] = 0
            summary["by_ward"][gap.ward_id] += 1

        return summary

    def to_dict(self) -> list[dict[str, Any]]:
        """将所有缺口转换为字典列表

        Returns:
            Gap 字典列表
        """
        return [gap.to_dict() for gap in self._gaps]

    def get_config(self) -> GapDetectorConfig:
        """获取当前配置

        Returns:
            GapDetectorConfig 配置对象
        """
        return self._config

    def update_config(self, config: GapDetectorConfig) -> None:
        """更新配置

        Args:
            config: 新的配置对象
        """
        self._config = config

    @staticmethod
    def load_rules_from_yaml(rules_path: str) -> Optional[GapDetectorConfig]:
        """从 YAML 文件加载规则配置（静态方法）

        Args:
            rules_path: 规则配置文件路径

        Returns:
            GapDetectorConfig 配置对象，若加载失败则返回 None
        """
        try:
            with open(rules_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if data:
                return GapDetectorConfig.from_dict(data)
        except Exception:
            pass
        return None

    @staticmethod
    def save_rules_to_yaml(config: GapDetectorConfig, rules_path: str) -> None:
        """将规则配置保存到 YAML 文件（静态方法）

        Args:
            config: 配置对象
            rules_path: 保存路径
        """
        rules_file = Path(rules_path)
        rules_file.parent.mkdir(parents=True, exist_ok=True)

        with open(rules_path, "w", encoding="utf-8") as f:
            yaml.dump(config.to_dict(), f, allow_unicode=True, default_flow_style=False)

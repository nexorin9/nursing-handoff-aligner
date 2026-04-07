"""语义缺口数据模型"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Gap:
    """语义缺口数据模型

    Attributes:
        gap_id: 缺口唯一标识
        gap_type: 缺口类型
            - time_chain_break: 时间链断裂（护理记录与医嘱时间不连续）
            - semantic_chain_break: 语义链断裂（护理记录提到的药品/检查医嘱无对应记录）
            - quantity_anomaly: 数量链异常（体征数值与药效逻辑异常）
            - transfer_gap: 转科衔接缺口
        patient_id: 患者ID
        ward_id: 病区ID
        record_time: 关联的记录时间
        description: 缺口描述
        severity: 严重级别（INFO/WARNING/CRITICAL）
        related_records: 相关记录列表（如[record_id1, record_id2]）
        related_orders: 相关医嘱列表（如[order_id1, order_id2]）
        suggestion: 处理建议
        detected_at: 检测时间
        extra: 扩展字段
    """

    gap_id: str
    gap_type: str
    patient_id: str
    ward_id: str
    record_time: datetime
    description: str
    severity: str = "INFO"
    related_records: list[str] = field(default_factory=list)
    related_orders: list[str] = field(default_factory=list)
    suggestion: Optional[str] = None
    detected_at: datetime = field(default_factory=datetime.now)
    extra: dict[str, any] = field(default_factory=dict)

    # 缺口类型常量
    TYPE_TIME_CHAIN_BREAK = "time_chain_break"
    TYPE_SEMANTIC_CHAIN_BREAK = "semantic_chain_break"
    TYPE_QUANTITY_ANOMALY = "quantity_anomaly"
    TYPE_TRANSFER_GAP = "transfer_gap"

    # 严重级别常量
    SEVERITY_INFO = "INFO"
    SEVERITY_WARNING = "WARNING"
    SEVERITY_CRITICAL = "CRITICAL"

    def __post_init__(self):
        """数据验证"""
        if not self.gap_id:
            raise ValueError("gap_id 不能为空")
        if not self.gap_type:
            raise ValueError("gap_type 不能为空")
        if not self.patient_id:
            raise ValueError("patient_id 不能为空")
        if self.gap_type not in (
            self.TYPE_TIME_CHAIN_BREAK,
            self.TYPE_SEMANTIC_CHAIN_BREAK,
            self.TYPE_QUANTITY_ANOMALY,
            self.TYPE_TRANSFER_GAP,
        ):
            raise ValueError(f"gap_type 无效: {self.gap_type}")
        if self.severity not in (self.SEVERITY_INFO, self.SEVERITY_WARNING, self.SEVERITY_CRITICAL):
            raise ValueError(f"severity 无效: {self.severity}")

    def get_gap_type_display(self) -> str:
        """获取缺口类型的中文显示"""
        type_map = {
            self.TYPE_TIME_CHAIN_BREAK: "时间链断裂",
            self.TYPE_SEMANTIC_CHAIN_BREAK: "语义链断裂",
            self.TYPE_QUANTITY_ANOMALY: "数量链异常",
            self.TYPE_TRANSFER_GAP: "转科衔接缺口",
        }
        return type_map.get(self.gap_type, self.gap_type)

    def get_severity_display(self) -> str:
        """获取严重级别的中文显示"""
        severity_map = {
            self.SEVERITY_INFO: "提示",
            self.SEVERITY_WARNING: "警告",
            self.SEVERITY_CRITICAL: "危急",
        }
        return severity_map.get(self.severity, self.severity)

    def is_critical(self) -> bool:
        """是否为危急级别"""
        return self.severity == self.SEVERITY_CRITICAL

    def is_warning(self) -> bool:
        """是否为警告级别"""
        return self.severity == self.SEVERITY_WARNING

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "gap_id": self.gap_id,
            "gap_type": self.gap_type,
            "gap_type_display": self.get_gap_type_display(),
            "patient_id": self.patient_id,
            "ward_id": self.ward_id,
            "record_time": self.record_time.isoformat() if self.record_time else None,
            "description": self.description,
            "severity": self.severity,
            "severity_display": self.get_severity_display(),
            "related_records": self.related_records,
            "related_orders": self.related_orders,
            "suggestion": self.suggestion,
            "detected_at": self.detected_at.isoformat() if self.detected_at else None,
        }

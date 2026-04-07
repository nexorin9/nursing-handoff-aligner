"""对齐结果数据模型"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from src.models.nursing_record import NursingRecord
from src.models.physician_order import PhysicianOrder


@dataclass
class AlignmentResult:
    """对齐结果数据模型

    Attributes:
        patient_id: 患者ID
        nursing_record: 对应的护理记录
        physician_orders: 对应的医嘱列表
        alignment_time: 对齐时间点
        alignment_type: 对齐类型（time_semantic/quantity/cross）
        matched_items: 匹配项列表（如{"medication": "胰岛素", "matched": true}）
        unmatched_items: 未匹配项列表（如{"medication": "头孢", "matched": false, "source": "nursing"}）
        confidence: 匹配置信度（0-1）
        notes: 备注
    """

    patient_id: str
    nursing_record: NursingRecord
    physician_orders: list[PhysicianOrder] = field(default_factory=list)
    alignment_time: Optional[datetime] = None
    alignment_type: str = "time_semantic"
    matched_items: list[dict[str, any]] = field(default_factory=list)
    unmatched_items: list[dict[str, any]] = field(default_factory=list)
    confidence: float = 1.0
    notes: Optional[str] = None

    def __post_init__(self):
        """数据验证"""
        if not self.patient_id:
            raise ValueError("patient_id 不能为空")
        if self.confidence < 0 or self.confidence > 1:
            raise ValueError(f"confidence 必须在 0-1 之间，实际值: {self.confidence}")

    def get_match_rate(self) -> float:
        """获取匹配率"""
        total = len(self.matched_items) + len(self.unmatched_items)
        if total == 0:
            return 0.0
        return len(self.matched_items) / total

    def has_unmatched(self) -> bool:
        """是否有未匹配项"""
        return len(self.unmatched_items) > 0

    def get_unmatched_count(self) -> int:
        """获取未匹配项数量"""
        return len(self.unmatched_items)

    def is_high_confidence(self) -> bool:
        """是否高置信度对齐"""
        return self.confidence >= 0.8

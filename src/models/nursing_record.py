"""护理记录数据模型"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class NursingRecord:
    """护理记录数据模型

    Attributes:
        record_id: 记录唯一标识
        patient_id: 患者ID
        ward_id: 病区ID
        bed_id: 床位号
        record_time: 记录时间
        content: 记录内容原文
        record_type: 记录类型（shift_report/bedside_note/vital_signs/intake_output/medication_admin）
        nurse_name: 护士姓名
        shift_type: 班次类型（day/evening/night）
        medications: 药品列表（如["胰岛素 20U", "头孢曲松 2g"]）
        vitals: 生命体征字典（如{"BP": "130/80", "HR": 75, "T": 36.5}）
        events: 事件列表（如["转科", "手术", "抢救"]）
        extra: 扩展字段（保留原始数据）
    """

    record_id: str
    patient_id: str
    ward_id: str
    bed_id: str
    record_time: datetime
    content: str
    record_type: str = "shift_report"
    nurse_name: Optional[str] = None
    shift_type: str = "day"
    medications: list[str] = field(default_factory=list)
    vitals: dict[str, any] = field(default_factory=dict)
    events: list[str] = field(default_factory=list)
    extra: dict[str, any] = field(default_factory=dict)

    def __post_init__(self):
        """数据验证"""
        if not self.record_id:
            raise ValueError("record_id 不能为空")
        if not self.patient_id:
            raise ValueError("patient_id 不能为空")
        if not self.ward_id:
            raise ValueError("ward_id 不能为空")

    def get_medication_names(self) -> list[str]:
        """提取药品名称列表（去重）"""
        return list(set(self.medications))

    def get_vital_signs(self) -> dict[str, any]:
        """获取生命体征字典"""
        return self.vitals.copy()

    def has_event(self, event_type: str) -> bool:
        """检查是否包含特定事件"""
        return event_type in self.events

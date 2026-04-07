"""患者数据模型"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Patient:
    """患者数据模型

    Attributes:
        patient_id: 患者唯一标识
        ward_id: 病区ID
        bed_id: 床位号
        name: 患者姓名
        gender: 性别（male/female）
        age: 年龄
        admission_time: 入院时间
        discharge_time: 出院时间（未出院为空）
        diagnosis: 诊断
        patient_type: 患者类型（inpatient/outpatient）
        extra: 扩展字段
    """

    patient_id: str
    ward_id: str
    bed_id: str
    name: str
    gender: str
    age: int
    admission_time: datetime
    discharge_time: Optional[datetime]
    diagnosis: Optional[str] = None
    patient_type: str = "inpatient"
    extra: dict[str, any] = field(default_factory=dict)

    def __post_init__(self):
        """数据验证"""
        if not self.patient_id:
            raise ValueError("patient_id 不能为空")
        if not self.ward_id:
            raise ValueError("ward_id 不能为空")
        if not self.name:
            raise ValueError("name 不能为空")
        if self.gender not in ("male", "female"):
            raise ValueError(f"gender 必须是 male 或 female，实际值: {self.gender}")
        if self.age < 0 or self.age > 150:
            raise ValueError(f"age 超出合理范围: {self.age}")

    def is_inpatient(self) -> bool:
        """是否为住院患者"""
        return self.patient_type == "inpatient"

    def is_discharged(self) -> bool:
        """是否已出院"""
        return self.discharge_time is not None

    def get_stay_days(self, reference_time: Optional[datetime] = None) -> int:
        """获取住院天数"""
        end = self.discharge_time or reference_time or datetime.now()
        delta = end - self.admission_time
        return max(1, delta.days)

    def get_ward_display(self) -> str:
        """获取病区显示名称"""
        ward_prefix_map = {
            "ICU": "重症监护室",
            "CCU": "心脏监护室",
            "NICU": "新生儿监护室",
            "MED": "内科病区",
            "SUR": "外科病区",
        }
        prefix = self.ward_id[:3].upper() if self.ward_id else ""
        return ward_prefix_map.get(prefix, self.ward_id)

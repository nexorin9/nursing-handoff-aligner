"""医生医嘱数据模型"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class PhysicianOrder:
    """医生医嘱数据模型

    Attributes:
        order_id: 医嘱唯一标识
        patient_id: 患者ID
        ward_id: 病区ID
        bed_id: 床位号
        order_time: 医嘱开立时间
        start_time: 医嘱开始执行时间
        end_time: 医嘱结束时间（长期医嘱可能为空）
        content: 医嘱内容原文
        order_type: 医嘱类型（long_term/temporary）
        medication: 药品名称
        dosage: 剂量（如 100mg）
        dosage_unit: 剂量单位（mg/ml/U等）
        frequency: 频次（qd/bid/tid/qid/prn等）
        route: 给药途径（口服/静注/皮下/外用等）
        status: 医嘱状态（pending/executed/cancelled）
        physician_name: 开立医生姓名
        extra: 扩展字段
    """

    order_id: str
    patient_id: str
    ward_id: str
    bed_id: str
    order_time: datetime
    start_time: datetime
    end_time: Optional[datetime]
    content: str
    order_type: str = "long_term"
    medication: Optional[str] = None
    dosage: Optional[str] = None
    dosage_unit: Optional[str] = None
    frequency: Optional[str] = None
    route: Optional[str] = None
    status: str = "pending"
    physician_name: Optional[str] = None
    extra: dict[str, any] = field(default_factory=dict)

    def __post_init__(self):
        """数据验证"""
        if not self.order_id:
            raise ValueError("order_id 不能为空")
        if not self.patient_id:
            raise ValueError("patient_id 不能为空")
        if not self.ward_id:
            raise ValueError("ward_id 不能为空")
        if self.order_type not in ("long_term", "temporary"):
            raise ValueError(f"order_type 必须是 long_term 或 temporary，实际值: {self.order_type}")
        if self.status not in ("pending", "executed", "cancelled"):
            raise ValueError(f"status 必须是 pending/executed/cancelled，实际值: {self.status}")

    def is_long_term(self) -> bool:
        """是否为长期医嘱"""
        return self.order_type == "long_term"

    def is_active(self) -> bool:
        """医嘱是否有效（未取消）"""
        return self.status != "cancelled"

    def get_frequency_display(self) -> str:
        """获取频次的中文显示"""
        frequency_map = {
            "qd": "每日一次",
            "bid": "每日两次",
            "tid": "每日三次",
            "qid": "每日四次",
            "prn": "必要时",
            "q12h": "每12小时一次",
            "q8h": "每8小时一次",
            "q6h": "每6小时一次",
            "qn": "每晚一次",
        }
        return frequency_map.get(self.frequency, self.frequency or "未知")

    def get_route_display(self) -> str:
        """获取给药途径的中文显示"""
        route_map = {
            "口服": "口服",
            "静注": "静脉注射",
            "皮下": "皮下注射",
            "外用": "外用",
            "吸入": "吸入",
            "舌下": "舌下含服",
        }
        return route_map.get(self.route, self.route or "未知")

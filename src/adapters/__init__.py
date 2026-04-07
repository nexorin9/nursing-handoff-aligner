"""数据适配器模块 - 统一加载护理记录、医嘱、患者数据"""
from src.adapters.base_adapter import AbstractAdapter
from src.adapters.nursing_record_adapter import NursingRecordAdapter
from src.adapters.physician_order_adapter import PhysicianOrderAdapter
from src.adapters.patient_adapter import PatientAdapter

__all__ = [
    "AbstractAdapter",
    "NursingRecordAdapter",
    "PhysicianOrderAdapter",
    "PatientAdapter",
]
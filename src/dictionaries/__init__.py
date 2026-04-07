"""医疗名词标准字典模块

提供药品名、生命体征、检查/处置项的标准化映射，支持 YAML 配置热加载。
"""

from .medication_dict import MedicationDict
from .vital_sign_dict import VitalSignDict
from .procedure_dict import ProcedureDict
from .dict_loader import DictionaryLoader

__all__ = [
    "MedicationDict",
    "VitalSignDict",
    "ProcedureDict",
    "DictionaryLoader",
]
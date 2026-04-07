"""数量链对齐与异常检测引擎

检测护理记录中的生命体征数值与医嘱剂量之间的数量逻辑异常。
例如：医嘱开胰岛素 20U，但血糖值持续偏高未见下降。

支持的体征链：
- 血糖链（blood_glucose）：胰岛素 → 血糖下降
- 血压链（blood_pressure）：降压药 → 血压下降
- 尿量链（urine_output）：利尿药 → 尿量增加
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Any
import re

from src.models.gap import Gap


# 体征类型常量
VITAL_TYPE_BLOOD_GLUCOSE = "blood_glucose"
VITAL_TYPE_BLOOD_PRESSURE = "blood_pressure"
VITAL_TYPE_URINE_OUTPUT = "urine_output"
VITAL_TYPE_BODY_TEMPERATURE = "body_temperature"
VITAL_TYPE_HEART_RATE = "heart_rate"
VITAL_TYPE_OXYGEN_SATURATION = "oxygen_saturation"


@dataclass
class VitalSignReading:
    """单条生命体征读数

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        vital_type: 体征类型
        value: 体征数值
        unit: 单位
        record_time: 记录时间
        record_id: 关联记录ID
        source: 来源（nursing_record/vital_sign_order）
    """
    patient_id: str
    ward_id: str
    vital_type: str
    value: float
    unit: str
    record_time: datetime
    record_id: str
    source: str = "nursing_record"

    @property
    def chain_key(self) -> str:
        return f"{self.patient_id}:{self.vital_type}"


@dataclass
class MedicationDose:
    """药品剂量记录

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        medication: 药品标准化名
        dosage: 剂量数值
        dosage_unit: 剂量单位
        frequency: 频次
        route: 给药途径
        order_time: 医嘱时间
        start_time: 开始时间
        end_time: 结束时间
        order_id: 医嘱ID
        status: 状态
    """
    patient_id: str
    ward_id: str
    medication: str
    dosage: float
    dosage_unit: str
    frequency: str
    route: str
    order_time: datetime
    start_time: datetime
    end_time: Optional[datetime]
    order_id: str
    status: str = "executed"


@dataclass
class QuantityChain:
    """数量链

    表示某患者某体征类型的完整数量链（体征读数序列 + 相关药品）

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        vital_type: 体征类型
        readings: 体征读数列表（按时间排序）
        medications: 相关药品列表
        chain_key: 链的唯一标识
    """
    patient_id: str
    ward_id: str
    vital_type: str
    readings: list[VitalSignReading] = field(default_factory=list)
    medications: list[MedicationDose] = field(default_factory=list)

    @property
    def chain_key(self) -> str:
        return f"{self.patient_id}:{self.vital_type}"


@dataclass
class QuantityAnomaly:
    """数量链异常

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        vital_type: 体征类型
        anomaly_type: 异常类型
            - drug_no_effect: 给药后体征无预期变化
            - opposite_effect: 体征变化与药效相反
            - sustained_abnormal: 体征持续异常
            - dose_effect_mismatch: 剂量与效果不匹配
        severity: 严重级别
        description: 异常描述
        related_medication: 相关药品
        related_readings: 相关体征读数
        time_window_start: 异常检测时间窗口起始
        time_window_end: 异常检测时间窗口结束
        expected_change: 预期变化
        actual_change: 实际变化
    """
    patient_id: str
    ward_id: str
    vital_type: str
    anomaly_type: str
    severity: str
    description: str
    related_medication: Optional[str] = None
    related_readings: list[str] = field(default_factory=list)
    time_window_start: Optional[datetime] = None
    time_window_end: Optional[datetime] = None
    expected_change: Optional[str] = None
    actual_change: Optional[str] = None

    # 异常类型常量
    ANOMALY_DRUG_NO_EFFECT = "drug_no_effect"
    ANOMALY_OPPOSITE_EFFECT = "opposite_effect"
    ANOMALY_SUSTAINED_ABNORMAL = "sustained_abnormal"
    ANOMALY_DOSE_EFFECT_MISMATCH = "dose_effect_mismatch"

    # 药品-体征效应映射
    # 格式：medication_category -> (expected_effect_on_vital, effect_direction)
    MEDICATION_EFFECTS = {
        # 胰岛素类 -> 血糖下降
        "胰岛素": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        "胰岛素注射液": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        "诺和灵": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        "甘精胰岛素": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        "门冬胰岛素": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        # 降糖药 -> 血糖下降
        "二甲双胍": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        "阿卡波糖": (VITAL_TYPE_BLOOD_GLUCOSE, "decrease"),
        # 降压药 -> 血压下降
        "硝苯地平": (VITAL_TYPE_BLOOD_PRESSURE, "decrease"),
        "氨氯地平": (VITAL_TYPE_BLOOD_PRESSURE, "decrease"),
        "贝那普利": (VITAL_TYPE_BLOOD_PRESSURE, "decrease"),
        "厄贝沙坦": (VITAL_TYPE_BLOOD_PRESSURE, "decrease"),
        "美托洛尔": (VITAL_TYPE_BLOOD_PRESSURE, "decrease"),
        "呋塞米": (VITAL_TYPE_BLOOD_PRESSURE, "decrease"),
        # 利尿药 -> 尿量增加
        "呋塞米": (VITAL_TYPE_URINE_OUTPUT, "increase"),
        "螺内酯": (VITAL_TYPE_URINE_OUTPUT, "increase"),
        "氢氯噻嗪": (VITAL_TYPE_URINE_OUTPUT, "increase"),
        # 升压药 -> 血压升高
        "多巴胺": (VITAL_TYPE_BLOOD_PRESSURE, "increase"),
        "去甲肾上腺素": (VITAL_TYPE_BLOOD_PRESSURE, "increase"),
        "肾上腺素": (VITAL_TYPE_BLOOD_PRESSURE, "increase"),
        # 降体温药 -> 体温下降
        "对乙酰氨基酚": (VITAL_TYPE_BODY_TEMPERATURE, "decrease"),
        "布洛芬": (VITAL_TYPE_BODY_TEMPERATURE, "decrease"),
        # 抗凝药 -> 防止血液凝固（不做体征监测）
        # 抗生素 -> 不直接作用体征
    }


class QuantityChainDetector:
    """数量链对齐与异常检测引擎

    检测生命体征数值与医嘱剂量之间的数量逻辑异常。

    支持的检测场景：
    1. 给药后体征无预期变化（如：胰岛素给药后血糖未下降）
    2. 体征变化与药效相反（如：降压药后血压反而升高）
    3. 体征持续异常（如：血糖持续高于阈值）
    4. 剂量与效果不匹配

    使用规则配置（config/gap_rules.yaml）进行阈值配置。
    """

    # 默认体征异常阈值
    DEFAULT_THRESHOLDS = {
        VITAL_TYPE_BLOOD_GLUCOSE: {
            "high": 11.1,  # mmol/L，空腹>11.1或随机>11.1为高血糖
            "low": 3.9,    # mmol/L，<3.9为低血糖
            "significant_change": 2.0,  # mmol/L，显著变化量
            "no_effect_window_hours": 4,  # 给药后几小时内应见效
        },
        VITAL_TYPE_BLOOD_PRESSURE: {
            "systolic_high": 140,  # mmHg，收缩压偏高
            "diastolic_high": 90,  # mmHg，舒张压偏高
            "systolic_low": 90,   # mmHg，收缩压偏低
            "diastolic_low": 60,  # mmHg，舒张压偏低
            "significant_change": 10,  # mmHg，显著变化量
            "no_effect_window_hours": 6,
        },
        VITAL_TYPE_URINE_OUTPUT: {
            "oliguria_threshold": 400,  # ml/day，<400为少尿
            "significant_change_percent": 20,  # 显著变化百分比
            "no_effect_window_hours": 8,
        },
        VITAL_TYPE_BODY_TEMPERATURE: {
            "fever_threshold": 37.5,  # ℃
            "significant_change": 0.5,  # ℃
            "no_effect_window_hours": 4,
        },
    }

    def __init__(
        self,
        thresholds: Optional[dict[str, dict[str, Any]]] = None,
        medication_effects: Optional[dict[str, tuple[str, str]]] = None
    ):
        """初始化数量链检测器

        Args:
            thresholds: 异常阈值配置，默认使用 DEFAULT_THRESHOLDS
            medication_effects: 药品-体征效应映射，默认使用 MEDICATION_EFFECTS
        """
        self._thresholds = thresholds or self.DEFAULT_THRESHOLDS.copy()
        self._medication_effects = medication_effects or QuantityAnomaly.MEDICATION_EFFECTS.copy()
        self._chains: dict[str, QuantityChain] = {}
        self._anomalies: list[QuantityAnomaly] = []

    def detect(
        self,
        nursing_records: list,
        physician_orders: list
    ) -> dict[str, QuantityChain]:
        """执行数量链异常检测

        Args:
            nursing_records: 护理记录列表（需包含 vitals 字段）
            physician_orders: 医嘱列表

        Returns:
            以 patient_id:vital_type 为键的 QuantityChain 字典
        """
        self._chains = {}
        self._anomalies = []

        # 提取体征读数
        vital_readings = self._extract_vital_readings(nursing_records)

        # 提取药品剂量
        medication_doses = self._extract_medication_doses(physician_orders)

        # 构建数量链
        self._build_chains(vital_readings, medication_doses)

        # 检测异常
        self._detect_anomalies()

        return self._chains

    def _extract_vital_readings(self, nursing_records: list) -> list[VitalSignReading]:
        """从护理记录中提取生命体征读数"""
        readings = []

        for record in nursing_records:
            vitals = record.vitals
            if not vitals:
                continue

            # 血糖提取（支持多种字段名）
            bs_value = self._parse_glucose_value(vitals)
            if bs_value is not None:
                readings.append(VitalSignReading(
                    patient_id=record.patient_id,
                    ward_id=record.ward_id,
                    vital_type=VITAL_TYPE_BLOOD_GLUCOSE,
                    value=bs_value,
                    unit="mmol/L",
                    record_time=record.record_time,
                    record_id=record.record_id,
                    source="nursing_record"
                ))

            # 血压提取
            bp_value = self._parse_bp_value(vitals)
            if bp_value is not None:
                systolic, diastolic = bp_value
                # 收缩压和舒张压都记录
                readings.append(VitalSignReading(
                    patient_id=record.patient_id,
                    ward_id=record.ward_id,
                    vital_type=VITAL_TYPE_BLOOD_PRESSURE,
                    value=systolic,
                    unit="mmHg",
                    record_time=record.record_time,
                    record_id=record.record_id,
                    source="nursing_record",
                ))
                if diastolic:
                    readings.append(VitalSignReading(
                        patient_id=record.patient_id,
                        ward_id=record.ward_id,
                        vital_type=VITAL_TYPE_BLOOD_PRESSURE,
                        value=diastolic,
                        unit="mmHg",
                        record_time=record.record_time,
                        record_id=record.record_id,
                        source="nursing_record",
                    ))

            # 体温提取
            temp_value = self._parse_temperature_value(vitals)
            if temp_value is not None:
                readings.append(VitalSignReading(
                    patient_id=record.patient_id,
                    ward_id=record.ward_id,
                    vital_type=VITAL_TYPE_BODY_TEMPERATURE,
                    value=temp_value,
                    unit="℃",
                    record_time=record.record_time,
                    record_id=record.record_id,
                    source="nursing_record"
                ))

            # 尿量提取
            urine_value = self._parse_urine_value(vitals)
            if urine_value is not None:
                readings.append(VitalSignReading(
                    patient_id=record.patient_id,
                    ward_id=record.ward_id,
                    vital_type=VITAL_TYPE_URINE_OUTPUT,
                    value=urine_value,
                    unit="ml",
                    record_time=record.record_time,
                    record_id=record.record_id,
                    source="nursing_record"
                ))

            # 心率提取
            hr_value = self._parse_hr_value(vitals)
            if hr_value is not None:
                readings.append(VitalSignReading(
                    patient_id=record.patient_id,
                    ward_id=record.ward_id,
                    vital_type=VITAL_TYPE_HEART_RATE,
                    value=hr_value,
                    unit="次/分",
                    record_time=record.record_time,
                    record_id=record.record_id,
                    source="nursing_record"
                ))

            # 血氧提取
            spo2_value = self._parse_spo2_value(vitals)
            if spo2_value is not None:
                readings.append(VitalSignReading(
                    patient_id=record.patient_id,
                    ward_id=record.ward_id,
                    vital_type=VITAL_TYPE_OXYGEN_SATURATION,
                    value=spo2_value,
                    unit="%",
                    record_time=record.record_time,
                    record_id=record.record_id,
                    source="nursing_record"
                ))

        return readings

    def _parse_glucose_value(self, vitals: dict) -> Optional[float]:
        """解析血糖值"""
        # 优先使用BS（血糖），其次是Glu（血糖英文缩写）
        for key in ["BS", "Glu", "血糖", "blood_sugar"]:
            if key in vitals:
                value = vitals[key]
                if isinstance(value, (int, float)):
                    return float(value)
                # 处理字符串格式
                if isinstance(value, str):
                    # 提取数值
                    match = re.search(r'[\d.]+', value)
                    if match:
                        return float(match.group())
        return None

    def _parse_bp_value(self, vitals: dict) -> Optional[tuple[float, Optional[float]]]:
        """解析血压值，返回 (收缩压, 舒张压)"""
        for key in ["BP", "血压", "blood_pressure"]:
            if key in vitals:
                value = vitals[key]
                if isinstance(value, str):
                    # 格式可能是 "120/80" 或 "120/80 mmHg"
                    match = re.match(r'(\d+)(?:/(\d+))?', value.replace(' ', ''))
                    if match:
                        systolic = float(match.group(1))
                        diastolic = float(match.group(2)) if match.group(2) else None
                        return (systolic, diastolic)
                elif isinstance(value, dict):
                    systolic = value.get("systolic") or value.get("收缩压") or value.get("sys")
                    diastolic = value.get("diastolic") or value.get("舒张压") or value.get("dia")
                    if systolic:
                        return (float(systolic), float(diastolic) if diastolic else None)
        return None

    def _parse_temperature_value(self, vitals: dict) -> Optional[float]:
        """解析体温值"""
        for key in ["T", "体温", "temp", "temperature"]:
            if key in vitals:
                value = vitals[key]
                if isinstance(value, (int, float)):
                    return float(value)
                if isinstance(value, str):
                    # 去除 ℃ 或其他单位
                    value = value.replace('℃', '').replace('°C', '').strip()
                    match = re.search(r'[\d.]+', value)
                    if match:
                        return float(match.group())
        return None

    def _parse_urine_value(self, vitals: dict) -> Optional[float]:
        """解析尿量值"""
        for key in ["尿量", "UOP", "urine"]:
            if key in vitals:
                value = vitals[key]
                if isinstance(value, (int, float)):
                    return float(value)
                if isinstance(value, str):
                    match = re.search(r'[\d.]+', value)
                    if match:
                        return float(match.group())
        return None

    def _parse_hr_value(self, vitals: dict) -> Optional[float]:
        """解析心率值"""
        for key in ["HR", "心率", "脉搏", "heart_rate", "pulse"]:
            if key in vitals:
                value = vitals[key]
                if isinstance(value, (int, float)):
                    return float(value)
                if isinstance(value, str):
                    match = re.search(r'[\d.]+', value)
                    if match:
                        return float(match.group())
        return None

    def _parse_spo2_value(self, vitals: dict) -> Optional[float]:
        """解析血氧值"""
        for key in ["SpO2", "血氧", "oxygen_saturation", "血氧饱和度"]:
            if key in vitals:
                value = vitals[key]
                if isinstance(value, (int, float)):
                    return float(value)
                if isinstance(value, str):
                    match = re.search(r'[\d.]+', value)
                    if match:
                        return float(match.group())
        return None

    def _extract_medication_doses(self, physician_orders: list) -> list[MedicationDose]:
        """从医嘱中提取药品剂量"""
        doses = []

        for order in physician_orders:
            if not order.medication:
                continue

            # 检查该药品是否在效应映射中
            medication_lower = order.medication.lower()
            if not any(order.medication in med or med in medication_lower
                      for med in self._medication_effects.keys()):
                continue

            dose = MedicationDose(
                patient_id=order.patient_id,
                ward_id=order.ward_id,
                medication=order.medication,
                dosage=float(order.dosage) if order.dosage else 0.0,
                dosage_unit=order.dosage_unit or "",
                frequency=order.frequency or "",
                route=order.route or "",
                order_time=order.order_time,
                start_time=order.start_time or order.order_time,
                end_time=order.end_time,
                order_id=order.order_id,
                status=order.status
            )
            doses.append(dose)

        return doses

    def _build_chains(
        self,
        vital_readings: list[VitalSignReading],
        medication_doses: list[MedicationDose]
    ) -> None:
        """构建数量链"""
        # 按患者+体征类型分组
        for reading in vital_readings:
            chain_key = reading.chain_key
            if chain_key not in self._chains:
                self._chains[chain_key] = QuantityChain(
                    patient_id=reading.patient_id,
                    ward_id=reading.ward_id,
                    vital_type=reading.vital_type
                )
            self._chains[chain_key].readings.append(reading)

        # 将药品分配到对应的链
        for dose in medication_doses:
            # 查找该药品对应的体征类型
            effect = self._find_medication_effect(dose.medication)
            if effect:
                vital_type, _ = effect
                chain_key = f"{dose.patient_id}:{vital_type}"
                if chain_key not in self._chains:
                    self._chains[chain_key] = QuantityChain(
                        patient_id=dose.patient_id,
                        ward_id=dose.ward_id,
                        vital_type=vital_type
                    )
                # 检查是否已存在该医嘱
                existing_ids = [m.order_id for m in self._chains[chain_key].medications]
                if dose.order_id not in existing_ids:
                    self._chains[chain_key].medications.append(dose)

        # 对读数按时间排序
        for chain in self._chains.values():
            chain.readings.sort(key=lambda r: r.record_time)

    def _find_medication_effect(self, medication: str) -> Optional[tuple[str, str]]:
        """查找药品对应的体征效应"""
        medication_lower = medication.lower()
        for med_key, effect in self._medication_effects.items():
            if med_key in medication or medication in med_key:
                return effect
            if med_key.lower() in medication_lower:
                return effect
        return None

    def _detect_anomalies(self) -> None:
        """检测数量链异常"""
        for chain_key, chain in self._chains.items():
            if not chain.readings:
                continue

            # 排序读数
            readings = sorted(chain.readings, key=lambda r: r.record_time)

            # 按时间窗口检测异常（需要同时有药品和读数）
            if chain.medications:
                for medication in chain.medications:
                    self._check_drug_effect(chain, medication, readings)

            # 检测持续异常（只需要读数，不需要药品）
            self._check_sustained_abnormal(chain, readings)

    def _check_drug_effect(
        self,
        chain: QuantityChain,
        medication: MedicationDose,
        readings: list[VitalSignReading]
    ) -> None:
        """检查药品效果"""
        effect = self._find_medication_effect(medication.medication)
        if not effect:
            return

        vital_type, expected_direction = effect

        # 获取时间窗口内的读数
        window_start = medication.start_time
        window_end = window_start + timedelta(
            hours=self._get_threshold(vital_type, "no_effect_window_hours", 4)
        )

        # 找给药前后的读数
        before_readings = [r for r in readings if r.record_time < window_start]
        after_readings = [r for r in readings
                         if window_start <= r.record_time <= window_end]

        if not before_readings or not after_readings:
            return

        # 取最近一次给药前读数和窗口内最后一次读数
        before_value = before_readings[-1].value
        after_value = after_readings[-1].value

        # 计算变化量
        change = after_value - before_value
        threshold = self._get_threshold(vital_type, "significant_change", 2.0)

        # 检查是否符合预期：先检查方向是否相反，再检查是否有显著变化
        if (expected_direction == "decrease" and change > 0) or \
           (expected_direction == "increase" and change < 0):
            # 变化方向相反（更严重）
            self._anomalies.append(QuantityAnomaly(
                patient_id=chain.patient_id,
                ward_id=chain.ward_id,
                vital_type=vital_type,
                anomaly_type=QuantityAnomaly.ANOMALY_OPPOSITE_EFFECT,
                severity=self._calculate_severity(
                    chain.patient_id, vital_type, medication.medication,
                    expected_direction, change, before_value
                ),
                description=(
                    f"药品「{medication.medication}」给药后{chain.vital_type}变化与预期相反。"
                    f"给药前={before_value}{self._get_unit(vital_type)}，"
                    f"给药后={after_value}{self._get_unit(vital_type)}，"
                    f"预期{'下降' if expected_direction == 'decrease' else '上升'}，实际{'上升' if change > 0 else '下降'}。"
                ),
                related_medication=medication.medication,
                related_readings=[r.record_id for r in [before_readings[-1], after_readings[-1]]],
                time_window_start=window_start,
                time_window_end=window_end,
                expected_change=f"{'下降' if expected_direction == 'decrease' else '上升'}",
                actual_change=f"{'下降' if change < 0 else '上升'} {abs(change):.2f}{self._get_unit(vital_type)}"
            ))
        elif abs(change) < threshold:
            # 无显著变化
            self._anomalies.append(QuantityAnomaly(
                patient_id=chain.patient_id,
                ward_id=chain.ward_id,
                vital_type=vital_type,
                anomaly_type=QuantityAnomaly.ANOMALY_DRUG_NO_EFFECT,
                severity=self._calculate_severity(
                    chain.patient_id, vital_type, medication.medication,
                    expected_direction, change, before_value
                ),
                description=(
                    f"药品「{medication.medication}」给药后{chain.vital_type}无显著变化。"
                    f"给药前={before_value}{self._get_unit(vital_type)}，"
                    f"给药后={after_value}{self._get_unit(vital_type)}，"
                    f"变化={change:.2f}{self._get_unit(vital_type)}。"
                ),
                related_medication=medication.medication,
                related_readings=[r.record_id for r in [before_readings[-1], after_readings[-1]]],
                time_window_start=window_start,
                time_window_end=window_end,
                expected_change=f"{'下降' if expected_direction == 'decrease' else '上升'} > {threshold}{self._get_unit(vital_type)}",
                actual_change=f"{'下降' if change < 0 else ('上升' if change > 0 else '无变化')} {abs(change):.2f}{self._get_unit(vital_type)}"
            ))

    def _check_sustained_abnormal(
        self,
        chain: QuantityChain,
        readings: list[VitalSignReading]
    ) -> None:
        """检查持续异常"""
        if len(readings) < 3:
            return

        vital_type = chain.vital_type
        threshold_config = self._thresholds.get(vital_type, {})

        # 获取异常阈值
        if vital_type == VITAL_TYPE_BLOOD_GLUCOSE:
            high_threshold = threshold_config.get("high", 11.1)
            # 检查是否连续多次高于阈值
            high_readings = [r for r in readings if r.value > high_threshold]
            if len(high_readings) >= 3:
                # 检查是否连续（最后3次）
                last_three = readings[-3:]
                if all(r.value > high_threshold for r in last_three):
                    self._anomalies.append(QuantityAnomaly(
                        patient_id=chain.patient_id,
                        ward_id=chain.ward_id,
                        vital_type=vital_type,
                        anomaly_type=QuantityAnomaly.ANOMALY_SUSTAINED_ABNORMAL,
                        severity=self._calculate_sustained_severity(
                            chain.patient_id, vital_type, last_three
                        ),
                        description=(
                            f"血糖持续异常：最近3次检测均高于高血糖阈值 {high_threshold} mmol/L。"
                            f"分别为：{', '.join(f'{r.value} mmol/L' for r in last_three)}。"
                        ),
                        related_readings=[r.record_id for r in last_three],
                        time_window_start=last_three[0].record_time,
                        time_window_end=last_three[-1].record_time,
                        expected_change=f"血糖应降至 {high_threshold} mmol/L 以下",
                        actual_change=f"持续偏高，最高达 {max(r.value for r in last_three)} mmol/L"
                    ))

        elif vital_type == VITAL_TYPE_BLOOD_PRESSURE:
            systolic_high = threshold_config.get("systolic_high", 140)
            # 检查收缩压持续偏高
            systolic_readings = [r for r in readings if r.value > systolic_high]
            if len(systolic_readings) >= 3:
                last_three = readings[-3:]
                if all(r.value > systolic_high for r in last_three):
                    self._anomalies.append(QuantityAnomaly(
                        patient_id=chain.patient_id,
                        ward_id=chain.ward_id,
                        vital_type=vital_type,
                        anomaly_type=QuantityAnomaly.ANOMALY_SUSTAINED_ABNORMAL,
                        severity=self._calculate_sustained_severity(
                            chain.patient_id, vital_type, last_three
                        ),
                        description=(
                            f"血压持续异常：最近3次检测收缩压均高于 {systolic_high} mmHg。"
                            f"分别为：{', '.join(f'{r.value} mmHg' for r in last_three)}。"
                        ),
                        related_readings=[r.record_id for r in last_three],
                        time_window_start=last_three[0].record_time,
                        time_window_end=last_three[-1].record_time,
                        expected_change=f"收缩压应降至 {systolic_high} mmHg 以下",
                        actual_change=f"持续偏高"
                    ))

    def _calculate_severity(
        self,
        patient_id: str,
        vital_type: str,
        medication: str,
        expected_direction: str,
        actual_change: float,
        before_value: float
    ) -> str:
        """计算异常严重级别"""
        # 高危药品效果缺失更严重
        high_risk_meds = ["胰岛素", "硝苯地平", "多巴胺", "去甲肾上腺素"]
        is_high_risk = any(med in medication for med in high_risk_meds)

        # 低血糖/低血压更危险
        if vital_type == VITAL_TYPE_BLOOD_GLUCOSE:
            if before_value < 3.9:  # 低血糖阈值
                return Gap.SEVERITY_CRITICAL
            if is_high_risk:
                return Gap.SEVERITY_WARNING
        elif vital_type == VITAL_TYPE_BLOOD_PRESSURE:
            if before_value < 90:  # 低血压阈值
                return Gap.SEVERITY_CRITICAL
            if is_high_risk:
                return Gap.SEVERITY_WARNING

        return Gap.SEVERITY_INFO

    def _calculate_sustained_severity(
        self,
        patient_id: str,
        vital_type: str,
        readings: list[VitalSignReading]
    ) -> str:
        """计算持续异常的严重级别"""
        values = [r.value for r in readings]

        if vital_type == VITAL_TYPE_BLOOD_GLUCOSE:
            max_val = max(values)
            if max_val > 16.7:  # 严重高血糖
                return Gap.SEVERITY_CRITICAL
            elif max_val > 13.9:  # 明显高血糖
                return Gap.SEVERITY_WARNING
            return Gap.SEVERITY_INFO
        elif vital_type == VITAL_TYPE_BLOOD_PRESSURE:
            max_val = max(values)
            if max_val > 180:  # 高血压急症
                return Gap.SEVERITY_CRITICAL
            elif max_val > 160:
                return Gap.SEVERITY_WARNING
            return Gap.SEVERITY_INFO

        return Gap.SEVERITY_INFO

    def _get_threshold(self, vital_type: str, key: str, default: Any) -> Any:
        """获取体征阈值配置"""
        return self._thresholds.get(vital_type, {}).get(key, default)

    def _get_unit(self, vital_type: str) -> str:
        """获取体征单位"""
        units = {
            VITAL_TYPE_BLOOD_GLUCOSE: "mmol/L",
            VITAL_TYPE_BLOOD_PRESSURE: "mmHg",
            VITAL_TYPE_URINE_OUTPUT: "ml",
            VITAL_TYPE_BODY_TEMPERATURE: "℃",
            VITAL_TYPE_HEART_RATE: "次/分",
            VITAL_TYPE_OXYGEN_SATURATION: "%",
        }
        return units.get(vital_type, "")

    def get_chains(self) -> dict[str, QuantityChain]:
        """获取所有数量链"""
        return self._chains.copy()

    def get_chain(self, patient_id: str, vital_type: str) -> Optional[QuantityChain]:
        """获取指定患者指定体征的数量链"""
        return self._chains.get(f"{patient_id}:{vital_type}")

    def get_anomalies(self) -> list[QuantityAnomaly]:
        """获取检测到的异常列表"""
        return self._anomalies.copy()

    def to_gaps(self) -> list[Gap]:
        """将数量链异常转换为 Gap 对象列表"""
        gaps = []

        for anomaly in self._anomalies:
            gap = Gap(
                gap_id=f"quantity_{anomaly.patient_id}_{anomaly.vital_type}_{anomaly.anomaly_type}",
                gap_type=Gap.TYPE_QUANTITY_ANOMALY,
                patient_id=anomaly.patient_id,
                ward_id=anomaly.ward_id,
                record_time=anomaly.time_window_end or datetime.now(),
                description=anomaly.description,
                severity=anomaly.severity,
                related_records=anomaly.related_readings,
                related_orders=[],  # TODO: 需要从 medication 获取
                suggestion=self._generate_suggestion(anomaly)
            )
            gaps.append(gap)

        return gaps

    def _generate_suggestion(self, anomaly: QuantityAnomaly) -> str:
        """生成处理建议"""
        if anomaly.anomaly_type == QuantityAnomaly.ANOMALY_DRUG_NO_EFFECT:
            return (
                f"药品「{anomaly.related_medication}」给药后{anomaly.vital_type}无预期效果，"
                f"请核查：1)药品剂量是否足够；2)给药时间和方式是否正确；3)是否存在药物相互作用；"
                f"4)是否需要调整治疗方案。如患者情况紧急，请立即联系管床医生。"
            )
        elif anomaly.anomaly_type == QuantityAnomaly.ANOMALY_OPPOSITE_EFFECT:
            return (
                f"药品「{anomaly.related_medication}」给药后{anomaly.vital_type}变化与预期相反，"
                f"可能存在：1)药品过敏或不耐受；2)剂量过大/过小；3)继发性疾病影响。"
                f"请立即上报管床医生，密切监测患者生命体征变化。"
            )
        elif anomaly.anomaly_type == QuantityAnomaly.ANOMALY_SUSTAINED_ABNORMAL:
            return (
                f"{anomaly.vital_type}持续异常，请关注：1)当前治疗方案是否需要调整；"
                f"2)是否存在未发现的病因；3)患者依从性如何。"
                f"建议完善相关检查并与管床医生沟通治疗方案。"
            )
        return "请密切监测患者生命体征变化，必要时联系管床医生调整治疗方案。"

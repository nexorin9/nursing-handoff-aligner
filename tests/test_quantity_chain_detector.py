"""数量链对齐与异常检测单元测试"""
from datetime import datetime, timedelta

import pytest

from src.alignment.quantity_chain_detector import (
    QuantityChainDetector,
    QuantityChain,
    QuantityAnomaly,
    VitalSignReading,
    MedicationDose,
    VITAL_TYPE_BLOOD_GLUCOSE,
    VITAL_TYPE_BLOOD_PRESSURE,
    VITAL_TYPE_BODY_TEMPERATURE,
)
from src.models.nursing_record import NursingRecord
from src.models.physician_order import PhysicianOrder
from src.models.gap import Gap


class TestQuantityChainDetector:
    """QuantityChainDetector 测试类"""

    @pytest.fixture
    def detector(self) -> QuantityChainDetector:
        """创建 QuantityChainDetector 实例"""
        return QuantityChainDetector()

    @pytest.fixture
    def sample_nursing_records(self) -> list[NursingRecord]:
        """创建示例护理记录"""
        base_time = datetime(2024, 1, 15, 8, 0)
        return [
            # P001: 胰岛素给药前后血糖记录
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=base_time,
                content="血糖检测",
                record_type="vital_signs",
                vitals={"BS": 12.5},  # 给药前高血糖
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=base_time + timedelta(hours=2),
                content="胰岛素给药后血糖",
                record_type="vital_signs",
                vitals={"BS": 12.0},  # 给药后2小时，血糖无显著下降（异常）
            ),
            NursingRecord(
                record_id="NR003",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=base_time + timedelta(hours=4),
                content="继续监测血糖",
                record_type="vital_signs",
                vitals={"BS": 11.8},  # 给药后4小时，仍无显著下降
            ),
            # P002: 正常血糖下降案例
            NursingRecord(
                record_id="NR004",
                patient_id="P002",
                ward_id="ICU",
                bed_id="02",
                record_time=base_time,
                content="血糖检测",
                record_type="vital_signs",
                vitals={"BS": 10.0},
            ),
            NursingRecord(
                record_id="NR005",
                patient_id="P002",
                ward_id="ICU",
                bed_id="02",
                record_time=base_time + timedelta(hours=4),
                content="胰岛素给药后血糖",
                record_type="vital_signs",
                vitals={"BS": 7.5},  # 显著下降（正常）
            ),
            # P003: 持续高血糖
            NursingRecord(
                record_id="NR006",
                patient_id="P003",
                ward_id="MED",
                bed_id="03",
                record_time=base_time,
                content="血糖",
                record_type="vital_signs",
                vitals={"BS": 14.5},
            ),
            NursingRecord(
                record_id="NR007",
                patient_id="P003",
                ward_id="MED",
                bed_id="03",
                record_time=base_time + timedelta(hours=4),
                content="血糖",
                record_type="vital_signs",
                vitals={"BS": 15.2},
            ),
            NursingRecord(
                record_id="NR008",
                patient_id="P003",
                ward_id="MED",
                bed_id="03",
                record_time=base_time + timedelta(hours=8),
                content="血糖",
                record_type="vital_signs",
                vitals={"BS": 14.8},
            ),
        ]

    @pytest.fixture
    def sample_physician_orders(self) -> list[PhysicianOrder]:
        """创建示例医嘱"""
        base_time = datetime(2024, 1, 15, 8, 0)
        return [
            # P001: 胰岛素医嘱（给药后血糖应下降但未下降）
            PhysicianOrder(
                order_id="PO001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                order_time=base_time,
                start_time=base_time,
                end_time=None,
                content="胰岛素 20U 皮下注射 qd",
                order_type="long_term",
                medication="胰岛素",
                dosage="20",
                dosage_unit="U",
                frequency="qd",
                route="皮下",
                status="executed",
                physician_name="赵医生",
            ),
            # P002: 正常胰岛素医嘱
            PhysicianOrder(
                order_id="PO002",
                patient_id="P002",
                ward_id="ICU",
                bed_id="02",
                order_time=base_time,
                start_time=base_time,
                end_time=None,
                content="胰岛素 10U 皮下注射 qd",
                order_type="long_term",
                medication="胰岛素",
                dosage="10",
                dosage_unit="U",
                frequency="qd",
                route="皮下",
                status="executed",
                physician_name="赵医生",
            ),
            # P003: 无对应医嘱的高血糖（持续异常）
        ]

    def test_detect_basic(
        self,
        detector: QuantityChainDetector,
        sample_nursing_records,
        sample_physician_orders
    ):
        """测试基本检测功能"""
        chains = detector.detect(sample_nursing_records, sample_physician_orders)

        # P001 应该有血糖链
        p001_glucose_chain = detector.get_chain("P001", VITAL_TYPE_BLOOD_GLUCOSE)
        assert p001_glucose_chain is not None
        assert len(p001_glucose_chain.readings) == 3
        assert len(p001_glucose_chain.medications) == 1

        # P002 也应该有血糖链
        p002_chain = detector.get_chain("P002", VITAL_TYPE_BLOOD_GLUCOSE)
        assert p002_chain is not None

        # P003 没有医嘱但有读数
        p003_chain = detector.get_chain("P003", VITAL_TYPE_BLOOD_GLUCOSE)
        assert p003_chain is not None
        assert len(p003_chain.medications) == 0  # 无医嘱

    def test_drug_no_effect_detection(
        self,
        detector: QuantityChainDetector,
        sample_nursing_records,
        sample_physician_orders
    ):
        """测试"给药后无效果"异常检测"""
        chains = detector.detect(sample_nursing_records, sample_physician_orders)
        anomalies = detector.get_anomalies()

        # P001 的胰岛素给药后血糖无显著下降，应被检测为异常
        glucose_anomalies = [
            a for a in anomalies
            if a.vital_type == VITAL_TYPE_BLOOD_GLUCOSE and
               a.patient_id == "P001"
        ]

        assert len(glucose_anomalies) > 0
        # 应该检测到 drug_no_effect 或 sustained_abnormal
        anomaly_types = [a.anomaly_type for a in glucose_anomalies]
        assert QuantityAnomaly.ANOMALY_DRUG_NO_EFFECT in anomaly_types or \
               QuantityAnomaly.ANOMALY_SUSTAINED_ABNORMAL in anomaly_types

    def test_sustained_abnormal_detection(
        self,
        detector: QuantityChainDetector,
        sample_nursing_records,
        sample_physician_orders
    ):
        """测试"持续异常"检测"""
        chains = detector.detect(sample_nursing_records, sample_physician_orders)
        anomalies = detector.get_anomalies()

        # P003 持续高血糖应被检测
        p003_anomalies = [
            a for a in anomalies
            if a.patient_id == "P003" and
               a.anomaly_type == QuantityAnomaly.ANOMALY_SUSTAINED_ABNORMAL
        ]

        assert len(p003_anomalies) > 0

    def test_to_gaps(
        self,
        detector: QuantityChainDetector,
        sample_nursing_records,
        sample_physician_orders
    ):
        """测试转换为 Gap 对象"""
        detector.detect(sample_nursing_records, sample_physician_orders)
        gaps = detector.to_gaps()

        assert len(gaps) > 0
        for gap in gaps:
            assert isinstance(gap, Gap)
            assert gap.gap_type == Gap.TYPE_QUANTITY_ANOMALY
            assert gap.patient_id in ("P001", "P002", "P003")
            assert gap.severity in (Gap.SEVERITY_INFO, Gap.SEVERITY_WARNING, Gap.SEVERITY_CRITICAL)

    def test_parse_glucose_value(self, detector: QuantityChainDetector):
        """测试血糖值解析"""
        # 数值类型
        assert detector._parse_glucose_value({"BS": 8.5}) == 8.5

        # 字符串类型
        assert detector._parse_glucose_value({"BS": "8.5"}) == 8.5
        assert detector._parse_glucose_value({"BS": "8.5 mmol/L"}) == 8.5

        # 其他字段名
        assert detector._parse_glucose_value({"血糖": "10.0"}) == 10.0

    def test_parse_bp_value(self, detector: QuantityChainDetector):
        """测试血压值解析"""
        # 字符串格式
        result = detector._parse_bp_value({"BP": "120/80"})
        assert result == (120.0, 80.0)

        result = detector._parse_bp_value({"血压": "140/90 mmHg"})
        assert result == (140.0, 90.0)

        # 字典格式
        result = detector._parse_bp_value({"BP": {"systolic": 130, "diastolic": 85}})
        assert result == (130.0, 85.0)

    def test_parse_temperature_value(self, detector: QuantityChainDetector):
        """测试体温值解析"""
        assert detector._parse_temperature_value({"T": 36.8}) == 36.8
        assert detector._parse_temperature_value({"体温": "37.5℃"}) == 37.5
        assert detector._parse_temperature_value({"temp": "38.2°C"}) == 38.2

    def test_empty_records(self, detector: QuantityChainDetector):
        """测试空记录"""
        chains = detector.detect([], [])
        assert chains == {}
        anomalies = detector.get_anomalies()
        assert anomalies == []

    def test_no_medication_orders(self, detector: QuantityChainDetector):
        """测试只有体征记录但无对应医嘱"""
        records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 8, 0),
                content="血糖",
                vitals={"BS": 15.0},
            )
        ]

        chains = detector.detect(records, [])

        # 仍有数量链，但没有药品
        chain = detector.get_chain("P001", VITAL_TYPE_BLOOD_GLUCOSE)
        assert chain is not None
        assert len(chain.medications) == 0
        assert len(chain.readings) == 1

    def test_custom_thresholds(self):
        """测试自定义阈值"""
        custom_thresholds = {
            VITAL_TYPE_BLOOD_GLUCOSE: {
                "high": 10.0,  # 更严格的高血糖阈值
                "low": 3.0,
                "significant_change": 1.5,
                "no_effect_window_hours": 3,  # 使用3小时窗口
            }
        }
        detector = QuantityChainDetector(thresholds=custom_thresholds)

        # 使用自定义阈值检测：给药前血糖9.0，给药后血糖反而升高到9.5（方向相反）
        # 注意：第一个读数在给药之前，以便有"给药前"参考值
        records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 7, 0),  # 给药前
                content="血糖",
                vitals={"BS": 9.0},
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 10, 0),  # 给药后
                content="血糖",
                vitals={"BS": 9.5},  # 升高了，方向相反
            ),
        ]

        orders = [
            PhysicianOrder(
                order_id="PO001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                order_time=datetime(2024, 1, 15, 8, 0),
                start_time=datetime(2024, 1, 15, 8, 0),
                end_time=None,
                content="胰岛素 20U",
                order_type="long_term",
                medication="胰岛素",
                dosage="20",
                dosage_unit="U",
                frequency="qd",
                status="executed",
            )
        ]

        chains = detector.detect(records, orders)
        anomalies = detector.get_anomalies()

        # 胰岛素给药后血糖反而升高，应产生效果相反异常
        assert len(anomalies) > 0

    def test_opposite_effect_detection(self):
        """测试"效果相反"异常检测"""
        detector = QuantityChainDetector()

        # 降压药给药后血压反而升高（第一个读数在给药前）
        records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 7, 0),  # 给药前
                content="血压",
                vitals={"BP": "150/95"},
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 12, 0),  # 给药后
                content="血压",
                vitals={"BP": "160/100"},  # 反而升高了
            ),
        ]

        orders = [
            PhysicianOrder(
                order_id="PO001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                order_time=datetime(2024, 1, 15, 8, 0),
                start_time=datetime(2024, 1, 15, 8, 0),
                end_time=None,
                content="硝苯地平 10mg",
                order_type="long_term",
                medication="硝苯地平",
                dosage="10",
                dosage_unit="mg",
                frequency="qd",
                status="executed",
            )
        ]

        chains = detector.detect(records, orders)
        anomalies = detector.get_anomalies()

        # 应该检测到效果相反的异常
        opposite_anomalies = [
            a for a in anomalies
            if a.anomaly_type == QuantityAnomaly.ANOMALY_OPPOSITE_EFFECT
        ]
        assert len(opposite_anomalies) > 0


class TestQuantityChainDetectorEdgeCases:
    """边界情况测试"""

    def test_malformed_vitals(self):
        """测试格式错误的体征数据"""
        detector = QuantityChainDetector()

        # 空字典
        assert detector._parse_glucose_value({}) is None
        assert detector._parse_bp_value({}) is None
        assert detector._parse_temperature_value({}) is None

        # 非法值
        assert detector._parse_glucose_value({"BS": "abc"}) is None
        assert detector._parse_bp_value({"BP": "invalid"}) is None

    def test_very_large_or_small_values(self):
        """测试极端值"""
        detector = QuantityChainDetector()

        # 极端血糖值
        assert detector._parse_glucose_value({"BS": 50.0}) == 50.0
        assert detector._parse_glucose_value({"BS": 1.0}) == 1.0

        # 极端血压值
        result = detector._parse_bp_value({"BP": "250/150"})
        assert result == (250.0, 150.0)

    def test_multiple_medications_same_vital(self):
        """测试同一体征多种药品"""
        detector = QuantityChainDetector()

        records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 8, 0),
                content="血糖",
                vitals={"BS": 12.0},
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 16, 0),
                content="血糖",
                vitals={"BS": 11.5},
            ),
        ]

        orders = [
            PhysicianOrder(
                order_id="PO001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                order_time=datetime(2024, 1, 15, 8, 0),
                start_time=datetime(2024, 1, 15, 8, 0),
                end_time=None,
                content="胰岛素 20U",
                order_type="long_term",
                medication="胰岛素",
                dosage="20",
                dosage_unit="U",
                frequency="qd",
                status="executed",
            ),
            PhysicianOrder(
                order_id="PO002",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                order_time=datetime(2024, 1, 15, 14, 0),
                start_time=datetime(2024, 1, 15, 14, 0),
                end_time=None,
                content="二甲双胍 500mg",
                order_type="long_term",
                medication="二甲双胍",
                dosage="500",
                dosage_unit="mg",
                frequency="bid",
                status="executed",
            ),
        ]

        chains = detector.detect(records, orders)
        chain = detector.get_chain("P001", VITAL_TYPE_BLOOD_GLUCOSE)

        # 两条医嘱都应该在链中
        assert len(chain.medications) == 2

    def test_insulin_high_risk_severity(self):
        """测试胰岛素高危药品严重性"""
        detector = QuantityChainDetector()

        # 创建一个低血糖患者使用胰岛素（更危险）
        # 第一个读数在给药前
        records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 7, 0),  # 给药前
                content="血糖偏低",
                vitals={"BS": 3.5},  # 已经是低血糖
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                record_time=datetime(2024, 1, 15, 11, 0),  # 给药后3小时
                content="血糖",
                vitals={"BS": 3.2},  # 还在下降
            ),
        ]

        orders = [
            PhysicianOrder(
                order_id="PO001",
                patient_id="P001",
                ward_id="ICU",
                bed_id="01",
                order_time=datetime(2024, 1, 15, 8, 0),
                start_time=datetime(2024, 1, 15, 8, 0),
                end_time=None,
                content="胰岛素 20U",
                order_type="long_term",
                medication="胰岛素",
                dosage="20",
                dosage_unit="U",
                frequency="qd",
                status="executed",
            )
        ]

        chains = detector.detect(records, orders)
        anomalies = detector.get_anomalies()

        # 低血糖患者使用胰岛素无效果应该是 CRITICAL
        critical_anomalies = [
            a for a in anomalies
            if a.severity == Gap.SEVERITY_CRITICAL
        ]
        assert len(critical_anomalies) > 0

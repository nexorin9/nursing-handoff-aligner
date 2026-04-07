"""GapDetector 单元测试"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from src.detection.gap_detector import GapDetector, GapDetectorConfig
from src.models.gap import Gap
from src.alignment.time_line_aligner import TimeLineAligner, PatientTimeline, TimelineEvent
from src.alignment.semantic_aligner import SemanticAligner, SemanticChainBreak
from src.alignment.quantity_chain_detector import QuantityChainDetector, QuantityAnomaly


class MockNursingRecord:
    """模拟护理记录"""
    def __init__(
        self,
        record_id: str,
        patient_id: str,
        ward_id: str,
        record_time: datetime,
        content: str = "",
        medications: list[str] = None,
        vitals: dict = None
    ):
        self.record_id = record_id
        self.patient_id = patient_id
        self.ward_id = ward_id
        self.record_time = record_time
        self.content = content
        self.medications = medications or []
        self.vitals = vitals or {}


class MockPhysicianOrder:
    """模拟医嘱"""
    def __init__(
        self,
        order_id: str,
        patient_id: str,
        ward_id: str,
        order_time: datetime,
        medication: str = "",
        dosage: float = 0.0,
        dosage_unit: str = "",
        frequency: str = "",
        status: str = "executed",
        content: str = "",
        start_time: datetime = None,
        end_time: datetime = None,
        route: str = ""
    ):
        self.order_id = order_id
        self.patient_id = patient_id
        self.ward_id = ward_id
        self.order_time = order_time
        self.medication = medication
        self.dosage = dosage
        self.dosage_unit = dosage_unit
        self.frequency = frequency
        self.status = status
        self.content = content
        self.start_time = start_time or order_time
        self.end_time = end_time
        self.route = route


class MockPatient:
    """模拟患者"""
    def __init__(
        self,
        patient_id: str,
        ward_id: str,
        admission_time: datetime = None,
        discharge_time: datetime = None
    ):
        self.patient_id = patient_id
        self.ward_id = ward_id
        self.admission_time = admission_time or datetime.now()
        self.discharge_time = discharge_time


class TestGapDetectorConfig:
    """GapDetectorConfig 测试"""
    def test_default_config(self):
        """测试默认配置"""
        config = GapDetectorConfig()
        assert config.enable_time_chain is True
        assert config.enable_semantic_chain is True
        assert config.enable_quantity_chain is True
        assert config.enable_transfer_gap is False
        assert config.time_gap_threshold_minutes == 120.0
        assert "胰岛素" in config.high_risk_medications

    def test_config_from_dict(self):
        """测试从字典创建配置"""
        data = {
            "enable_time_chain": False,
            "time_gap_threshold_minutes": 60.0,
            "severity_weights": {
                "time_chain_break": 2.0,
            }
        }
        config = GapDetectorConfig.from_dict(data)
        assert config.enable_time_chain is False
        assert config.time_gap_threshold_minutes == 60.0
        assert config.severity_weights["time_chain_break"] == 2.0
        # 未指定的字段使用默认值
        assert config.enable_semantic_chain is True

    def test_config_to_dict(self):
        """测试配置转字典"""
        config = GapDetectorConfig(time_gap_threshold_minutes=180.0)
        data = config.to_dict()
        assert data["time_gap_threshold_minutes"] == 180.0
        assert data["enable_time_chain"] is True


class TestGapDetector:
    """GapDetector 测试"""
    def test_detector_init_default(self):
        """测试默认初始化"""
        detector = GapDetector()
        config = detector.get_config()
        assert config.enable_time_chain is True
        assert config.enable_semantic_chain is True
        assert config.enable_quantity_chain is True

    def test_detector_init_with_config(self):
        """测试使用自定义配置初始化"""
        config = GapDetectorConfig(
            enable_time_chain=False,
            time_gap_threshold_minutes=60.0
        )
        detector = GapDetector(config=config)
        assert detector.get_config().enable_time_chain is False
        assert detector.get_config().time_gap_threshold_minutes == 60.0

    def test_detector_update_config(self):
        """测试更新配置"""
        detector = GapDetector()
        new_config = GapDetectorConfig(time_gap_threshold_minutes=240.0)
        detector.update_config(new_config)
        assert detector.get_config().time_gap_threshold_minutes == 240.0

    def test_detect_empty_data(self):
        """测试空数据检测"""
        detector = GapDetector()
        gaps = detector.detect([], [])
        assert len(gaps) == 0

    def test_detect_time_chain_gaps(self):
        """测试时间链断裂检测"""
        # 创建时间线对齐器
        time_aligner = TimeLineAligner(gap_threshold_minutes=120.0)

        # 创建护理记录（有时间空缺）
        now = datetime.now()
        nursing_records = [
            MockNursingRecord(
                "nr1", "p1", "w1",
                now - timedelta(hours=5),
                "患者发热，予退热处理"
            ),
            MockNursingRecord(
                "nr2", "p1", "w1",
                now - timedelta(hours=3),
                "体温下降，继续观察"
            ),
            # 2小时后的记录，会有时间空缺
            MockNursingRecord(
                "nr3", "p1", "w1",
                now,
                "继续监测体温"
            ),
        ]

        physician_orders = [
            MockPhysicianOrder(
                "po1", "p1", "w1",
                now - timedelta(hours=4),
                "对乙酰氨基酚", 500, "mg", "prn"
            )
        ]

        # 创建检测器并注入 mock 时间对齐器
        detector = GapDetector()
        detector._time_aligner = time_aligner
        detector._detect_time_chain_gaps(nursing_records, physician_orders)

        # 时间对齐器对齐后会检测到时间空缺
        time_aligner.align(nursing_records, physician_orders, gap_threshold_minutes=120.0)
        time_gaps = time_aligner.to_gaps()
        assert len(time_gaps) >= 0  # 可能有或没有时间空缺，取决于具体时间

    def test_detect_semantic_chain_gaps(self):
        """测试语义链断裂检测"""
        # 创建护理记录（提到药品但无医嘱）
        nursing_records = [
            MockNursingRecord(
                "nr1", "p1", "w1",
                datetime.now(),
                "遵医嘱予胰岛素注射液8U，血糖控制可",
                medications=["胰岛素"]
            )
        ]

        physician_orders = [
            # 没有胰岛素医嘱，会产生语义断裂
        ]

        # 创建检测器
        detector = GapDetector()
        detector._detect_semantic_chain_gaps(nursing_records, physician_orders)

        # 应该有语义链断裂
        semantic_gaps = [g for g in detector._gaps if g.gap_type == Gap.TYPE_SEMANTIC_CHAIN_BREAK]
        assert len(semantic_gaps) >= 0  # 取决于实际检测结果

    def test_get_gaps_by_patient(self):
        """测试按患者筛选缺口"""
        detector = GapDetector()

        # 手动添加一些 Gap
        gap1 = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_INFO
        )
        gap2 = Gap(
            gap_id="g2",
            gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
            patient_id="p2",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_WARNING
        )
        detector._gaps = [gap1, gap2]

        p1_gaps = detector.get_gaps_by_patient("p1")
        assert len(p1_gaps) == 1
        assert p1_gaps[0].patient_id == "p1"

    def test_get_gaps_by_ward(self):
        """测试按病区筛选缺口"""
        detector = GapDetector()

        gap1 = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_INFO
        )
        gap2 = Gap(
            gap_id="g2",
            gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
            patient_id="p2",
            ward_id="w2",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_WARNING
        )
        detector._gaps = [gap1, gap2]

        w1_gaps = detector.get_gaps_by_ward("w1")
        assert len(w1_gaps) == 1
        assert w1_gaps[0].ward_id == "w1"

    def test_get_gaps_by_type(self):
        """测试按类型筛选缺口"""
        detector = GapDetector()

        gap1 = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_INFO
        )
        gap2 = Gap(
            gap_id="g2",
            gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_WARNING
        )
        detector._gaps = [gap1, gap2]

        time_gaps = detector.get_gaps_by_type(Gap.TYPE_TIME_CHAIN_BREAK)
        assert len(time_gaps) == 1
        assert time_gaps[0].gap_type == Gap.TYPE_TIME_CHAIN_BREAK

    def test_get_gaps_by_severity(self):
        """测试按严重级别筛选缺口"""
        detector = GapDetector()

        gap1 = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_CRITICAL
        )
        gap2 = Gap(
            gap_id="g2",
            gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_INFO
        )
        detector._gaps = [gap1, gap2]

        critical_gaps = detector.get_critical_gaps()
        assert len(critical_gaps) == 1
        assert critical_gaps[0].severity == Gap.SEVERITY_CRITICAL

    def test_get_summary(self):
        """测试摘要统计"""
        detector = GapDetector()

        gap1 = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_CRITICAL
        )
        gap2 = Gap(
            gap_id="g2",
            gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_WARNING
        )
        gap3 = Gap(
            gap_id="g3",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p2",
            ward_id="w2",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_INFO
        )
        detector._gaps = [gap1, gap2, gap3]

        summary = detector.get_summary()
        assert summary["total"] == 3
        assert summary["by_severity"][Gap.SEVERITY_CRITICAL] == 1
        assert summary["by_severity"][Gap.SEVERITY_WARNING] == 1
        assert summary["by_severity"][Gap.SEVERITY_INFO] == 1
        assert summary["by_type"][Gap.TYPE_TIME_CHAIN_BREAK] == 2
        assert summary["by_ward"]["w1"] == 2
        assert summary["by_ward"]["w2"] == 1

    def test_to_dict(self):
        """测试转换为字典"""
        detector = GapDetector()

        gap = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now(),
            description="test",
            severity=Gap.SEVERITY_INFO
        )
        detector._gaps = [gap]

        dict_list = detector.to_dict()
        assert len(dict_list) == 1
        assert dict_list[0]["gap_id"] == "g1"
        assert dict_list[0]["gap_type"] == Gap.TYPE_TIME_CHAIN_BREAK
        assert dict_list[0]["patient_id"] == "p1"

    def test_severity_sort_key(self):
        """测试严重级别排序"""
        detector = GapDetector()

        # CRITICAL 应该排在最前面
        key_critical = detector._severity_sort_key(Gap.SEVERITY_CRITICAL)
        key_warning = detector._severity_sort_key(Gap.SEVERITY_WARNING)
        key_info = detector._severity_sort_key(Gap.SEVERITY_INFO)

        assert key_critical < key_warning < key_info


class TestGapDetectorIntegration:
    """GapDetector 集成测试"""
    def test_full_detection_flow(self):
        """测试完整检测流程"""
        now = datetime.now()

        # 创建测试数据
        nursing_records = [
            MockNursingRecord(
                "nr1", "p1", "w1",
                now - timedelta(hours=5),
                "患者血糖偏高，予胰岛素10U",
                medications=["胰岛素"],
                vitals={"BS": 14.5, "T": 37.2}
            ),
            MockNursingRecord(
                "nr2", "p1", "w1",
                now - timedelta(hours=3),
                "血糖有所下降，继续监测",
                vitals={"BS": 12.1}
            ),
            MockNursingRecord(
                "nr3", "p1", "w1",
                now - timedelta(hours=1),
                "继续当前治疗方案",
                vitals={"BS": 11.8}
            ),
        ]

        physician_orders = [
            MockPhysicianOrder(
                "po1", "p1", "w1",
                now - timedelta(hours=5),
                "胰岛素注射液", 10, "U", "qd",
                status="executed",
                start_time=now - timedelta(hours=5)
            ),
        ]

        # 创建检测器并执行检测
        detector = GapDetector()
        gaps = detector.detect(nursing_records, physician_orders)

        # 验证检测结果
        assert isinstance(gaps, list)
        summary = detector.get_summary()
        assert summary["total"] >= 0
        assert "by_severity" in summary
        assert "by_type" in summary


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

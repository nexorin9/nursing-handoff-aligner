"""TransferCaseDetector 单元测试"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, PropertyMock
from dataclasses import dataclass, field

from src.detection.transfer_case_detector import (
    TransferCaseDetector,
    TransferEvent,
    TransferGap,
    GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED,
    GAP_SUBTYPE_NOT_RENEWED,
    GAP_SUBTYPE_DOSE_CHANGED,
    TRANSFER_TYPE_ICU_TO_GENERAL,
)
from src.models.gap import Gap


@dataclass
class MockPhysicianOrder:
    """测试用医嘱对象（使用真实 dataclass 行为，避免 mock 布尔比较问题）"""
    order_id: str
    patient_id: str
    ward_id: str
    order_time: datetime
    medication: str
    dosage: str = "10"
    status: str = "executed"
    order_type: str = "long_term"
    end_time: datetime = None
    extra: dict = field(default_factory=dict)

    @property
    def bed_id(self) -> str:
        return "Bed-1"

    @property
    def start_time(self) -> datetime:
        return self.order_time

    @property
    def content(self) -> str:
        return f"{self.medication} {self.dosage}"

    @property
    def dosage_unit(self) -> str:
        return "mg"

    @property
    def frequency(self) -> str:
        return "bid"

    @property
    def route(self) -> str:
        return "静注"

    @property
    def physician_name(self) -> str:
        return "测试医生"

    def is_long_term(self) -> bool:
        return self.order_type == "long_term"

    def is_active(self) -> bool:
        return self.status != "cancelled"


@dataclass
class MockNursingRecord:
    """测试用护理记录对象"""
    record_id: str
    patient_id: str
    ward_id: str
    record_time: datetime
    content: str = "护理记录"
    extra: dict = field(default_factory=dict)

    @property
    def bed_id(self) -> str:
        return "Bed-1"

    @property
    def type(self) -> str:
        return "nursing_record"

    @property
    def status(self) -> str:
        return "completed"

    @property
    def vitals(self) -> dict:
        return {}

    @property
    def events(self) -> list:
        return []


def make_order(
    order_id: str,
    patient_id: str,
    ward_id: str,
    order_time: datetime,
    medication: str,
    dosage: str = "10",
    status: str = "executed",
    order_type: str = "long_term",
    end_time: datetime = None,
    extra: dict = None
) -> MockPhysicianOrder:
    """创建测试用医嘱对象"""
    return MockPhysicianOrder(
        order_id=order_id,
        patient_id=patient_id,
        ward_id=ward_id,
        order_time=order_time,
        medication=medication,
        dosage=dosage,
        status=status,
        order_type=order_type,
        end_time=end_time,
        extra=extra or {}
    )


def make_nursing_record(
    record_id: str,
    patient_id: str,
    ward_id: str,
    record_time: datetime,
    content: str = "护理记录",
    extra: dict = None
) -> MockNursingRecord:
    """创建测试用护理记录对象"""
    return MockNursingRecord(
        record_id=record_id,
        patient_id=patient_id,
        ward_id=ward_id,
        record_time=record_time,
        content=content,
        extra=extra or {}
    )


class TestTransferCaseDetectorInit:
    """测试 TransferCaseDetector 初始化"""

    def test_default_init(self):
        detector = TransferCaseDetector()
        assert detector._transfer_window_days == 7
        assert detector._long_term_renew_threshold_days == 3

    def test_custom_init(self):
        detector = TransferCaseDetector(
            transfer_window_days=14,
            long_term_renew_threshold_days=5
        )
        assert detector._transfer_window_days == 14
        assert detector._long_term_renew_threshold_days == 5


class TestTransferEvent:
    """测试 TransferEvent"""

    def test_is_icu_transfer(self):
        event = TransferEvent(
            patient_id="P001",
            from_ward_id="ICU-1",
            from_ward_name="ICU",
            to_ward_id="MED-3",
            to_ward_name="内科三病区",
            transfer_time=datetime.now()
        )
        assert event.is_icu_transfer() is True

    def test_is_icu_to_general(self):
        event = TransferEvent(
            patient_id="P001",
            from_ward_id="ICU-1",
            from_ward_name="ICU",
            to_ward_id="MED-3",
            to_ward_name="内科三病区",
            transfer_time=datetime.now()
        )
        assert event.is_icu_to_general() is True

    def test_not_icu_to_general_when_reversed(self):
        event = TransferEvent(
            patient_id="P001",
            from_ward_id="MED-3",
            from_ward_name="内科三病区",
            to_ward_id="ICU-1",
            to_ward_name="ICU",
            transfer_time=datetime.now()
        )
        assert event.is_icu_to_general() is False

    def test_get_transfer_display(self):
        event = TransferEvent(
            patient_id="P001",
            from_ward_id="ICU-1",
            from_ward_name="ICU",
            to_ward_id="MED-3",
            to_ward_name="内科三病区",
            transfer_time=datetime.now()
        )
        assert "ICU" in event.get_transfer_display()
        assert "内科三病区" in event.get_transfer_display()


class TestTransferCaseDetectorExplicitTransfer:
    """测试显式转科标记识别"""

    def test_explicit_transfer_from_nursing_record(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)
        record = make_nursing_record(
            record_id="NR001",
            patient_id="P001",
            ward_id="MED-3",
            record_time=transfer_time,
            extra={
                "transfer_time": "2024-01-15 10:00:00",
                "from_ward": "ICU-1",
                "to_ward": "MED-3",
                "from_ward_name": "ICU",
                "to_ward_name": "内科三病区"
            }
        )

        detector._identify_explicit_transfers([record], [])

        assert len(detector._transfer_events) == 1
        event = detector._transfer_events[0]
        assert event.patient_id == "P001"
        assert event.from_ward_id == "ICU-1"
        assert event.to_ward_id == "MED-3"
        assert event.source == "explicit"

    def test_explicit_transfer_from_physician_order(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)
        order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="MED-3",
            order_time=transfer_time,
            medication="胰岛素",
            extra={
                "transfer_time": "2024-01-15 10:00:00",
                "from_ward": "ICU-1",
                "to_ward": "MED-3"
            }
        )

        detector._identify_explicit_transfers([], [order])

        assert len(detector._transfer_events) == 1
        assert detector._transfer_events[0].patient_id == "P001"


class TestTransferCaseDetectorWardInference:
    """测试通过 ward_id 变化推断转科"""

    def test_detect_ward_change(self):
        detector = TransferCaseDetector()

        base_time = datetime(2024, 1, 15, 8, 0, 0)
        records = [
            make_nursing_record("NR001", "P001", "ICU-1", base_time),
            make_nursing_record("NR002", "P001", "ICU-1", base_time + timedelta(hours=2)),
            # 转科后
            make_nursing_record("NR003", "P001", "MED-3", base_time + timedelta(hours=4)),
            make_nursing_record("NR004", "P001", "MED-3", base_time + timedelta(hours=6)),
        ]

        detector._infer_transfers_from_ward_changes(records, [])

        # 应该识别出 1 次转科
        assert len(detector._transfer_events) >= 1
        icu_transfer = next(
            (e for e in detector._transfer_events
             if e.from_ward_id == "ICU-1" and e.to_ward_id == "MED-3"),
            None
        )
        assert icu_transfer is not None
        assert icu_transfer.source == "ward_inferred"

    def test_ignore_rapid_ward_fluctuation(self):
        """2小时内 ward 波动不视为转科"""
        detector = TransferCaseDetector()

        base_time = datetime(2024, 1, 15, 8, 0, 0)
        records = [
            make_nursing_record("NR001", "P001", "ICU-1", base_time),
            # 1小时后短暂切换（不应视为转科）
            make_nursing_record("NR002", "P001", "MED-3", base_time + timedelta(hours=1)),
            # 又回到 ICU（不视为转科）
            make_nursing_record("NR003", "P001", "ICU-1", base_time + timedelta(hours=1, minutes=30)),
        ]

        detector._infer_transfers_from_ward_changes(records, [])

        # 不应识别出转科（全部在2小时内）
        icu_transfers = [
            e for e in detector._transfer_events
            if e.from_ward_id == "ICU-1"
        ]
        assert len(icu_transfers) == 0


class TestDisappearedMedication:
    """测试「消失的药」检测"""

    def test_detect_disappeared_medication(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 转科前：ICU 有胰岛素医嘱
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(hours=2),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        # 无转入后医嘱
        gaps = detector._detect_gaps_for_transfer(
            TransferEvent(
                patient_id="P001",
                from_ward_id="ICU-1",
                from_ward_name="ICU",
                to_ward_id="MED-3",
                to_ward_name="内科三病区",
                transfer_time=transfer_time,
                source="explicit"
            ),
            [before_order]  # 仅有转科前医嘱，无转科后医嘱
        )

        # 应检测到 1 个「消失的药」缺口
        disappeared = [g for g in gaps if g.gap_subtype == GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED]
        assert len(disappeared) >= 1

    def test_no_gap_when_medication_continued(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 转科前
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(hours=2),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        # 转科后续用
        after_order = make_order(
            order_id="OR002",
            patient_id="P001",
            ward_id="MED-3",
            order_time=transfer_time + timedelta(hours=1),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        gaps = detector._detect_gaps_for_transfer(
            TransferEvent(
                patient_id="P001",
                from_ward_id="ICU-1",
                from_ward_name="ICU",
                to_ward_id="MED-3",
                to_ward_name="内科三病区",
                transfer_time=transfer_time,
                source="explicit"
            ),
            [before_order, after_order]
        )

        disappeared = [g for g in gaps if g.gap_subtype == GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED]
        assert len(disappeared) == 0


class TestNotRenewed:
    """测试「原方案未续」检测"""

    def test_detect_not_renewed_long_term_order(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 转科前长期医嘱
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(days=2),
            medication="美托洛尔",
            dosage="50",
            status="executed",
            order_type="long_term",
            end_time=None  # 无结束时间
        )

        # 转科后超过阈值未续
        gaps = detector._detect_gaps_for_transfer(
            TransferEvent(
                patient_id="P001",
                from_ward_id="ICU-1",
                from_ward_name="ICU",
                to_ward_id="MED-3",
                to_ward_name="内科三病区",
                transfer_time=transfer_time,
                source="explicit"
            ),
            [before_order]
        )

        not_renewed = [g for g in gaps if g.gap_subtype == GAP_SUBTYPE_NOT_RENEWED]
        assert len(not_renewed) >= 1


class TestDoseChanged:
    """测试「剂量变化未告知」检测"""

    def test_detect_dose_change_above_threshold(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 转科前：胰岛素 20U
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(hours=2),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        # 转科后：胰岛素 10U（变化超过 20%）
        after_order = make_order(
            order_id="OR002",
            patient_id="P001",
            ward_id="MED-3",
            order_time=transfer_time + timedelta(hours=2),
            medication="胰岛素",
            dosage="10",
            status="executed"
        )

        gaps = detector._detect_gaps_for_transfer(
            TransferEvent(
                patient_id="P001",
                from_ward_id="ICU-1",
                from_ward_name="ICU",
                to_ward_id="MED-3",
                to_ward_name="内科三病区",
                transfer_time=transfer_time,
                source="explicit"
            ),
            [before_order, after_order]
        )

        dose_changed = [g for g in gaps if g.gap_subtype == GAP_SUBTYPE_DOSE_CHANGED]
        assert len(dose_changed) >= 1

    def test_no_gap_for_minor_dose_change(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 转科前：胰岛素 20U
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(hours=2),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        # 转科后：胰岛素 19U（变化 5%，不超过 20% 阈值）
        after_order = make_order(
            order_id="OR002",
            patient_id="P001",
            ward_id="MED-3",
            order_time=transfer_time + timedelta(hours=2),
            medication="胰岛素",
            dosage="19",
            status="executed"
        )

        gaps = detector._detect_gaps_for_transfer(
            TransferEvent(
                patient_id="P001",
                from_ward_id="ICU-1",
                from_ward_name="ICU",
                to_ward_id="MED-3",
                to_ward_name="内科三病区",
                transfer_time=transfer_time,
                source="explicit"
            ),
            [before_order, after_order]
        )

        dose_changed = [g for g in gaps if g.gap_subtype == GAP_SUBTYPE_DOSE_CHANGED]
        assert len(dose_changed) == 0


class TestSeverityAssessment:
    """测试严重级别评估"""

    def test_high_risk_medication_gets_critical(self):
        detector = TransferCaseDetector()
        severity = detector._assess_medication_severity("胰岛素")
        assert severity == Gap.SEVERITY_CRITICAL

    def test_regular_medication_gets_warning(self):
        detector = TransferCaseDetector()
        severity = detector._assess_medication_severity("维生素C")
        assert severity == Gap.SEVERITY_WARNING


class TestToGaps:
    """测试转换为标准 Gap"""

    def test_transfer_gap_to_gap_object(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 转科前有胰岛素，转科后无
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(hours=2),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        event = TransferEvent(
            patient_id="P001",
            from_ward_id="ICU-1",
            from_ward_name="ICU",
            to_ward_id="MED-3",
            to_ward_name="内科三病区",
            transfer_time=transfer_time,
            source="explicit"
        )

        detector._transfer_events = [event]
        gaps = detector._detect_gaps_for_transfer(event, [before_order])
        detector._transfer_gaps = gaps

        # 转换为标准 Gap
        standard_gaps = detector.to_gaps()

        assert len(standard_gaps) >= 1
        for sg in standard_gaps:
            assert sg.gap_type == Gap.TYPE_TRANSFER_GAP
            assert sg.patient_id == "P001"
            assert sg.extra.get("from_ward") == "ICU-1"
            assert sg.extra.get("to_ward") == "MED-3"


class TestTransferSummary:
    """测试摘要统计"""

    def test_get_transfer_summary(self):
        detector = TransferCaseDetector()

        transfer_time = datetime(2024, 1, 15, 10, 0, 0)

        # 创建一个 ICU 转科
        before_order = make_order(
            order_id="OR001",
            patient_id="P001",
            ward_id="ICU-1",
            order_time=transfer_time - timedelta(hours=2),
            medication="胰岛素",
            dosage="20",
            status="executed"
        )

        event = TransferEvent(
            patient_id="P001",
            from_ward_id="ICU-1",
            from_ward_name="ICU",
            to_ward_id="MED-3",
            to_ward_name="内科三病区",
            transfer_time=transfer_time,
            source="explicit",
            transfer_type=TRANSFER_TYPE_ICU_TO_GENERAL
        )

        detector._transfer_events = [event]
        gaps = detector._detect_gaps_for_transfer(event, [before_order])
        detector._transfer_gaps = gaps

        summary = detector.get_transfer_summary()

        assert summary["total_transfer_events"] == 1
        assert summary["icu_transfers"] == 1
        assert summary["total_transfer_gaps"] >= 1
        assert summary["by_gap_subtype"][GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED] >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

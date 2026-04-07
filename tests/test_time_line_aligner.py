"""时间线对齐引擎单元测试"""
import pytest
from datetime import datetime, timedelta

from src.alignment.time_line_aligner import TimeLineAligner, TimelineEvent, TimeGap, PatientTimeline
from src.models.nursing_record import NursingRecord
from src.models.physician_order import PhysicianOrder
from src.models.gap import Gap


class TestTimeLineAligner:
    """TimeLineAligner 测试类"""

    @pytest.fixture
    def aligner(self):
        """创建 TimeLineAligner 实例"""
        return TimeLineAligner(gap_threshold_minutes=120)

    @pytest.fixture
    def sample_nursing_records(self):
        """创建示例护理记录"""
        return [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="患者生命体征平稳",
                record_type="shift_report",
                nurse_name="护士A",
                shift_type="day"
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 16, 0),
                content="继续监测血压",
                record_type="vital_signs",
                nurse_name="护士B",
                shift_type="evening"
            ),
            NursingRecord(
                record_id="NR003",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 2, 8, 0),
                content="血压偏高，通知医生",
                record_type="bedside_note",
                nurse_name="护士C",
                shift_type="day"
            ),
        ]

    @pytest.fixture
    def sample_physician_orders(self):
        """创建示例医嘱"""
        return [
            PhysicianOrder(
                order_id="PO001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                order_time=datetime(2024, 1, 1, 9, 0),
                start_time=datetime(2024, 1, 1, 10, 0),
                end_time=None,
                content="氨氯地平 5mg qd 口服",
                order_type="long_term",
                medication="氨氯地平",
                dosage="5mg",
                frequency="qd",
                route="口服",
                status="executed",
                physician_name="医生A"
            ),
            PhysicianOrder(
                order_id="PO002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                order_time=datetime(2024, 1, 1, 14, 0),
                start_time=datetime(2024, 1, 1, 14, 0),
                end_time=None,
                content="血糖监测 bid",
                order_type="long_term",
                medication="血糖监测",
                frequency="bid",
                status="executed",
                physician_name="医生B"
            ),
        ]

    def test_align_basic(self, aligner, sample_nursing_records, sample_physician_orders):
        """测试基本对齐功能"""
        timelines = aligner.align(sample_nursing_records, sample_physician_orders)

        assert "P001" in timelines
        timeline = timelines["P001"]
        assert timeline.patient_id == "P001"
        assert timeline.ward_id == "W01"

        # 应该有5个事件（3条护理记录 + 2条医嘱）
        assert len(timeline.events) == 5

    def test_events_sorted_by_time(self, aligner, sample_nursing_records, sample_physician_orders):
        """测试事件按时间排序"""
        timelines = aligner.align(sample_nursing_records, sample_physician_orders)
        timeline = timelines["P001"]

        # 验证事件按时间排序
        for i in range(len(timeline.events) - 1):
            assert timeline.events[i].event_time <= timeline.events[i + 1].event_time

    def test_detect_gap(self, aligner):
        """测试时间空缺检测"""
        nursing_records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="记录1",
                record_type="shift_report"
            ),
            # 间隔超过2小时（阈值）
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 12, 0),
                content="记录2",
                record_type="shift_report"
            ),
        ]
        physician_orders = []

        # 使用120分钟阈值
        aligner = TimeLineAligner(gap_threshold_minutes=120)
        timelines = aligner.align(nursing_records, physician_orders)
        timeline = timelines["P001"]

        # 应该检测到时间空缺
        assert len(timeline.gaps) == 1
        assert timeline.gaps[0].gap_type == TimeGap.TYPE_GAP

    def test_detect_overlap(self, aligner):
        """测试时间重叠检测"""
        nursing_records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0, 0),
                content="护理记录1",
                record_type="shift_report"
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0, 30),  # 30秒后
                content="护理记录2",
                record_type="vital_signs"
            ),
        ]
        physician_orders = []

        timelines = aligner.align(nursing_records, physician_orders)
        timeline = timelines["P001"]

        # 应该检测到时间重叠
        assert len(timeline.gaps) == 1
        assert timeline.gaps[0].gap_type == TimeGap.TYPE_OVERLAP

    def test_detect_reorder(self, aligner):
        """测试时间顺序异常检测"""
        nursing_records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 10, 0),
                content="记录1（后发生）",
                record_type="shift_report"
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="记录2（先发生）",
                record_type="shift_report"
            ),
        ]
        physician_orders = []

        timelines = aligner.align(nursing_records, physician_orders)
        timeline = timelines["P001"]

        # 应该检测到时间顺序异常
        assert len(timeline.gaps) == 1
        assert timeline.gaps[0].gap_type == TimeGap.TYPE_REORDER

    def test_no_gap_when_within_threshold(self, aligner):
        """测试在阈值内不检测为空缺"""
        nursing_records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="记录1",
                record_type="shift_report"
            ),
            # 间隔1小时（在120分钟阈值内）
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 9, 0),
                content="记录2",
                record_type="shift_report"
            ),
        ]
        physician_orders = []

        aligner = TimeLineAligner(gap_threshold_minutes=120)
        timelines = aligner.align(nursing_records, physician_orders)
        timeline = timelines["P001"]

        # 不应检测到时间空缺（只有重叠）
        gap_gaps = [g for g in timeline.gaps if g.gap_type == TimeGap.TYPE_GAP]
        assert len(gap_gaps) == 0

    def test_multiple_patients(self, aligner, sample_nursing_records, sample_physician_orders):
        """测试多患者处理"""
        # 添加第二个患者的数据
        nursing_records = sample_nursing_records + [
            NursingRecord(
                record_id="NR101",
                patient_id="P002",
                ward_id="W02",
                bed_id="02",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="P002记录",
                record_type="shift_report"
            ),
        ]
        physician_orders = sample_physician_orders + [
            PhysicianOrder(
                order_id="PO101",
                patient_id="P002",
                ward_id="W02",
                bed_id="02",
                order_time=datetime(2024, 1, 1, 9, 0),
                start_time=datetime(2024, 1, 1, 10, 0),
                end_time=None,
                content="降压药",
                order_type="long_term",
                medication="降压药",
                status="executed"
            ),
        ]

        timelines = aligner.align(nursing_records, physician_orders)

        assert "P001" in timelines
        assert "P002" in timelines
        assert len(timelines) == 2

    def test_get_timeline(self, aligner, sample_nursing_records, sample_physician_orders):
        """测试获取指定患者时间线"""
        aligner.align(sample_nursing_records, sample_physician_orders)

        timeline = aligner.get_timeline("P001")
        assert timeline is not None
        assert timeline.patient_id == "P001"

        not_exist = aligner.get_timeline("P999")
        assert not_exist is None

    def test_to_gaps(self, aligner):
        """测试转换为 Gap 对象"""
        nursing_records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="记录1",
                record_type="shift_report"
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 14, 0),
                content="记录2",
                record_type="shift_report"
            ),
        ]

        aligner = TimeLineAligner(gap_threshold_minutes=120)
        aligner.align(nursing_records, [])

        gaps = aligner.to_gaps()

        assert len(gaps) > 0
        for gap in gaps:
            assert gap.gap_type == Gap.TYPE_TIME_CHAIN_BREAK
            assert gap.patient_id == "P001"
            assert gap.ward_id == "W01"

    def test_severity_calculation(self, aligner):
        """测试严重级别计算"""
        # 测试 CRITICAL（8小时以上）
        nursing_records = [
            NursingRecord(
                record_id="NR001",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 8, 0),
                content="记录1",
                record_type="shift_report"
            ),
            NursingRecord(
                record_id="NR002",
                patient_id="P001",
                ward_id="W01",
                bed_id="01",
                record_time=datetime(2024, 1, 1, 20, 0),  # 12小时后
                content="记录2",
                record_type="shift_report"
            ),
        ]

        aligner = TimeLineAligner(gap_threshold_minutes=120)
        aligner.align(nursing_records, [])

        gaps = aligner.to_gaps()
        assert len(gaps) > 0
        # 12小时空缺应该是 CRITICAL
        critical_gaps = [g for g in gaps if g.severity == Gap.SEVERITY_CRITICAL]
        assert len(critical_gaps) > 0

    def test_empty_input(self, aligner):
        """测试空输入"""
        timelines = aligner.align([], [])
        assert len(timelines) == 0

    def test_nursing_records_only(self, aligner, sample_nursing_records):
        """测试仅有护理记录"""
        timelines = aligner.align(sample_nursing_records, [])

        assert "P001" in timelines
        timeline = timelines["P001"]
        assert len(timeline.events) == 3  # 3条护理记录

    def test_physician_orders_only(self, aligner, sample_physician_orders):
        """测试仅有医嘱"""
        timelines = aligner.align([], sample_physician_orders)

        assert "P001" in timelines
        timeline = timelines["P001"]
        assert len(timeline.events) == 2  # 2条医嘱


class TestTimelineEvent:
    """TimelineEvent 测试类"""

    def test_event_creation(self):
        """测试事件创建"""
        event = TimelineEvent(
            event_id="E001",
            event_type=TimelineEvent.TYPE_NURSING,
            patient_id="P001",
            ward_id="W01",
            event_time=datetime(2024, 1, 1, 8, 0),
            content="测试内容",
            record_id="R001"
        )

        assert event.event_id == "E001"
        assert event.event_type == "nursing_record"
        assert event.patient_id == "P001"
        assert event.ward_id == "W01"


class TestTimeGap:
    """TimeGap 测试类"""

    def test_gap_creation(self):
        """测试空缺创建"""
        gap = TimeGap(
            patient_id="P001",
            ward_id="W01",
            gap_type=TimeGap.TYPE_GAP,
            start_time=datetime(2024, 1, 1, 8, 0),
            end_time=datetime(2024, 1, 1, 12, 0),
            gap_duration=240,
            description="测试空缺"
        )

        assert gap.patient_id == "P001"
        assert gap.gap_type == "time_gap"
        assert gap.gap_duration == 240


class TestPatientTimeline:
    """PatientTimeline 测试类"""

    def test_timeline_creation(self):
        """测试时间线创建"""
        timeline = PatientTimeline(
            patient_id="P001",
            ward_id="W01"
        )

        assert timeline.patient_id == "P001"
        assert timeline.ward_id == "W01"
        assert len(timeline.events) == 0
        assert len(timeline.gaps) == 0

    def test_add_events(self):
        """测试添加事件"""
        timeline = PatientTimeline(
            patient_id="P001",
            ward_id="W01"
        )

        event = TimelineEvent(
            event_id="E001",
            event_type=TimelineEvent.TYPE_NURSING,
            patient_id="P001",
            ward_id="W01",
            event_time=datetime(2024, 1, 1, 8, 0),
            content="测试",
            record_id="R001"
        )

        timeline.events.append(event)
        assert len(timeline.events) == 1

    def test_add_gaps(self):
        """测试添加空缺"""
        timeline = PatientTimeline(
            patient_id="P001",
            ward_id="W01"
        )

        gap = TimeGap(
            patient_id="P001",
            ward_id="W01",
            gap_type=TimeGap.TYPE_GAP,
            start_time=datetime(2024, 1, 1, 8, 0),
            end_time=datetime(2024, 1, 1, 12, 0),
            gap_duration=240,
            description="测试"
        )

        timeline.gaps.append(gap)
        assert len(timeline.gaps) == 1

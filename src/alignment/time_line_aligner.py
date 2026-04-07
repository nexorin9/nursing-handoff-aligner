"""时间线对齐引擎

将护理记录和医嘱按患者ID + 时间线对齐，构建统一时间序列，
处理时间重叠、时间空缺、时间顺序异常。
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from src.models.gap import Gap


@dataclass
class TimelineEvent:
    """时间线事件

    Attributes:
        event_id: 事件唯一标识
        event_type: 事件类型（nursing_record/physician_order）
        patient_id: 患者ID
        ward_id: 病区ID
        event_time: 事件时间
        content: 事件内容原文
        record_id: 关联记录ID（护理记录ID或医嘱ID）
        source_data: 原始数据对象
        _original_index: 原始输入顺序索引（由对齐引擎设置）
    """
    event_id: str
    event_type: str
    patient_id: str
    ward_id: str
    event_time: datetime
    content: str
    record_id: str
    source_data: any = None
    _original_index: int = field(default=0, repr=False)

    # 事件类型常量
    TYPE_NURSING = "nursing_record"
    TYPE_ORDER = "physician_order"


@dataclass
class TimeGap:
    """时间空缺

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        gap_type: 空缺类型（time_overlap/time_gap/time_reorder）
        start_time: 空缺开始时间
        end_time: 空缺结束时间
        gap_duration: 空缺持续时长（分钟）
        description: 空缺描述
        related_events: 相关事件列表
    """
    patient_id: str
    ward_id: str
    gap_type: str
    start_time: datetime
    end_time: datetime
    gap_duration: float
    description: str
    related_events: list[str] = field(default_factory=list)

    # 空缺类型常量
    TYPE_OVERLAP = "time_overlap"
    TYPE_GAP = "time_gap"
    TYPE_REORDER = "time_reorder"


@dataclass
class PatientTimeline:
    """患者时间线

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        events: 按时间排序的事件列表
        gaps: 检测到的时间空缺列表
    """
    patient_id: str
    ward_id: str
    events: list[TimelineEvent] = field(default_factory=list)
    gaps: list[TimeGap] = field(default_factory=list)


class TimeLineAligner:
    """时间线对齐引擎

    将护理记录和医嘱按患者ID + 时间线对齐，构建统一时间序列。
    支持：
    - 按 patient_id 分组
    - 时间排序（支持不等间隔时间序列）
    - 重叠时间处理（同一时间点有多个事件）
    - 时间空缺检测（gap > threshold 时标记）
    """

    # 默认时间空缺阈值（分钟）
    DEFAULT_GAP_THRESHOLD = 120  # 2小时

    def __init__(self, gap_threshold_minutes: float = DEFAULT_GAP_THRESHOLD):
        """初始化时间线对齐引擎

        Args:
            gap_threshold_minutes: 时间空缺阈值（分钟），超过该阈值认为是时间空缺
        """
        self.gap_threshold = timedelta(minutes=gap_threshold_minutes)
        self._timelines: dict[str, PatientTimeline] = {}

    def align(
        self,
        nursing_records: list,
        physician_orders: list,
        gap_threshold_minutes: Optional[float] = None
    ) -> dict[str, PatientTimeline]:
        """对齐护理记录和医嘱，构建患者时间线

        Args:
            nursing_records: 护理记录列表（NursingRecord对象）
            physician_orders: 医嘱列表（PhysicianOrder对象）
            gap_threshold_minutes: 可选的时间空缺阈值，覆盖构造函数中的默认值

        Returns:
            以 patient_id 为键的 PatientTimeline 字典
        """
        if gap_threshold_minutes is not None:
            self.gap_threshold = timedelta(minutes=gap_threshold_minutes)

        # 按患者ID分组
        self._timelines = {}

        # 转换护理记录为时间线事件
        for record in nursing_records:
            event = self._nursing_record_to_event(record)
            patient_id = record.patient_id
            if patient_id not in self._timelines:
                self._timelines[patient_id] = PatientTimeline(
                    patient_id=patient_id,
                    ward_id=record.ward_id,
                    events=[],
                    gaps=[]
                )
            self._timelines[patient_id].events.append(event)

        # 转换医嘱为时间线事件（使用 start_time 作为事件时间）
        for order in physician_orders:
            event = self._physician_order_to_event(order)
            patient_id = order.patient_id
            if patient_id not in self._timelines:
                self._timelines[patient_id] = PatientTimeline(
                    patient_id=patient_id,
                    ward_id=order.ward_id,
                    events=[],
                    gaps=[]
                )
            self._timelines[patient_id].events.append(event)

        # 对每个患者的时间线进行排序和空缺检测
        for patient_id, timeline in self._timelines.items():
            self._sort_events(timeline)
            self._detect_overlaps(timeline)
            self._detect_gaps(timeline)
            self._detect_reorder(timeline)

        return self._timelines

    def _nursing_record_to_event(self, record) -> TimelineEvent:
        """将护理记录转换为时间线事件"""
        return TimelineEvent(
            event_id=f"nr_{record.record_id}",
            event_type=TimelineEvent.TYPE_NURSING,
            patient_id=record.patient_id,
            ward_id=record.ward_id,
            event_time=record.record_time,
            content=record.content,
            record_id=record.record_id,
            source_data=record
        )

    def _physician_order_to_event(self, order) -> TimelineEvent:
        """将医嘱转换为时间线事件"""
        # 使用 start_time（开始执行时间）作为事件时间
        event_time = order.start_time if order.start_time else order.order_time
        return TimelineEvent(
            event_id=f"po_{order.order_id}",
            event_type=TimelineEvent.TYPE_ORDER,
            patient_id=order.patient_id,
            ward_id=order.ward_id,
            event_time=event_time,
            content=order.content,
            record_id=order.order_id,
            source_data=order
        )

    def _sort_events(self, timeline: PatientTimeline) -> None:
        """对事件按时间排序，同时记录原始索引用于顺序异常检测"""
        # 记录原始输入顺序索引
        for i, event in enumerate(timeline.events):
            event._original_index = i  # type: ignore
        # 按时间排序
        timeline.events.sort(key=lambda e: (e.event_time, e.event_type))

    def _detect_overlaps(self, timeline: PatientTimeline) -> None:
        """检测重叠时间（同一时间点有多个事件）"""
        if len(timeline.events) < 2:
            return

        for i in range(len(timeline.events) - 1):
            current = timeline.events[i]
            next_event = timeline.events[i + 1]

            # 计算时间差（秒）
            time_diff = abs((next_event.event_time - current.event_time).total_seconds())

            # 如果时间差小于1分钟，认为是重叠
            if time_diff < 60:
                gap = TimeGap(
                    patient_id=timeline.patient_id,
                    ward_id=timeline.ward_id,
                    gap_type=TimeGap.TYPE_OVERLAP,
                    start_time=current.event_time,
                    end_time=next_event.event_time,
                    gap_duration=time_diff / 60,  # 转为分钟
                    description=f"时间重叠：护理记录[{current.record_id}]与{('护理记录' if next_event.event_type == TimelineEvent.TYPE_NURSING else '医嘱')}[{next_event.record_id}]时间间隔仅{time_diff:.1f}秒",
                    related_events=[current.event_id, next_event.event_id]
                )
                timeline.gaps.append(gap)

    def _detect_gaps(self, timeline: PatientTimeline) -> None:
        """检测时间空缺（gap > threshold 时标记）"""
        if len(timeline.events) < 2:
            return

        for i in range(len(timeline.events) - 1):
            current = timeline.events[i]
            next_event = timeline.events[i + 1]

            # 计算时间差
            time_diff = next_event.event_time - current.event_time

            # 如果时间差超过阈值，记录为空缺
            if time_diff > self.gap_threshold:
                gap = TimeGap(
                    patient_id=timeline.patient_id,
                    ward_id=timeline.ward_id,
                    gap_type=TimeGap.TYPE_GAP,
                    start_time=current.event_time,
                    end_time=next_event.event_time,
                    gap_duration=time_diff.total_seconds() / 60,  # 转为分钟
                    description=f"时间空缺：自{current.event_time.strftime('%Y-%m-%d %H:%M')}后{timeline.patient_id}无任何记录长达{time_diff.total_seconds() / 3600:.1f}小时",
                    related_events=[current.event_id, next_event.event_id]
                )
                timeline.gaps.append(gap)

    def _detect_reorder(self, timeline: PatientTimeline) -> None:
        """检测时间顺序异常（原始输入顺序与时间顺序不一致）

        检查原始输入顺序中，如果后出现的记录时间反而早于前面的，
        暗示可能存在数据录入错误或系统时间不同步。
        """
        events = timeline.events

        # 按原始输入顺序排序（而非时间顺序）
        sorted_by_input = sorted(events, key=lambda e: e._original_index)

        # 按原始输入顺序检查
        prev_by_type: dict[str, TimelineEvent] = {}

        for event in sorted_by_input:
            event_type = event.event_type

            if event_type in prev_by_type:
                prev_event = prev_by_type[event_type]
                # 如果同一类型的前一个事件（输入顺序更早）时间晚于当前事件，说明顺序异常
                if prev_event.event_time > event.event_time:
                    gap = TimeGap(
                        patient_id=timeline.patient_id,
                        ward_id=timeline.ward_id,
                        gap_type=TimeGap.TYPE_REORDER,
                        start_time=event.event_time,
                        end_time=prev_event.event_time,
                        gap_duration=abs((prev_event.event_time - event.event_time).total_seconds() / 60),
                        description=f"时间顺序异常：{('护理记录' if event.event_type == TimelineEvent.TYPE_NURSING else '医嘱')}[{event.record_id}]的时间早于同类型前一条记录[{prev_event.record_id}]",
                        related_events=[prev_event.event_id, event.event_id]
                    )
                    timeline.gaps.append(gap)

            prev_by_type[event_type] = event

    def get_timeline(self, patient_id: str) -> Optional[PatientTimeline]:
        """获取指定患者的时间线

        Args:
            patient_id: 患者ID

        Returns:
            PatientTimeline 对象，若不存在则返回 None
        """
        return self._timelines.get(patient_id)

    def get_all_timelines(self) -> dict[str, PatientTimeline]:
        """获取所有患者的时间线"""
        return self._timelines.copy()

    def to_gaps(self) -> list[Gap]:
        """将检测到的时间空缺转换为 Gap 对象列表

        Returns:
            Gap 对象列表（仅包含时间链断裂类型）
        """
        gaps = []
        for patient_id, timeline in self._timelines.items():
            for time_gap in timeline.gaps:
                gap = Gap(
                    gap_id=f"time_gap_{patient_id}_{time_gap.start_time.strftime('%Y%m%d%H%M%S')}",
                    gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
                    patient_id=time_gap.patient_id,
                    ward_id=time_gap.ward_id,
                    record_time=time_gap.start_time,
                    description=time_gap.description,
                    severity=self._calculate_severity(time_gap),
                    related_records=[e for e in time_gap.related_events if e.startswith("nr_")],
                    related_orders=[e for e in time_gap.related_events if e.startswith("po_")],
                    suggestion=self._generate_suggestion(time_gap)
                )
                gaps.append(gap)
        return gaps

    def _calculate_severity(self, time_gap: TimeGap) -> str:
        """根据时间空缺类型和持续时间计算严重级别"""
        if time_gap.gap_type == TimeGap.TYPE_REORDER:
            # 时间顺序异常通常是数据问题，标记为 WARNING
            return Gap.SEVERITY_WARNING
        elif time_gap.gap_type == TimeGap.TYPE_OVERLAP:
            # 时间重叠通常是正常的，可能是同时记录，标记为 INFO
            return Gap.SEVERITY_INFO
        else:
            # 时间空缺根据持续长度判断
            if time_gap.gap_duration >= 480:  # 8小时以上
                return Gap.SEVERITY_CRITICAL
            elif time_gap.gap_duration >= 240:  # 4小时以上
                return Gap.SEVERITY_WARNING
            else:
                return Gap.SEVERITY_INFO

    def _generate_suggestion(self, time_gap: TimeGap) -> str:
        """生成处理建议"""
        if time_gap.gap_type == TimeGap.TYPE_REORDER:
            return "请核查时间线顺序异常，可能是数据录入错误或系统时间不同步导致，建议检查源数据的记录时间。"
        elif time_gap.gap_type == TimeGap.TYPE_OVERLAP:
            return "时间重叠可能是正常的同时记录，请人工核实是否存在真正的记录冲突。"
        else:
            if time_gap.gap_duration >= 480:
                return f"检测到长达{time_gap.gap_duration / 60:.1f}小时的记录空缺，请立即核查患者状态及交班记录完整性。"
            elif time_gap.gap_duration >= 240:
                return f"检测到超过4小时的记录空缺（{time_gap.gap_duration / 60:.1f}小时），请确认交班记录是否完整。"
            else:
                return f"检测到{time_gap.gap_duration:.0f}分钟的记录空缺，请确认是否存在遗漏的交班记录。"

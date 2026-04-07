"""转科病例专项检测引擎

专门处理 ICU→普通病房等转科场景，检测转科前后药品方案的衔接缺口：
- 停药未用（转出前有、转入后无、无明确停医嘱）
- 原方案未续（长期医嘱转科后未重新开立）
- 剂量变化未告知（同一药品剂量发生变化）

识别依据：护理记录/医嘱的 extra 字段中的 transfer_time 或 ward_change 标识，
或通过同一患者在不同时间点的 ward_id 变化自动推断转科事件。
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Any
import uuid

from src.models.gap import Gap
from src.models.physician_order import PhysicianOrder
from src.models.nursing_record import NursingRecord


# 转科相关常量
TRANSFER_TYPE_ICU_TO_GENERAL = "icu_to_general"
TRANSFER_TYPE_GENERAL_TO_ICU = "general_to_icu"
TRANSFER_TYPE_OTHER = "other_transfer"

# 缺口子类型
GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED = "stopped_not_discontinued"
GAP_SUBTYPE_NOT_RENEWED = "not_renewed"
GAP_SUBTYPE_DOSE_CHANGED = "dose_changed"

# ICU 相关关键词
ICU_KEYWORDS = ["ICU", "CCU", "NICU", "重症", "监护室", "抢救室"]


@dataclass
class TransferEvent:
    """转科事件

    Attributes:
        patient_id: 患者ID
        from_ward_id: 转出病区ID
        from_ward_name: 转出病区名称
        to_ward_id: 转入病区ID
        to_ward_name: 转入病区名称
        transfer_time: 转科时间
        transfer_type: 转科类型
        source: 来源（explicit/nursing_record/order_inferred）
    """
    patient_id: str
    from_ward_id: str
    from_ward_name: str
    to_ward_id: str
    to_ward_name: str
    transfer_time: datetime
    transfer_type: str = TRANSFER_TYPE_OTHER
    source: str = "explicit"

    def is_icu_transfer(self) -> bool:
        """是否为 ICU 转出/转入"""
        icu_keywords_lower = [k.lower() for k in ICU_KEYWORDS]
        from_lower = self.from_ward_id.lower()
        to_lower = self.to_ward_id.lower()
        from_icu = any(k in from_lower for k in icu_keywords_lower)
        to_icu = any(k in to_lower for k in icu_keywords_lower)
        return from_icu or to_icu

    def is_icu_to_general(self) -> bool:
        """是否为 ICU 转普通病房"""
        icu_keywords_lower = [k.lower() for k in ICU_KEYWORDS]
        from_lower = self.from_ward_id.lower()
        to_lower = self.to_ward_id.lower()
        from_icu = any(k in from_lower for k in icu_keywords_lower)
        to_non_icu = not any(k in to_lower for k in icu_keywords_lower)
        return from_icu and to_non_icu

    def get_transfer_display(self) -> str:
        """获取转科描述"""
        return f"{self.from_ward_name or self.from_ward_id} → {self.to_ward_name or self.to_ward_id}"


@dataclass
class MedicationPlan:
    """药品方案

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        medications: 药品字典 {标准化药名: [医嘱列表]}
        time_range: 方案覆盖时间范围
    """
    patient_id: str
    ward_id: str
    medications: dict[str, list[PhysicianOrder]] = field(default_factory=dict)
    time_range_start: Optional[datetime] = None
    time_range_end: Optional[datetime] = None


@dataclass
class TransferGap:
    """转科缺口

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        transfer_event: 转科事件
        gap_subtype: 缺口子类型
        medication: 涉及药品
        description: 缺口描述
        severity: 严重级别
        related_orders: 相关医嘱列表
        suggestion: 处理建议
        record_time: 记录时间
    """
    patient_id: str
    ward_id: str
    transfer_event: TransferEvent
    gap_subtype: str
    medication: str
    description: str
    severity: str = Gap.SEVERITY_WARNING
    related_orders: list[str] = field(default_factory=list)
    suggestion: Optional[str] = None
    record_time: datetime = field(default_factory=datetime.now)


class TransferCaseDetector:
    """转科病例专项检测引擎

    检测转科前后药品方案的衔接缺口：
    1. 停药未用：转出前有某药，转入后无，且无明确停医嘱
    2. 原方案未续：长期医嘱转科后未重新开立
    3. 剂量变化未告知：同一药品剂量发生变化

    转科识别方式（优先级）：
    1. 显式字段：extra 中包含 transfer_time / from_ward / to_ward
    2. 护理记录/医嘱中的 ward_id 变化自动推断
    """

    # 转科检测时间窗口（天）
    TRANSFER_WINDOW_DAYS = 7

    # 长期医嘱应续用天数（超过此天数未续用视为未续）
    LONG_TERM_RENEW_THRESHOLD_DAYS = 3

    def __init__(
        self,
        transfer_window_days: int = 7,
        long_term_renew_threshold_days: int = 3
    ):
        """初始化转科检测器

        Args:
            transfer_window_days: 转科时间窗口（天），用于识别转科前后
            long_term_renew_threshold_days: 长期医嘱续用阈值（天）
        """
        self._transfer_window_days = transfer_window_days
        self._long_term_renew_threshold_days = long_term_renew_threshold_days
        self._transfer_events: list[TransferEvent] = []
        self._transfer_gaps: list[TransferGap] = []

    def detect(
        self,
        nursing_records: list[NursingRecord],
        physician_orders: list[PhysicianOrder],
        patients: Optional[list] = None
    ) -> list[TransferEvent]:
        """执行转科缺口检测

        Args:
            nursing_records: 护理记录列表
            physician_orders: 医嘱列表
            patients: 患者列表（可选）

        Returns:
            检测到的转科事件列表
        """
        self._transfer_events = []
        self._transfer_gaps = []

        # Step 1: 识别转科事件
        self._identify_transfer_events(nursing_records, physician_orders)

        # Step 2: 对每个转科事件检测药品衔接缺口
        for event in self._transfer_events:
            gaps = self._detect_gaps_for_transfer(event, physician_orders)
            self._transfer_gaps.extend(gaps)

        return self._transfer_events

    def _identify_transfer_events(
        self,
        nursing_records: list[NursingRecord],
        physician_orders: list[PhysicianOrder]
    ) -> None:
        """识别转科事件

        转科识别优先级：
        1. extra 中有 transfer_time / from_ward / to_ward（显式标记）
        2. 同一患者护理记录/医嘱中 ward_id 发生两次以上变化（自动推断）
        """
        # 方法1：显式转科标记
        self._identify_explicit_transfers(nursing_records, physician_orders)

        # 方法2：通过 ward_id 变化自动推断
        self._infer_transfers_from_ward_changes(nursing_records, physician_orders)

        # 去重（按 patient_id + transfer_time）
        seen = set()
        unique_events = []
        for event in self._transfer_events:
            key = (event.patient_id, event.transfer_time)
            if key not in seen:
                seen.add(key)
                unique_events.append(event)
        self._transfer_events = unique_events
        self._transfer_events.sort(key=lambda e: e.transfer_time)

    def _identify_explicit_transfers(
        self,
        nursing_records: list[NursingRecord],
        physician_orders: list[PhysicianOrder]
    ) -> None:
        """识别显式转科标记"""
        # 从护理记录中识别
        for record in nursing_records:
            extra = record.extra or {}
            transfer_time = extra.get("transfer_time")
            from_ward = extra.get("from_ward") or extra.get("ward_change", {}).get("from")
            to_ward = extra.get("to_ward") or extra.get("ward_change", {}).get("to")

            if transfer_time and (from_ward or to_ward):
                transfer_dt = self._parse_time(transfer_time)
                if transfer_dt:
                    self._transfer_events.append(TransferEvent(
                        patient_id=record.patient_id,
                        from_ward_id=from_ward or record.ward_id,
                        from_ward_name=extra.get("from_ward_name", from_ward or ""),
                        to_ward_id=to_ward or extra.get("ward_id", ""),
                        to_ward_name=extra.get("to_ward_name", to_ward or ""),
                        transfer_time=transfer_dt,
                        source="explicit"
                    ))

        # 从医嘱中识别
        for order in physician_orders:
            extra = order.extra or {}
            transfer_time = extra.get("transfer_time")
            from_ward = extra.get("from_ward") or extra.get("ward_change", {}).get("from")
            to_ward = extra.get("to_ward") or extra.get("ward_change", {}).get("to")

            if transfer_time and (from_ward or to_ward):
                transfer_dt = self._parse_time(transfer_time)
                if transfer_dt:
                    self._transfer_events.append(TransferEvent(
                        patient_id=order.patient_id,
                        from_ward_id=from_ward or order.ward_id,
                        from_ward_name=extra.get("from_ward_name", from_ward or ""),
                        to_ward_id=to_ward or extra.get("ward_id", ""),
                        to_ward_name=extra.get("to_ward_name", to_ward or ""),
                        transfer_time=transfer_dt,
                        source="explicit"
                    ))

    def _infer_transfers_from_ward_changes(
        self,
        nursing_records: list[NursingRecord],
        physician_orders: list[PhysicianOrder]
    ) -> None:
        """通过 ward_id 变化自动推断转科事件"""
        # 按患者分组，收集时间+ward_id 序列
        patient_ward_timeline: dict[str, list[tuple[datetime, str, str]]] = {}

        # 从护理记录构建时间线
        for record in nursing_records:
            if not hasattr(record, "record_time") or not hasattr(record, "ward_id"):
                continue
            pid = record.patient_id
            if pid not in patient_ward_timeline:
                patient_ward_timeline[pid] = []
            patient_ward_timeline[pid].append((
                record.record_time,
                record.ward_id,
                "nursing_record"
            ))

        # 从医嘱构建时间线
        for order in physician_orders:
            pid = order.patient_id
            if pid not in patient_ward_timeline:
                patient_ward_timeline[pid] = []
            patient_ward_timeline[pid].append((
                order.order_time,
                order.ward_id,
                "physician_order"
            ))

        # 对每个患者分析 ward 变化
        for pid, timeline in patient_ward_timeline.items():
            if len(timeline) < 2:
                continue

            # 按时间排序
            timeline.sort(key=lambda x: x[0])

            # 寻找 ward_id 变化点
            prev_ward = timeline[0][1]
            prev_time = timeline[0][0]
            for i in range(1, len(timeline)):
                curr_time, curr_ward, source = timeline[i]
                if curr_ward != prev_ward:
                    # 跳过短暂的 ward 晃动（如护理记录和医嘱系统不同步）
                    time_diff = (curr_time - prev_time).total_seconds() / 3600
                    if time_diff < 2:  # 2小时内 ward 波动不视为转科
                        prev_ward = curr_ward
                        prev_time = curr_time
                        continue

                    # 检查是否已存在相同转科事件
                    existing = any(
                        e.patient_id == pid and
                        abs((e.transfer_time - curr_time).total_seconds()) < 86400
                        for e in self._transfer_events
                    )
                    if not existing:
                        transfer_type = self._classify_transfer_type(prev_ward, curr_ward)
                        self._transfer_events.append(TransferEvent(
                            patient_id=pid,
                            from_ward_id=prev_ward,
                            from_ward_name="",
                            to_ward_id=curr_ward,
                            to_ward_name="",
                            transfer_time=curr_time,
                            transfer_type=transfer_type,
                            source="ward_inferred"
                        ))
                    prev_ward = curr_ward
                    prev_time = curr_time

    def _classify_transfer_type(self, from_ward: str, to_ward: str) -> str:
        """分类转科类型"""
        from_lower = from_ward.lower()
        to_lower = to_ward.lower()

        from_icu = any(k in from_lower for k in ICU_KEYWORDS)
        to_icu = any(k in to_lower for k in ICU_KEYWORDS)

        if from_icu and not to_icu:
            return TRANSFER_TYPE_ICU_TO_GENERAL
        elif not from_icu and to_icu:
            return TRANSFER_TYPE_GENERAL_TO_ICU
        return TRANSFER_TYPE_OTHER

    def _parse_time(self, time_value: Any) -> Optional[datetime]:
        """解析时间值"""
        if isinstance(time_value, datetime):
            return time_value
        if isinstance(time_value, str):
            formats = [
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y/%m/%d %H:%M",
                "%Y-%m-%d",
                "%Y/%m/%d",
                "%m/%d/%Y %H:%M:%S",
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(time_value.strip(), fmt)
                except ValueError:
                    continue
        return None

    def _detect_gaps_for_transfer(
        self,
        event: TransferEvent,
        physician_orders: list[PhysicianOrder]
    ) -> list[TransferGap]:
        """检测指定转科事件的药品衔接缺口"""
        gaps: list[TransferGap] = []

        # 获取转科前后时间窗口
        before_start = event.transfer_time - timedelta(days=self._transfer_window_days)
        after_end = event.transfer_time + timedelta(days=self._long_term_renew_threshold_days)

        # 筛选转科前后该患者的有效医嘱
        patient_orders = [o for o in physician_orders if o.patient_id == event.patient_id]
        before_orders = [
            o for o in patient_orders
            if o.order_time <= event.transfer_time and
            (o.end_time is None or o.end_time >= before_start) and
            o.status != "cancelled"
        ]
        after_orders = [
            o for o in patient_orders
            if o.order_time >= event.transfer_time and
            o.order_time <= after_end and
            o.status != "cancelled"
        ]

        # 构建转科前后药品集合
        before_meds = self._extract_medication_set(before_orders)
        after_meds = self._extract_medication_set(after_orders)

        # 检测"消失的药"：转出前有，转入后无，无明确停医嘱
        disappeared = self._detect_disappeared_medications(
            event, before_orders, before_meds, after_meds
        )
        gaps.extend(disappeared)

        # 检测"原方案未续"：长期医嘱转科后超过阈值未续用
        not_renewed = self._detect_not_renewed(
            event, before_orders, after_orders
        )
        gaps.extend(not_renewed)

        # 检测"剂量变化未告知"
        dose_changed = self._detect_dose_changes(
            event, before_orders, after_orders
        )
        gaps.extend(dose_changed)

        return gaps

    def _extract_medication_set(
        self,
        orders: list[PhysicianOrder]
    ) -> dict[str, list[PhysicianOrder]]:
        """提取医嘱中的药品集合"""
        result: dict[str, list[PhysicianOrder]] = {}
        for order in orders:
            if not order.medication:
                continue
            med_key = self._normalize_medication_name(order.medication)
            if med_key not in result:
                result[med_key] = []
            result[med_key].append(order)
        return result

    def _normalize_medication_name(self, name: str) -> str:
        """标准化药品名称"""
        if not name:
            return ""
        # 去除剂型、规格等后缀
        normalized = name.strip()
        suffixes = ["注射液", "片剂", "胶囊", "缓释片", "控释片", "口服液", "颗粒"]
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
        return normalized

    def _detect_disappeared_medications(
        self,
        event: TransferEvent,
        before_orders: list[PhysicianOrder],
        before_meds: dict[str, list[PhysicianOrder]],
        after_meds: dict[str, list[PhysicianOrder]]
    ) -> list[TransferGap]:
        """检测「消失的药」（转出前有、转入后无、无明确停医嘱）"""
        gaps: list[TransferGap] = []
        all_after_orders = set()

        for med_orders in after_meds.values():
            for order in med_orders:
                all_after_orders.add(order.order_id)

        for med_name, med_orders in before_meds.items():
            if not med_orders:
                continue

            # 检查转入后是否有该药
            if med_name in after_meds:
                continue

            # 检查是否有明确停医嘱
            has_explicit_stop = any(
                order.status == "cancelled" or
                (order.extra and order.extra.get("stop_reason"))
                for order in med_orders
            )
            if has_explicit_stop:
                continue

            # 检查长期医嘱是否在转科后被取消（cancelled）
            still_active_before = any(
                o.status == "executed" or o.status == "pending"
                for o in med_orders
            )
            if not still_active_before:
                continue

            # 收集相关医嘱 ID
            related_orders = [o.order_id for o in med_orders if o.order_id]

            # 判断严重级别
            severity = self._assess_medication_severity(med_name)

            gap = TransferGap(
                patient_id=event.patient_id,
                ward_id=event.to_ward_id,
                transfer_event=event,
                gap_subtype=GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED,
                medication=med_name,
                description=(
                    f"转科后「{med_name}」未继续使用。"
                    f"转科前最后一条医嘱时间：{med_orders[0].order_time.strftime('%Y-%m-%d %H:%M')}，"
                    f"转科时间：{event.transfer_time.strftime('%Y-%m-%d %H:%M')}，"
                    f"未查到转入病区后该药品的续用医嘱，也无明确停药记录。"
                ),
                severity=severity,
                related_orders=related_orders,
                suggestion=self._generate_suggestion(med_name, GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED, event),
                record_time=event.transfer_time,
            )
            gaps.append(gap)

        return gaps

    def _detect_not_renewed(
        self,
        event: TransferEvent,
        before_orders: list[PhysicianOrder],
        after_orders: list[PhysicianOrder]
    ) -> list[TransferGap]:
        """检测「原方案未续」（长期医嘱转科后超过阈值未续用）"""
        gaps: list[TransferGap] = []

        # 转科后阈值时间点
        renew_deadline = event.transfer_time + timedelta(days=self._long_term_renew_threshold_days)

        for order in before_orders:
            if not order.is_long_term():
                continue
            if not order.medication:
                continue

            med_name = self._normalize_medication_name(order.medication)

            # 检查转科后是否有该长期医嘱的续用
            renewed = any(
                o.medication and self._normalize_medication_name(o.medication) == med_name
                and o.order_time > event.transfer_time
                and o.order_time <= renew_deadline
                for o in after_orders
            )
            if renewed:
                continue

            # 检查原医嘱是否已自然结束
            if order.end_time and order.end_time < event.transfer_time:
                continue

            # 检查是否已取消
            if order.status == "cancelled":
                continue

            severity = self._assess_medication_severity(med_name)

            gap = TransferGap(
                patient_id=event.patient_id,
                ward_id=event.to_ward_id,
                transfer_event=event,
                gap_subtype=GAP_SUBTYPE_NOT_RENEWED,
                medication=med_name,
                description=(
                    f"长期医嘱「{med_name}」转科后超过 {self._long_term_renew_threshold_days} 天未续用。"
                    f"原医嘱开立时间：{order.order_time.strftime('%Y-%m-%d %H:%M')}，"
                    f"转科时间：{event.transfer_time.strftime('%Y-%m-%d %H:%M')}。"
                ),
                severity=severity,
                related_orders=[order.order_id] if order.order_id else [],
                suggestion=self._generate_suggestion(med_name, GAP_SUBTYPE_NOT_RENEWED, event),
                record_time=renew_deadline,
            )
            gaps.append(gap)

        return gaps

    def _detect_dose_changes(
        self,
        event: TransferEvent,
        before_orders: list[PhysicianOrder],
        after_orders: list[PhysicianOrder]
    ) -> list[TransferGap]:
        """检测「剂量变化未告知」（同一药品剂量发生变化）"""
        gaps: list[TransferGap] = []

        before_meds = self._extract_medication_set(before_orders)
        after_meds = self._extract_medication_set(after_orders)

        for med_name, before_med_list in before_meds.items():
            if not before_med_list:
                continue

            after_med_list = after_meds.get(med_name, [])

            # 获取转科前最后一条该药品的剂量
            before_doses = []
            for order in before_med_list:
                if order.dosage and order.order_time <= event.transfer_time:
                    try:
                        before_doses.append((order.order_time, float(order.dosage), order.order_id))
                    except (ValueError, TypeError):
                        pass

            if not before_doses:
                continue

            before_doses.sort(key=lambda x: x[0])
            last_before_dose = before_doses[-1][1]

            # 获取转科后该药品的剂量
            after_doses = []
            for order in after_med_list:
                if order.dosage and order.order_time >= event.transfer_time:
                    try:
                        after_doses.append((order.order_time, float(order.dosage), order.order_id))
                    except (ValueError, TypeError):
                        pass

            if not after_doses:
                continue

            after_doses.sort(key=lambda x: x[0])
            first_after_dose = after_doses[0][1]

            # 剂量变化超过 20% 视为显著变化
            if last_before_dose > 0:
                change_ratio = abs(first_after_dose - last_before_dose) / last_before_dose
                if change_ratio > 0.2:
                    severity = self._assess_medication_severity(med_name)

                    gap = TransferGap(
                        patient_id=event.patient_id,
                        ward_id=event.to_ward_id,
                        transfer_event=event,
                        gap_subtype=GAP_SUBTYPE_DOSE_CHANGED,
                        medication=med_name,
                        description=(
                            f"转科后「{med_name}」剂量发生变化，未见说明。"
                            f"转科前剂量：{last_before_dose}，转科后首日剂量：{first_after_dose}，"
                            f"变化幅度：{change_ratio * 100:.1f}%。"
                            f"转科时间：{event.transfer_time.strftime('%Y-%m-%d %H:%M')}。"
                        ),
                        severity=severity,
                        related_orders=(
                            [before_doses[-1][2]] +
                            [o[2] for o in after_doses if o[2]]
                        ),
                        suggestion=self._generate_suggestion(med_name, GAP_SUBTYPE_DOSE_CHANGED, event),
                        record_time=event.transfer_time,
                    )
                    gaps.append(gap)

        return gaps

    def _assess_medication_severity(self, medication_name: str) -> str:
        """评估药品严重级别"""
        high_risk_keywords = [
            "胰岛素", "硝苯地平", "多巴胺", "去甲肾上腺素",
            "肾上腺素", "胺碘酮", "西地兰", "吗啡", "杜冷丁",
            "肝素", "华法林", "万古霉素", "甘露醇"
        ]
        for keyword in high_risk_keywords:
            if keyword in medication_name:
                return Gap.SEVERITY_CRITICAL
        return Gap.SEVERITY_WARNING

    def _generate_suggestion(
        self,
        medication: str,
        gap_subtype: str,
        event: TransferEvent
    ) -> str:
        """生成处理建议"""
        if gap_subtype == GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED:
            return (
                f"「{medication}」转科后未继续使用，请核查："
                f"1)是否为病情变化需停药；2)是否漏开续用医嘱；"
                f"3)是否已改用同类药品。如为漏开，请联系原科室或管床医生补开医嘱。"
            )
        elif gap_subtype == GAP_SUBTYPE_NOT_RENEWED:
            return (
                f"长期医嘱「{medication}」转科后未续用，请联系管床医生确认："
                f"1)是否继续使用；2)是否需要调整剂量或换药。"
                f"接收到科室应主动与转出科室核对患者用药方案。"
            )
        elif gap_subtype == GAP_SUBTYPE_DOSE_CHANGED:
            return (
                f"「{medication}」转科后剂量发生变化，请核查："
                f"1)剂量调整是否因病情需要；2)是否有书面说明或口头交接；"
                f"3)新剂量是否符合该患者当前病情。如有疑问，联系管床医生确认。"
            )
        return "请核查转科交接记录，确认药品方案衔接完整。"

    def get_transfer_events(self) -> list[TransferEvent]:
        """获取所有转科事件"""
        return self._transfer_events.copy()

    def get_transfer_gaps(self) -> list[TransferGap]:
        """获取所有转科缺口"""
        return self._transfer_gaps.copy()

    def get_gaps_by_patient(self, patient_id: str) -> list[TransferGap]:
        """获取指定患者的转科缺口"""
        return [g for g in self._transfer_gaps if g.patient_id == patient_id]

    def get_icu_transfers(self) -> list[TransferEvent]:
        """获取 ICU 相关转科事件"""
        return [e for e in self._transfer_events if e.is_icu_transfer()]

    def to_gaps(self) -> list[Gap]:
        """将转科缺口转换为标准 Gap 对象列表"""
        gaps: list[Gap] = []

        for tg in self._transfer_gaps:
            gap = Gap(
                gap_id=f"transfer_{tg.patient_id}_{tg.gap_subtype}_{uuid.uuid4().hex[:6]}",
                gap_type=Gap.TYPE_TRANSFER_GAP,
                patient_id=tg.patient_id,
                ward_id=tg.ward_id,
                record_time=tg.record_time,
                description=tg.description,
                severity=tg.severity,
                related_records=[],
                related_orders=tg.related_orders,
                suggestion=tg.suggestion,
                extra={
                    "transfer_gap_subtype": tg.gap_subtype,
                    "from_ward": tg.transfer_event.from_ward_id,
                    "to_ward": tg.transfer_event.to_ward_id,
                    "transfer_time": tg.transfer_event.transfer_time.isoformat(),
                    "transfer_type": tg.transfer_event.transfer_type,
                }
            )
            gaps.append(gap)

        return gaps

    def get_transfer_summary(self) -> dict[str, Any]:
        """获取转科检测摘要统计"""
        return {
            "total_transfer_events": len(self._transfer_events),
            "icu_transfers": len(self.get_icu_transfers()),
            "total_transfer_gaps": len(self._transfer_gaps),
            "by_gap_subtype": {
                GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED: len([
                    g for g in self._transfer_gaps
                    if g.gap_subtype == GAP_SUBTYPE_STOPPED_NOT_DISCONTINUED
                ]),
                GAP_SUBTYPE_NOT_RENEWED: len([
                    g for g in self._transfer_gaps
                    if g.gap_subtype == GAP_SUBTYPE_NOT_RENEWED
                ]),
                GAP_SUBTYPE_DOSE_CHANGED: len([
                    g for g in self._transfer_gaps
                    if g.gap_subtype == GAP_SUBTYPE_DOSE_CHANGED
                ]),
            },
            "by_severity": {
                Gap.SEVERITY_CRITICAL: len([
                    g for g in self._transfer_gaps if g.severity == Gap.SEVERITY_CRITICAL
                ]),
                Gap.SEVERITY_WARNING: len([
                    g for g in self._transfer_gaps if g.severity == Gap.SEVERITY_WARNING
                ]),
                Gap.SEVERITY_INFO: len([
                    g for g in self._transfer_gaps if g.severity == Gap.SEVERITY_INFO
                ]),
            },
        }

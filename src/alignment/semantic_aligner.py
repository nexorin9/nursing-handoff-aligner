"""语义对齐引擎

基于名词字典将护理记录内容与医嘱内容映射到标准化语义空间，
检测名词链断裂（护理记录提到某药但医嘱无对应记录）。
"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from src.dictionaries.medication_dict import MedicationDict
from src.dictionaries.vital_sign_dict import VitalSignDict
from src.models.gap import Gap


@dataclass
class SemanticChain:
    """语义链

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        term_type: 术语类型（medication/vital_sign/procedure）
        normalized_term: 标准化术语名
        nursing_record_ids: 护理记录ID列表（提到该术语的）
        physician_order_ids: 医嘱ID列表（包含该术语的）
        record_times: 关联的时间列表
    """
    patient_id: str
    ward_id: str
    term_type: str
    normalized_term: str
    nursing_record_ids: list[str] = field(default_factory=list)
    physician_order_ids: list[str] = field(default_factory=list)
    record_times: list[datetime] = field(default_factory=list)

    # 术语类型常量
    TYPE_MEDICATION = "medication"
    TYPE_VITAL_SIGN = "vital_sign"
    TYPE_PROCEDURE = "procedure"


@dataclass
class SemanticChainBreak:
    """语义链断裂

    Attributes:
        patient_id: 患者ID
        ward_id: 病区ID
        term_type: 术语类型
        normalized_term: 标准化术语名
        break_type: 断裂类型
            - nursing_no_order: 护理记录提到但无对应医嘱
            - order_no_nursing: 医嘱开立但护理记录未提及（可能漏记）
        nursing_record_ids: 相关护理记录ID
        physician_order_ids: 相关医嘱ID
        description: 断裂描述
    """
    patient_id: str
    ward_id: str
    term_type: str
    normalized_term: str
    break_type: str
    nursing_record_ids: list[str] = field(default_factory=list)
    physician_order_ids: list[str] = field(default_factory=list)
    description: str = ""

    # 断裂类型常量
    BREAK_NURSING_NO_ORDER = "nursing_no_order"
    BREAK_ORDER_NO_NURSING = "order_no_nursing"


class SemanticAligner:
    """语义对齐引擎

    基于名词字典将护理记录内容与医嘱内容映射到标准化语义空间，
    检测语义链断裂。

    支持：
    - 护理记录内容解析（正则提取药品、检查项、体征）
    - 医嘱内容解析（正则提取药品、剂量、频次）
    - 名词链匹配（护理 term ↔ 医嘱 term 标准化对齐）
    - 名词链断裂检测（patient_id 内：护理提了X但医嘱无X）
    """

    # 药品剂量正则模式
    DOSAGE_PATTERN = re.compile(
        r'(\d+(?:\.\d+)?)\s*(mg|g|U|ml|ml|μg|mcg|mmol|L|mmol/L|mmHg|次|片|支|瓶|袋|单位)?'
    )

    # 频次正则模式
    FREQUENCY_PATTERNS = {
        "qd": re.compile(r'qd|每日\s*1|每日一次|1/日'),
        "bid": re.compile(r'bid|每日\s*2|每日两次|2/日'),
        "tid": re.compile(r'tid|每日\s*3|每日三次|3/日'),
        "qid": re.compile(r'qid|每日\s*4|每日四次|4/日'),
        "q12h": re.compile(r'q12h|每12小时'),
        "q8h": re.compile(r'q8h|每8小时'),
        "q6h": re.compile(r'q6h|每6小时'),
        "qn": re.compile(r'qn|每晚一次|睡前'),
        "prn": re.compile(r'prn|必要时'),
    }

    # 护理记录内容正则：提取药品名
    NURSING_MEDICATION_PATTERN = re.compile(
        r'(?:给?|予|投|注射|口服|吸入|外用|滴|涂)?'
        r'([\u4e00-\u9fa5]{2,8}(?:片|针|注射液|注射用|胶囊|颗粒|口服液|糖浆|软膏|滴眼|滴耳|贴|栓剂|粉针|粉)?)'
        r'(?:\d+(?:\.\d+)?(?:mg|g|U|ml|μg|mcg|次|片|支|瓶|袋|单位)?)?'
    )

    # 护理记录内容正则：提取生命体征（第一组捕获体征类型）
    NURSING_VITAL_PATTERN = re.compile(
        r'(体温|脉搏|心率|呼吸|血压|血氧|血糖|尿量|神志|瞳孔|体重|身高)'
        r'\s*[：:=]?\s*'
        r'\d+(?:\.\d+)?'
        r'(?:℃|°C|次/|mmHg|%人|次|ml|Kg|cm|m|kg)?'
    )

    # 医嘱内容解析正则
    ORDER_MEDICATION_PATTERN = re.compile(
        r'(?:开|嘱|予|给)?'
        r'([\u4e00-\u9fa5]{2,8}(?:片|针|注射液|注射用|胶囊|颗粒|口服液|糖浆|软膏|滴眼|滴耳|贴|栓剂|粉针|粉)?)'
        r'(?:\d+(?:\.\d+)?(?:mg|g|U|ml|μg|mcg|次|片|支|瓶|袋|单位))?'
    )

    def __init__(
        self,
        medication_dict: Optional[MedicationDict] = None,
        vital_sign_dict: Optional[VitalSignDict] = None,
        include_order_no_nursing: bool = True
    ):
        """初始化语义对齐引擎

        Args:
            medication_dict: 药品名标准化字典，默认创建新实例
            vital_sign_dict: 生命体征标准化字典，默认创建新实例
            include_order_no_nursing: 是否检测"医嘱有但护理未记录"的情况
        """
        self.medication_dict = medication_dict or MedicationDict()
        self.vital_sign_dict = vital_sign_dict or VitalSignDict()
        self.include_order_no_nursing = include_order_no_nursing
        self._chains: dict[str, dict[str, SemanticChain]] = {}  # patient_id -> {term -> chain}
        self._breaks: list[SemanticChainBreak] = []

    def align(
        self,
        nursing_records: list,
        physician_orders: list
    ) -> dict[str, dict[str, SemanticChain]]:
        """对齐护理记录和医嘱，构建语义链

        Args:
            nursing_records: 护理记录列表（NursingRecord对象）
            physician_orders: 医嘱列表（PhysicianOrder对象）

        Returns:
            以 patient_id 为键的 SemanticChain 字典
        """
        self._chains = {}
        self._breaks = []

        # 第一步：解析并构建语义链
        self._build_chains_from_nursing(nursing_records)
        self._build_chains_from_orders(physician_orders)

        # 第二步：检测语义链断裂
        self._detect_chain_breaks()

        return self._chains

    def _build_chains_from_nursing(self, nursing_records: list) -> None:
        """从护理记录构建语义链"""
        for record in nursing_records:
            patient_id = record.patient_id
            ward_id = record.ward_id

            if patient_id not in self._chains:
                self._chains[patient_id] = {}

            # 解析护理记录中的药品
            medications = self._extract_medications_from_content(record.content)
            for med in medications:
                normalized = self.medication_dict.normalize(med)
                if normalized:
                    self._add_to_chain(
                        patient_id, ward_id, normalized,
                        SemanticChain.TYPE_MEDICATION,
                        nursing_record_id=record.record_id,
                        record_time=record.record_time
                    )

            # 解析护理记录中的生命体征
            vitals = self._extract_vitals_from_content(record.content)
            for vital in vitals:
                normalized = self.vital_sign_dict.normalize(vital)
                if normalized:
                    self._add_to_chain(
                        patient_id, ward_id, normalized,
                        SemanticChain.TYPE_VITAL_SIGN,
                        nursing_record_id=record.record_id,
                        record_time=record.record_time
                    )

            # 同时检查 record.medications 字段（如果适配器已解析）
            for med in record.medications:
                normalized = self.medication_dict.normalize(med)
                if normalized:
                    self._add_to_chain(
                        patient_id, ward_id, normalized,
                        SemanticChain.TYPE_MEDICATION,
                        nursing_record_id=record.record_id,
                        record_time=record.record_time
                    )

    def _build_chains_from_orders(self, physician_orders: list) -> None:
        """从医嘱构建语义链"""
        for order in physician_orders:
            patient_id = order.patient_id
            ward_id = order.ward_id

            if patient_id not in self._chains:
                self._chains[patient_id] = {}

            # 从医嘱的 medication 字段获取药品名
            if order.medication:
                normalized = self.medication_dict.normalize(order.medication)
                if normalized:
                    self._add_to_chain(
                        patient_id, ward_id, normalized,
                        SemanticChain.TYPE_MEDICATION,
                        physician_order_id=order.order_id,
                        record_time=order.order_time
                    )

            # 从医嘱 content 解析药品
            medications = self._extract_medications_from_content(order.content)
            for med in medications:
                normalized = self.medication_dict.normalize(med)
                if normalized:
                    self._add_to_chain(
                        patient_id, ward_id, normalized,
                        SemanticChain.TYPE_MEDICATION,
                        physician_order_id=order.order_id,
                        record_time=order.order_time
                    )

    def _add_to_chain(
        self,
        patient_id: str,
        ward_id: str,
        normalized_term: str,
        term_type: str,
        nursing_record_id: Optional[str] = None,
        physician_order_id: Optional[str] = None,
        record_time: Optional[datetime] = None
    ) -> None:
        """添加到语义链"""
        if patient_id not in self._chains:
            self._chains[patient_id] = {}

        chain_key = f"{term_type}:{normalized_term}"

        if chain_key not in self._chains[patient_id]:
            self._chains[patient_id][chain_key] = SemanticChain(
                patient_id=patient_id,
                ward_id=ward_id,
                term_type=term_type,
                normalized_term=normalized_term
            )

        chain = self._chains[patient_id][chain_key]

        if nursing_record_id and nursing_record_id not in chain.nursing_record_ids:
            chain.nursing_record_ids.append(nursing_record_id)
        if physician_order_id and physician_order_id not in chain.physician_order_ids:
            chain.physician_order_ids.append(physician_order_id)
        if record_time and record_time not in chain.record_times:
            chain.record_times.append(record_time)

    def _detect_chain_breaks(self) -> None:
        """检测语义链断裂"""
        for patient_id, chains in self._chains.items():
            ward_id = ""  # 从 chain 获取

            for chain_key, chain in chains.items():
                if not chain.ward_id:
                    continue
                ward_id = chain.ward_id

                # 情况1：护理记录提到，但无对应医嘱
                if chain.nursing_record_ids and not chain.physician_order_ids:
                    # 注意：只有药品需要医嘱，生命体征不需要
                    if chain.term_type == SemanticChain.TYPE_MEDICATION:
                        break_info = SemanticChainBreak(
                            patient_id=patient_id,
                            ward_id=ward_id,
                            term_type=chain.term_type,
                            normalized_term=chain.normalized_term,
                            break_type=SemanticChainBreak.BREAK_NURSING_NO_ORDER,
                            nursing_record_ids=chain.nursing_record_ids,
                            physician_order_ids=[],
                            description=(
                                f"护理记录提及药品「{chain.normalized_term}」，"
                                f"但该患者无对应医嘱。可能存在药品漏开或记录错误。"
                            )
                        )
                        self._breaks.append(break_info)

                # 情况2：医嘱开立，但护理记录未提及（可能漏记）
                if (self.include_order_no_nursing and
                    not chain.nursing_record_ids and
                    chain.physician_order_ids):
                    if chain.term_type == SemanticChain.TYPE_MEDICATION:
                        break_info = SemanticChainBreak(
                            patient_id=patient_id,
                            ward_id=ward_id,
                            term_type=chain.term_type,
                            normalized_term=chain.normalized_term,
                            break_type=SemanticChainBreak.BREAK_ORDER_NO_NURSING,
                            nursing_record_ids=[],
                            physician_order_ids=chain.physician_order_ids,
                            description=(
                                f"医嘱开立「{chain.normalized_term}」，"
                                f"但护理记录未提及。可能是漏记或执行记录未上传。"
                            )
                        )
                        self._breaks.append(break_info)

    def _extract_medications_from_content(self, content: str) -> list[str]:
        """从文本内容中提取药品名

        Args:
            content: 文本内容

        Returns:
            提取到的药品名列表
        """
        if not content:
            return []

        medications = []

        # 使用正则提取
        matches = self.NURSING_MEDICATION_PATTERN.findall(content)
        medications.extend(matches)

        # 清理并去重
        cleaned = []
        seen = set()
        for med in medications:
            med = med.strip()
            if med and med not in seen and len(med) >= 2:
                seen.add(med)
                cleaned.append(med)

        return cleaned

    def _extract_vitals_from_content(self, content: str) -> list[str]:
        """从文本内容中提取生命体征

        Args:
            content: 文本内容

        Returns:
            提取到的体征类型列表
        """
        if not content:
            return []

        vitals = []

        # 使用正则提取体征类型（不是数值）
        matches = self.NURSING_VITAL_PATTERN.findall(content)
        vitals.extend(matches)

        # 清理并去重
        cleaned = []
        seen = set()
        for vital in vitals:
            vital = vital.strip()
            if vital and vital not in seen:
                seen.add(vital)
                cleaned.append(vital)

        return cleaned

    def get_chain(self, patient_id: str, term_type: str, normalized_term: str) -> Optional[SemanticChain]:
        """获取指定患者的指定语义链

        Args:
            patient_id: 患者ID
            term_type: 术语类型
            normalized_term: 标准化术语名

        Returns:
            SemanticChain 对象，若不存在则返回 None
        """
        if patient_id not in self._chains:
            return None
        chain_key = f"{term_type}:{normalized_term}"
        return self._chains[patient_id].get(chain_key)

    def get_all_chains(self, patient_id: str) -> dict[str, SemanticChain]:
        """获取指定患者的所有语义链

        Args:
            patient_id: 患者ID

        Returns:
            SemanticChain 字典
        """
        return self._chains.get(patient_id, {}).copy()

    def get_breaks(self) -> list[SemanticChainBreak]:
        """获取检测到的语义链断裂列表"""
        return self._breaks.copy()

    def to_gaps(self) -> list[Gap]:
        """将检测到的语义链断裂转换为 Gap 对象列表

        Returns:
            Gap 对象列表（仅包含语义链断裂类型）
        """
        gaps = []

        for break_info in self._breaks:
            # 计算严重级别
            severity = self._calculate_severity(break_info)

            # 生成建议
            suggestion = self._generate_suggestion(break_info)

            # 取最早的时间作为 record_time
            chain = None
            if break_info.patient_id in self._chains:
                chain_key = f"{break_info.term_type}:{break_info.normalized_term}"
                chain = self._chains[break_info.patient_id].get(chain_key)

            record_time = chain.record_times[0] if chain and chain.record_times else datetime.now()

            gap = Gap(
                gap_id=f"semantic_{break_info.patient_id}_{break_info.term_type}_{break_info.normalized_term}",
                gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
                patient_id=break_info.patient_id,
                ward_id=break_info.ward_id,
                record_time=record_time,
                description=break_info.description,
                severity=severity,
                related_records=break_info.nursing_record_ids,
                related_orders=break_info.physician_order_ids,
                suggestion=suggestion
            )
            gaps.append(gap)

        return gaps

    def _calculate_severity(self, break_info: SemanticChainBreak) -> str:
        """根据语义链断裂类型计算严重级别"""
        # 高危药品的断裂更严重
        if break_info.term_type == SemanticChain.TYPE_MEDICATION:
            if self.medication_dict.is_high_risk(break_info.normalized_term):
                return Gap.SEVERITY_CRITICAL

        # 医嘱开了但护理没记录（漏记）通常更严重
        if break_info.break_type == SemanticChainBreak.BREAK_ORDER_NO_NURSING:
            return Gap.SEVERITY_WARNING

        return Gap.SEVERITY_INFO

    def _generate_suggestion(self, break_info: SemanticChainBreak) -> str:
        """生成处理建议"""
        if break_info.break_type == SemanticChainBreak.BREAK_NURSING_NO_ORDER:
            if break_info.term_type == SemanticChain.TYPE_MEDICATION:
                if self.medication_dict.is_high_risk(break_info.normalized_term):
                    return (
                        f"【高危药品】护理记录提及「{break_info.normalized_term}」但无对应医嘱，"
                        f"请立即核查是否为漏开医嘱或记录错误，必要时联系管床医生补开医嘱。"
                    )
                return (
                    f"护理记录提及「{break_info.normalized_term}」但无对应医嘱，"
                    f"请核实药品使用情况，如有漏开请联系医生补开。"
                )
        else:  # BREAK_ORDER_NO_NURSING
            if break_info.term_type == SemanticChain.TYPE_MEDICATION:
                return (
                    f"医嘱开立「{break_info.normalized_term}」但护理记录未提及，"
                    f"请确认是否已执行并补记护理执行记录。"
                )
        return "请核实相关记录，必要时补充或修正。"

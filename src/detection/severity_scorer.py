"""Gap 严重级别评分器

根据缺口类型、持续时间、涉及药品危险性计算严重级别（INFO/WARNING/CRITICAL），
输出优先处理建议（基于规则，非 LLM）。
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Any

from src.models.gap import Gap


@dataclass
class MedicationRisk:
    """药品危险性系数

    Attributes:
        name: 药品名称
        risk_level: 危险性级别（CRITICAL/HIGH/MEDIUM/LOW）
        coefficient: 危险系数（用于计算）
        reason: 危险原因
    """
    name: str
    risk_level: str
    coefficient: float
    reason: str = ""

    # 危险级别常量
    LEVEL_CRITICAL = "CRITICAL"
    LEVEL_HIGH = "HIGH"
    LEVEL_MEDIUM = "MEDIUM"
    LEVEL_LOW = "LOW"

    # 级别对应系数
    COEFFICIENTS = {
        LEVEL_CRITICAL: 3.0,
        LEVEL_HIGH: 2.0,
        LEVEL_MEDIUM: 1.5,
        LEVEL_LOW: 1.0,
    }


class MedicationRiskDatabase:
    """药品危险性数据库

    预定义各药品的危险性系数，支持自定义添加。
    """

    # 高危药品（直接影响生命体征或需严格监测）
    HIGH_RISK_MEDICATIONS = {
        # 糖尿病用药
        "胰岛素": MedicationRisk("胰岛素", MedicationRisk.LEVEL_CRITICAL, 3.0, "低血糖风险高，需严密监测"),
        "降糖药": MedicationRisk("降糖药", MedicationRisk.LEVEL_HIGH, 2.0, "血糖波动风险"),
        "二甲双胍": MedicationRisk("二甲双胍", MedicationRisk.LEVEL_MEDIUM, 1.5, "需监测肾功能"),

        # 心血管用药
        "硝苯地平": MedicationRisk("硝苯地平", MedicationRisk.LEVEL_HIGH, 2.0, "血压波动风险"),
        "多巴胺": MedicationRisk("多巴胺", MedicationRisk.LEVEL_CRITICAL, 3.0, "强心升压药，剂量敏感"),
        "去甲肾上腺素": MedicationRisk("去甲肾上腺素", MedicationRisk.LEVEL_CRITICAL, 3.0, "升压药，渗漏可致组织坏死"),
        "肾上腺素": MedicationRisk("肾上腺素", MedicationRisk.LEVEL_CRITICAL, 3.0, "过敏性休克首选，剂量敏感"),
        "胺碘酮": MedicationRisk("胺碘酮", MedicationRisk.LEVEL_HIGH, 2.0, "心律失常药，心率监测必需"),
        "西地兰": MedicationRisk("西地兰", MedicationRisk.LEVEL_HIGH, 2.0, "强心药，中毒剂量与治疗剂量接近"),
        "硝酸甘油": MedicationRisk("硝酸甘油", MedicationRisk.LEVEL_MEDIUM, 1.5, "血压监测必需"),
        "呋塞米": MedicationRisk("呋塞米", MedicationRisk.LEVEL_MEDIUM, 1.5, "利尿剂，电解质紊乱风险"),

        # 镇痛镇静药
        "吗啡": MedicationRisk("吗啡", MedicationRisk.LEVEL_CRITICAL, 3.0, "呼吸抑制风险，成瘾性"),
        "杜冷丁": MedicationRisk("杜冷丁", MedicationRisk.LEVEL_CRITICAL, 3.0, "呼吸抑制风险，代谢产物有毒"),
        "地西泮": MedicationRisk("地西泮", MedicationRisk.LEVEL_MEDIUM, 1.5, "呼吸抑制风险"),
        "苯巴比妥": MedicationRisk("苯巴比妥", MedicationRisk.LEVEL_HIGH, 2.0, "呼吸抑制风险"),

        # 抗凝抗栓药
        "肝素": MedicationRisk("肝素", MedicationRisk.LEVEL_CRITICAL, 3.0, "出血风险极高"),
        "华法林": MedicationRisk("华法林", MedicationRisk.LEVEL_CRITICAL, 3.0, "出血风险，INR监测必需"),
        "抗凝药": MedicationRisk("抗凝药", MedicationRisk.LEVEL_CRITICAL, 3.0, "出血风险"),
        "溶栓药": MedicationRisk("溶栓药", MedicationRisk.LEVEL_CRITICAL, 3.0, "出血风险极高"),

        # 抗生素（部分高危）
        "万古霉素": MedicationRisk("万古霉素", MedicationRisk.LEVEL_HIGH, 2.0, "肾毒性，需血药浓度监测"),
        "庆大霉素": MedicationRisk("庆大霉素", MedicationRisk.LEVEL_HIGH, 2.0, "耳毒性肾毒性"),
        "阿米卡星": MedicationRisk("阿米卡星", MedicationRisk.LEVEL_HIGH, 2.0, "耳毒性肾毒性"),

        # 激素类
        "地塞米松": MedicationRisk("地塞米松", MedicationRisk.LEVEL_MEDIUM, 1.5, "血糖血压影响"),
        "甲泼尼龙": MedicationRisk("甲泼尼龙", MedicationRisk.LEVEL_MEDIUM, 1.5, "血糖血压影响"),
        "氢化可的松": MedicationRisk("氢化可的松", MedicationRisk.LEVEL_MEDIUM, 1.5, "电解质紊乱风险"),

        # 神经系统用药
        "甘露醇": MedicationRisk("甘露醇", MedicationRisk.LEVEL_HIGH, 2.0, "肾功能监测必需"),
        "尼莫地平": MedicationRisk("尼莫地平", MedicationRisk.LEVEL_MEDIUM, 1.5, "血压监测"),

        # 血液系统
        "铁剂": MedicationRisk("铁剂", MedicationRisk.LEVEL_LOW, 1.0, "胃肠道刺激"),
        "叶酸": MedicationRisk("叶酸", MedicationRisk.LEVEL_LOW, 1.0, "常规补充剂"),
        "维生素": MedicationRisk("维生素", MedicationRisk.LEVEL_LOW, 1.0, "常规补充剂"),
        "维生素B12": MedicationRisk("维生素B12", MedicationRisk.LEVEL_LOW, 1.0, "常规补充剂"),
        "维生素C": MedicationRisk("维生素C", MedicationRisk.LEVEL_LOW, 1.0, "常规补充剂"),
    }

    # 药品名称别名映射（标准化到主要名称）
    ALIAS_MAP = {
        "insulin": "胰岛素",
        "INS": "胰岛素",
        "Regular Insulin": "胰岛素",
        "NI": "胰岛素",
        "硝苯地平缓释片": "硝苯地平",
        "心痛定": "硝苯地平",
        "多巴酚丁胺": "多巴胺",
        "去甲肾": "去甲肾上腺素",
        "副肾": "肾上腺素",
        "可达龙": "胺碘酮",
        "西地兰": "西地兰",
        "强心": "西地兰",
        "吗啡": "吗啡",
        "杜冷丁": "杜冷丁",
        "度冷丁": "杜冷丁",
        "安定": "地西泮",
        "苯巴比妥": "苯巴比妥",
        "鲁米那": "苯巴比妥",
        "肝素": "肝素",
        "低分子肝素": "肝素",
        "华法林": "华法林",
        "万古": "万古霉素",
        "万古霉素": "万古霉素",
        "庆大": "庆大霉素",
        "阿米": "阿米卡星",
        "地米": "地塞米松",
        "甲强龙": "甲泼尼龙",
        "氢考": "氢化可的松",
        "甘露醇": "甘露醇",
        "尼莫同": "尼莫地平",
    }

    def __init__(self):
        self._custom_medications: dict[str, MedicationRisk] = {}

    def get_risk(self, medication_name: str) -> MedicationRisk:
        """获取药品危险性

        Args:
            medication_name: 药品名称

        Returns:
            MedicationRisk 对象（未注册药品返回 LOW 级别）
        """
        # 先检查别名映射
        normalized = self.ALIAS_MAP.get(medication_name, medication_name)

        # 检查自定义药品
        if normalized in self._custom_medications:
            return self._custom_medications[normalized]

        # 检查预定义药品
        if normalized in self.HIGH_RISK_MEDICATIONS:
            return self.HIGH_RISK_MEDICATIONS[normalized]

        # 模糊匹配（包含判断）
        for name, risk in self.HIGH_RISK_MEDICATIONS.items():
            if name in normalized or normalized in name:
                return risk

        # 未注册药品返回默认 LOW
        return MedicationRisk(
            name=medication_name,
            risk_level=MedicationRisk.LEVEL_LOW,
            coefficient=MedicationRisk.COEFFICIENTS[MedicationRisk.LEVEL_LOW],
            reason="未分类药品"
        )

    def add_medication(self, risk: MedicationRisk) -> None:
        """添加自定义药品危险性

        Args:
            risk: MedicationRisk 对象
        """
        self._custom_medications[risk.name] = risk

    def get_all_high_risk(self) -> list[MedicationRisk]:
        """获取所有高危药品列表"""
        result = []
        for risk in self.HIGH_RISK_MEDICATIONS.values():
            if risk.risk_level in (MedicationRisk.LEVEL_CRITICAL, MedicationRisk.LEVEL_HIGH):
                result.append(risk)
        result.extend([r for r in self._custom_medications.values()
                       if r.risk_level in (MedicationRisk.LEVEL_CRITICAL, MedicationRisk.LEVEL_HIGH)])
        return result


@dataclass
class SeverityScoreResult:
    """严重级别评分结果

    Attributes:
        original_severity: 原始严重级别
        calculated_severity: 计算后严重级别
        score: 最终评分
        risk_factors: 风险因子列表
        suggestions: 处理建议列表
        priority_rank: 优先级排名（1为最高）
    """
    original_severity: str
    calculated_severity: str
    score: float
    risk_factors: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    priority_rank: int = 0


class GapSeverityScorer:
    """Gap 严重级别评分器

    根据以下维度计算缺口的最终严重级别：
    - 缺口类型权重
    - 持续时间
    - 涉及药品危险性
    - 涉及生命体征异常程度

    输出优先处理建议（基于规则，非 LLM）。
    """

    # 缺口类型基础权重
    GAP_TYPE_BASE_WEIGHTS = {
        Gap.TYPE_TIME_CHAIN_BREAK: 1.0,
        Gap.TYPE_SEMANTIC_CHAIN_BREAK: 1.5,
        Gap.TYPE_QUANTITY_ANOMALY: 2.0,
        Gap.TYPE_TRANSFER_GAP: 1.8,
    }

    # 持续时间阈值（分钟）和对应系数
    DURATION_THRESHOLDS = [
        (30, 1.0),    # 30分钟内：正常系数
        (60, 1.2),    # 1小时内：×1.2
        (120, 1.5),   # 2小时内：×1.5
        (240, 2.0),   # 4小时内：×2.0
        (480, 2.5),   # 8小时内：×2.5
        (1440, 3.0),  # 24小时以上：×3.0
    ]

    # 评分阈值（将评分映射到严重级别）
    SCORE_THRESHOLDS = {
        2.0: Gap.SEVERITY_CRITICAL,  # ≥2.0 为危急
        1.5: Gap.SEVERITY_WARNING,   # ≥1.5 为警告
        0.0: Gap.SEVERITY_INFO,       # 其他为提示
    }

    # 建议模板
    SUGGESTION_TEMPLATES = {
        Gap.TYPE_TIME_CHAIN_BREAK: [
            "立即补充护理记录，确保时间连续性",
            "核实患者实际情况，确认无遗漏操作",
            "如涉及高危药品，增加巡视频率",
        ],
        Gap.TYPE_SEMANTIC_CHAIN_BREAK: [
            "核查医嘱执行情况，补充相关记录",
            "如药品已执行但未记录，立即补记",
            "确认是否存在漏开医嘱情况，联系医生",
            "高危药品需在30分钟内补充记录",
        ],
        Gap.TYPE_QUANTITY_ANOMALY: [
            "复测生命体征，确认数据准确性",
            "评估药品疗效，必要时通知医生调整方案",
            "加强监护，警惕病情变化",
            "立即通知值班医生",
        ],
        Gap.TYPE_TRANSFER_GAP: [
            "核查转科交接记录完整性",
            "确认原方案是否续用，联系原科室确认",
            "评估患者当前状态，与接收到医生沟通",
            "重点关注药品方案的衔接",
        ],
    }

    def __init__(self, risk_db: Optional[MedicationRiskDatabase] = None):
        """初始化评分器

        Args:
            risk_db: 药品危险性数据库，默认创建新实例
        """
        self._risk_db = risk_db or MedicationRiskDatabase()

    def score_gap(
        self,
        gap: Gap,
        duration_minutes: Optional[float] = None,
        involved_medications: Optional[list[str]] = None,
        vital_anomaly_level: Optional[str] = None
    ) -> SeverityScoreResult:
        """对单个 Gap 进行严重级别评分

        Args:
            gap: Gap 对象
            duration_minutes: 缺口持续时间（分钟），默认根据 record_time 估算
            involved_medications: 涉及的药品列表
            vital_anomaly_level: 生命体征异常级别（CRITICAL/HIGH/MEDIUM/LOW）

        Returns:
            SeverityScoreResult 评分结果
        """
        # 计算各维度得分
        type_score = self._calculate_type_score(gap.gap_type)
        duration_score = self._calculate_duration_score(duration_minutes, gap)
        medication_score = self._calculate_medication_score(involved_medications or [])
        vital_score = self._calculate_vital_score(vital_anomaly_level)

        # 综合评分
        final_score = type_score * duration_score * medication_score * vital_score

        # 风险因子列表
        risk_factors = []
        if type_score > 1.0:
            risk_factors.append(f"缺口类型：{gap.get_gap_type_display()}（权重×{type_score}）")
        if duration_score > 1.0:
            risk_factors.append(f"持续时间过长（系数×{duration_score}）")
        if medication_score > 1.0:
            risk_factors.append(f"涉及高危药品（系数×{medication_score}）")
        if vital_score > 1.0:
            risk_factors.append(f"生命体征异常（系数×{vital_score}）")

        # 计算最终严重级别
        calculated_severity = self._score_to_severity(final_score)

        # 生成建议
        suggestions = self._generate_suggestions(gap, involved_medications, calculated_severity)

        return SeverityScoreResult(
            original_severity=gap.severity,
            calculated_severity=calculated_severity,
            score=round(final_score, 2),
            risk_factors=risk_factors,
            suggestions=suggestions,
            priority_rank=0  # 稍后计算
        )

    def score_gaps(
        self,
        gaps: list[Gap],
        durations: Optional[dict[str, float]] = None,
        medications: Optional[dict[str, list[str]]] = None,
        vital_levels: Optional[dict[str, str]] = None
    ) -> list[SeverityScoreResult]:
        """对多个 Gap 进行评分并计算优先级

        Args:
            gaps: Gap 列表
            durations: {gap_id: duration_minutes} 缺口持续时间字典
            medications: {gap_id: [medication_names]} 涉及药品字典
            vital_levels: {gap_id: anomaly_level} 生命体征异常级别字典

        Returns:
            评分结果列表（按 priority_rank 排序）
        """
        results = []

        for gap in gaps:
            duration = durations.get(gap.gap_id) if durations else None
            meds = medications.get(gap.gap_id, []) if medications else []
            vital = vital_levels.get(gap.gap_id) if vital_levels else None

            result = self.score_gap(gap, duration, meds, vital)
            results.append(result)

        # 按评分排序计算优先级
        results.sort(key=lambda r: r.score, reverse=True)
        for i, result in enumerate(results):
            result.priority_rank = i + 1

        return results

    def apply_scores_to_gaps(
        self,
        gaps: list[Gap],
        durations: Optional[dict[str, float]] = None,
        medications: Optional[dict[str, list[str]]] = None,
        vital_levels: Optional[dict[str, str]] = None,
        overwrite_original: bool = False
    ) -> list[Gap]:
        """对 Gap 列表评分并更新严重级别和建议

        Args:
            gaps: Gap 列表
            durations: {gap_id: duration_minutes} 缺口持续时间字典
            medications: {gap_id: [medication_names]} 涉及药品字典
            vital_levels: {gap_id: anomaly_level} 生命体征异常级别字典
            overwrite_original: 是否覆盖原始严重级别（默认仅更新 suggestion）

        Returns:
            更新后的 Gap 列表
        """
        # 先获取原始顺序的结果（score_gaps会对结果排序）
        raw_results = []
        for gap in gaps:
            duration = durations.get(gap.gap_id) if durations else None
            meds = medications.get(gap.gap_id, []) if medications else []
            vital = vital_levels.get(gap.gap_id) if vital_levels else None
            result = self.score_gap(gap, duration, meds, vital)
            raw_results.append(result)

        # 按评分排序计算优先级
        sorted_results = sorted(raw_results, key=lambda r: r.score, reverse=True)
        for i, result in enumerate(sorted_results):
            result.priority_rank = i + 1

        # 按 gaps 原始顺序建立 gap_id 到结果的映射
        gap_result_map = {}
        for i, gap in enumerate(gaps):
            if i < len(raw_results):
                gap_result_map[gap.gap_id] = raw_results[i]

        for gap in gaps:
            result = gap_result_map.get(gap.gap_id)
            if result:
                # 更新建议
                gap.suggestion = "；".join(result.suggestions)

                # 可选：更新严重级别
                if overwrite_original:
                    gap.severity = result.calculated_severity

        return gaps

    def _calculate_type_score(self, gap_type: str) -> float:
        """计算缺口类型得分"""
        return self.GAP_TYPE_BASE_WEIGHTS.get(gap_type, 1.0)

    def _calculate_duration_score(self, duration_minutes: Optional[float], gap: Gap) -> float:
        """计算持续时间得分"""
        if duration_minutes is None:
            # 默认：根据 record_time 估算（假设超过2小时为持续缺口）
            duration_minutes = 150.0  # 默认2.5小时

        for threshold, coefficient in self.DURATION_THRESHOLDS:
            if duration_minutes <= threshold:
                return coefficient

        # 超过最大阈值
        return self.DURATION_THRESHOLDS[-1][1]

    def _calculate_medication_score(self, medications: list[str]) -> float:
        """计算药品危险性得分（取最大值）"""
        if not medications:
            return 1.0

        max_coefficient = 1.0
        for med in medications:
            risk = self._risk_db.get_risk(med)
            if risk.coefficient > max_coefficient:
                max_coefficient = risk.coefficient

        return max_coefficient

    def _calculate_vital_score(self, vital_anomaly_level: Optional[str]) -> float:
        """计算生命体征异常得分"""
        if not vital_anomaly_level:
            return 1.0

        level_coefficients = {
            "CRITICAL": 2.0,
            "HIGH": 1.5,
            "MEDIUM": 1.2,
            "LOW": 1.0,
        }

        return level_coefficients.get(vital_anomaly_level, 1.0)

    def _score_to_severity(self, score: float) -> str:
        """将评分映射到严重级别"""
        for threshold, severity in self.SCORE_THRESHOLDS.items():
            if score >= threshold:
                return severity
        return Gap.SEVERITY_INFO

    def _generate_suggestions(
        self,
        gap: Gap,
        medications: Optional[list[str]],
        calculated_severity: str
    ) -> list[str]:
        """生成处理建议"""
        suggestions = []

        # 获取该缺口类型的建议模板
        templates = self.SUGGESTION_TEMPLATES.get(
            gap.gap_type,
            ["核实相关记录，确认缺口情况"]
        )

        # 根据严重级别选择建议数量
        if calculated_severity == Gap.SEVERITY_CRITICAL:
            # 危急：包含所有建议 + 强调
            suggestions.extend(templates)
            suggestions.append("【紧急】立即处理，优先处理！")
        elif calculated_severity == Gap.SEVERITY_WARNING:
            # 警告：主要建议
            suggestions.extend(templates[:2])
            suggestions.append("【重要】当日处理")
        else:
            # 提示：简化建议
            suggestions.append(templates[0])
            suggestions.append("择期处理")

        # 如果涉及高危药品，增加针对性建议
        if medications:
            for med in medications:
                risk = self._risk_db.get_risk(med)
                if risk.risk_level in (MedicationRisk.LEVEL_CRITICAL, MedicationRisk.LEVEL_HIGH):
                    suggestions.append(f"注意监测{risk.name}相关指标：{risk.reason}")

        return suggestions[:4]  # 最多4条建议

    def get_risk_summary(self, gaps: list[Gap]) -> dict[str, Any]:
        """获取风险摘要统计

        Args:
            gaps: Gap 列表

        Returns:
            包含风险统计的字典
        """
        summary = {
            "total_gaps": len(gaps),
            "by_original_severity": {
                Gap.SEVERITY_CRITICAL: 0,
                Gap.SEVERITY_WARNING: 0,
                Gap.SEVERITY_INFO: 0,
            },
            "high_risk_medications_involved": set(),
            "critical_gaps": [],
            "warning_gaps": [],
        }

        for gap in gaps:
            if gap.severity == Gap.SEVERITY_CRITICAL:
                summary["by_original_severity"][Gap.SEVERITY_CRITICAL] += 1
                summary["critical_gaps"].append(gap.gap_id)
            elif gap.severity == Gap.SEVERITY_WARNING:
                summary["by_original_severity"][Gap.SEVERITY_WARNING] += 1
                summary["warning_gaps"].append(gap.gap_id)
            else:
                summary["by_original_severity"][Gap.SEVERITY_INFO] += 1

            # 收集涉及的高危药品
            if gap.extra and "medications" in gap.extra:
                for med in gap.extra.get("medications", []):
                    risk = self._risk_db.get_risk(med)
                    if risk.risk_level in (MedicationRisk.LEVEL_CRITICAL, MedicationRisk.LEVEL_HIGH):
                        summary["high_risk_medications_involved"].add(med)

        # 转换为列表
        summary["high_risk_medications_involved"] = list(summary["high_risk_medications_involved"])

        return summary


def estimate_duration(gap: Gap, reference_time: Optional[datetime] = None) -> float:
    """估算缺口持续时间

    Args:
        gap: Gap 对象
        reference_time: 参考时间（默认使用当前时间）

    Returns:
        持续时间（分钟）
    """
    if reference_time is None:
        reference_time = datetime.now()

    if isinstance(gap.record_time, datetime):
        delta = reference_time - gap.record_time
        return delta.total_seconds() / 60.0

    return 0.0
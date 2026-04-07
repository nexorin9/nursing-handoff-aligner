"""GapSeverityScorer 单元测试"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from src.detection.severity_scorer import (
    GapSeverityScorer,
    MedicationRisk,
    MedicationRiskDatabase,
    SeverityScoreResult,
    estimate_duration,
)
from src.models.gap import Gap


class TestMedicationRiskDatabase:
    """MedicationRiskDatabase 测试"""

    def test_get_risk_high_risk_medication(self):
        """测试获取高危药品危险性"""
        db = MedicationRiskDatabase()
        risk = db.get_risk("胰岛素")

        assert risk.name == "胰岛素"
        assert risk.risk_level == MedicationRisk.LEVEL_CRITICAL
        assert risk.coefficient == 3.0

    def test_get_risk_low_risk_medication(self):
        """测试获取低危药品危险性"""
        db = MedicationRiskDatabase()
        risk = db.get_risk("维生素")

        assert risk.name == "维生素"
        assert risk.risk_level == MedicationRisk.LEVEL_LOW
        assert risk.coefficient == 1.0

    def test_get_risk_unknown_medication(self):
        """测试获取未知药品危险性（应返回 LOW）"""
        db = MedicationRiskDatabase()
        risk = db.get_risk("未知药品XYZ")

        assert risk.risk_level == MedicationRisk.LEVEL_LOW
        assert risk.coefficient == 1.0

    def test_get_risk_with_alias(self):
        """测试别名映射"""
        db = MedicationRiskDatabase()
        risk = db.get_risk("INS")

        assert risk.name == "胰岛素"
        assert risk.risk_level == MedicationRisk.LEVEL_CRITICAL

    def test_get_risk_fuzzy_match(self):
        """测试模糊匹配"""
        db = MedicationRiskDatabase()
        risk = db.get_risk("胰岛素注射液")

        assert risk.name == "胰岛素"
        assert risk.risk_level == MedicationRisk.LEVEL_CRITICAL

    def test_add_custom_medication(self):
        """测试添加自定义药品"""
        db = MedicationRiskDatabase()
        custom_risk = MedicationRisk("阿司匹林", MedicationRisk.LEVEL_HIGH, 2.0, "抗血小板")
        db.add_medication(custom_risk)

        risk = db.get_risk("阿司匹林")
        assert risk.risk_level == MedicationRisk.LEVEL_HIGH
        assert risk.coefficient == 2.0

    def test_get_all_high_risk(self):
        """测试获取所有高危药品"""
        db = MedicationRiskDatabase()
        high_risk = db.get_all_high_risk()

        assert len(high_risk) > 0
        for risk in high_risk:
            assert risk.risk_level in (MedicationRisk.LEVEL_CRITICAL, MedicationRisk.LEVEL_HIGH)


class TestGapSeverityScorer:
    """GapSeverityScorer 测试"""

    def test_scorer_init(self):
        """测试评分器初始化"""
        scorer = GapSeverityScorer()
        assert scorer._risk_db is not None

    def test_calculate_type_score_semantic_break(self):
        """测试语义链断裂类型得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_type_score(Gap.TYPE_SEMANTIC_CHAIN_BREAK)
        assert score == 1.5

    def test_calculate_type_score_quantity_anomaly(self):
        """测试数量链异常类型得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_type_score(Gap.TYPE_QUANTITY_ANOMALY)
        assert score == 2.0

    def test_calculate_type_score_unknown(self):
        """测试未知类型得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_type_score("unknown_type")
        assert score == 1.0

    def test_calculate_duration_score_short(self):
        """测试短时间持续得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_duration_score(20.0, None)
        assert score == 1.0

    def test_calculate_duration_score_medium(self):
        """测试中等时间持续得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_duration_score(90.0, None)
        assert score == 1.5

    def test_calculate_duration_score_long(self):
        """测试长时间持续得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_duration_score(300.0, None)
        assert score == 2.5

    def test_calculate_duration_score_default(self):
        """测试默认持续时间得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_duration_score(None, None)
        # 默认150分钟落在120-240区间，对应系数2.0
        assert score == 2.0

    def test_calculate_medication_score_empty(self):
        """测试无药品得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_medication_score([])
        assert score == 1.0

    def test_calculate_medication_score_single(self):
        """测试单个药品得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_medication_score(["胰岛素"])
        assert score == 3.0

    def test_calculate_medication_score_multiple(self):
        """测试多个药品得分（取最大值）"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_medication_score(["维生素", "胰岛素"])
        assert score == 3.0  # 取最大值

    def test_calculate_vital_score_none(self):
        """测试无生命体征异常得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_vital_score(None)
        assert score == 1.0

    def test_calculate_vital_score_critical(self):
        """测试危急级别生命体征异常得分"""
        scorer = GapSeverityScorer()
        score = scorer._calculate_vital_score("CRITICAL")
        assert score == 2.0

    def test_score_to_severity_critical(self):
        """测试评分转危急级别"""
        scorer = GapSeverityScorer()
        severity = scorer._score_to_severity(2.5)
        assert severity == Gap.SEVERITY_CRITICAL

    def test_score_to_severity_warning(self):
        """测试评分转警告级别"""
        scorer = GapSeverityScorer()
        severity = scorer._score_to_severity(1.8)
        assert severity == Gap.SEVERITY_WARNING

    def test_score_to_severity_info(self):
        """测试评分转提示级别"""
        scorer = GapSeverityScorer()
        severity = scorer._score_to_severity(1.2)
        assert severity == Gap.SEVERITY_INFO


class TestGapSeverityScorerIntegration:
    """GapSeverityScorer 集成测试"""

    def test_score_gap_basic(self):
        """测试单个 Gap 评分"""
        gap = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now() - timedelta(hours=3),
            description="时间链断裂测试",
            severity=Gap.SEVERITY_INFO
        )

        scorer = GapSeverityScorer()
        result = scorer.score_gap(gap, duration_minutes=180.0)

        assert result.original_severity == Gap.SEVERITY_INFO
        assert result.score > 0
        assert len(result.suggestions) > 0
        assert len(result.risk_factors) > 0

    def test_score_gap_with_high_risk_medication(self):
        """测试涉及高危药品的 Gap 评分"""
        gap = Gap(
            gap_id="g2",
            gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now() - timedelta(hours=1),
            description="胰岛素语义断裂",
            severity=Gap.SEVERITY_WARNING
        )

        scorer = GapSeverityScorer()
        result = scorer.score_gap(
            gap,
            duration_minutes=60.0,
            involved_medications=["胰岛素"]
        )

        # 语义链断裂基础分1.5 × 持续时间1.2 × 高危药品3.0 × 体征1.0 = 5.4
        assert result.score >= 4.0
        assert result.calculated_severity == Gap.SEVERITY_CRITICAL
        # 风险因子包含"涉及高危药品"
        assert any("高危药品" in f for f in result.risk_factors)

    def test_score_gaps_priority_ranking(self):
        """测试多 Gap 优先级排序"""
        gaps = [
            Gap(
                gap_id="g1",
                gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
                patient_id="p1",
                ward_id="w1",
                record_time=datetime.now(),
                description="test1",
                severity=Gap.SEVERITY_INFO
            ),
            Gap(
                gap_id="g2",
                gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
                patient_id="p1",
                ward_id="w1",
                record_time=datetime.now(),
                description="test2",
                severity=Gap.SEVERITY_WARNING
            ),
        ]

        scorer = GapSeverityScorer()
        results = scorer.score_gaps(gaps)

        assert len(results) == 2
        # 评分高的排在前面
        assert results[0].priority_rank == 1
        assert results[1].priority_rank == 2

    def test_apply_scores_to_gaps(self):
        """测试批量评分并更新 Gap"""
        gaps = [
            Gap(
                gap_id="g1",
                gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
                patient_id="p1",
                ward_id="w1",
                record_time=datetime.now(),
                description="test1",
                severity=Gap.SEVERITY_INFO
            ),
            Gap(
                gap_id="g2",
                gap_type=Gap.TYPE_QUANTITY_ANOMALY,
                patient_id="p1",
                ward_id="w1",
                record_time=datetime.now(),
                description="test2",
                severity=Gap.SEVERITY_WARNING
            ),
        ]

        scorer = GapSeverityScorer()
        updated_gaps = scorer.apply_scores_to_gaps(
            gaps,
            durations={"g1": 60.0, "g2": 180.0},
            medications={"g2": ["胰岛素"]},
            overwrite_original=True
        )

        assert all(g.suggestion for g in updated_gaps)
        # g2 涉及胰岛素，数量异常基础分2.0，持续3h系数2.0，胰岛素系数3.0
        # 2.0×2.0×3.0=12.0 >= 2.0，应为CRITICAL
        g2_updated = next(g for g in updated_gaps if g.gap_id == "g2")
        assert g2_updated.severity == Gap.SEVERITY_CRITICAL

    def test_get_risk_summary(self):
        """测试风险摘要统计"""
        gaps = [
            Gap(
                gap_id="g1",
                gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
                patient_id="p1",
                ward_id="w1",
                record_time=datetime.now(),
                description="test1",
                severity=Gap.SEVERITY_CRITICAL
            ),
            Gap(
                gap_id="g2",
                gap_type=Gap.TYPE_SEMANTIC_CHAIN_BREAK,
                patient_id="p1",
                ward_id="w1",
                record_time=datetime.now(),
                description="test2",
                severity=Gap.SEVERITY_WARNING
            ),
        ]

        # 设置涉及药品
        gaps[1].extra = {"medications": ["胰岛素"]}

        scorer = GapSeverityScorer()
        summary = scorer.get_risk_summary(gaps)

        assert summary["total_gaps"] == 2
        assert summary["by_original_severity"][Gap.SEVERITY_CRITICAL] == 1
        assert summary["by_original_severity"][Gap.SEVERITY_WARNING] == 1
        assert "胰岛素" in summary["high_risk_medications_involved"]


class TestEstimateDuration:
    """estimate_duration 函数测试"""

    def test_estimate_duration_with_datetime(self):
        """测试有 record_time 的情况"""
        gap = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime.now() - timedelta(hours=2),
            description="test",
            severity=Gap.SEVERITY_INFO
        )

        duration = estimate_duration(gap)
        # 2小时 = 120分钟，误差±1分钟
        assert 119 <= duration <= 121

    def test_estimate_duration_with_reference(self):
        """测试指定参考时间"""
        gap = Gap(
            gap_id="g1",
            gap_type=Gap.TYPE_TIME_CHAIN_BREAK,
            patient_id="p1",
            ward_id="w1",
            record_time=datetime(2024, 1, 1, 12, 0, 0),
            description="test",
            severity=Gap.SEVERITY_INFO
        )

        reference = datetime(2024, 1, 1, 14, 0, 0)
        duration = estimate_duration(gap, reference)
        # 2小时 = 120分钟
        assert duration == 120.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
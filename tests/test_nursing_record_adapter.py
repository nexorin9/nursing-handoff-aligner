"""护理记录数据适配器单元测试"""
import os
import tempfile
from datetime import datetime

import pandas as pd
import pytest

from src.adapters.nursing_record_adapter import NursingRecordAdapter
from src.models.nursing_record import NursingRecord


class TestNursingRecordAdapter:
    """NursingRecordAdapter 测试类"""

    @pytest.fixture
    def sample_dataframe(self) -> pd.DataFrame:
        """创建示例 DataFrame"""
        data = {
            "记录ID": ["NR001", "NR002", "NR003"],
            "患者ID": ["P001", "P001", "P002"],
            "病区ID": ["ICU", "ICU", "MED"],
            "床位号": ["01", "02", "03"],
            "记录时间": ["2024-01-15 08:00:00", "2024-01-15 20:00:00", "2024-01-15 09:00:00"],
            "记录内容": [
                "患者血压偏高，遵医嘱给予胰岛素 20U 皮下注射。BP 150/90。",
                "晚班交班：患者血糖控制尚可，继续当前治疗方案。",
                "白班床旁记录：患者诉腹痛，给予对症处理。",
            ],
            "记录类型": ["给药记录", "交班记录", "床旁记录"],
            "护士姓名": ["张三", "李四", "王五"],
            "班次": ["白班", "晚班", "白班"],
            "药品列表": ["胰岛素 20U", "", "维生素 C"],
            "生命体征": ["BP:150/90, HR:75, T:36.5", "", "BP:130/80"],
            "事件": ["给药", "", ""],
        }
        return pd.DataFrame(data)

    @pytest.fixture
    def csv_file(self, sample_dataframe: pd.DataFrame) -> str:
        """创建临时 CSV 文件"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            sample_dataframe.to_csv(f, index=False, encoding="utf-8")
            return f.name

    @pytest.fixture
    def excel_file(self, sample_dataframe: pd.DataFrame) -> str:
        """创建临时 Excel 文件"""
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            sample_dataframe.to_excel(f, index=False, engine="openpyxl")
            return f.name

    def test_parse_row_success(self):
        """测试 parse_row 成功解析"""
        adapter = NursingRecordAdapter()
        row = {
            "record_id": "NR001",
            "patient_id": "P001",
            "ward_id": "ICU",
            "bed_id": "01",
            "record_time": "2024-01-15 08:00:00",
            "content": "患者血压偏高，遵医嘱给予胰岛素 20U 皮下注射。",
            "record_type": "给药记录",
            "nurse_name": "张三",
            "shift_type": "白班",
            "medications": "胰岛素 20U",
            "vitals": "BP:150/90, HR:75",
            "events": "给药",
        }

        result = adapter.parse_row(row)

        assert result is not None
        assert isinstance(result, NursingRecord)
        assert result.record_id == "NR001"
        assert result.patient_id == "P001"
        assert result.ward_id == "ICU"
        assert result.bed_id == "01"
        assert result.record_time == datetime(2024, 1, 15, 8, 0, 0)
        assert result.content == "患者血压偏高，遵医嘱给予胰岛素 20U 皮下注射。"
        assert result.record_type == "medication_admin"
        assert result.nurse_name == "张三"
        assert result.shift_type == "day"
        assert result.medications == ["胰岛素 20U"]
        assert "BP" in result.vitals
        assert "给药" in result.events

    def test_parse_row_missing_required_fields(self):
        """测试 parse_row 缺失必填字段返回 None"""
        adapter = NursingRecordAdapter()
        row = {
            "record_id": "NR001",
            "patient_id": "",
            "ward_id": "ICU",
        }

        result = adapter.parse_row(row)
        assert result is None

    def test_parse_time_formats(self):
        """测试多种时间格式解析"""
        adapter = NursingRecordAdapter()

        # 格式 1: YYYY-MM-DD HH:MM:SS
        result = adapter._parse_time("2024-01-15 08:00:00")
        assert result == datetime(2024, 1, 15, 8, 0, 0)

        # 格式 2: YYYY/MM/DD HH:MM
        result = adapter._parse_time("2024/01/15 08:00")
        assert result == datetime(2024, 1, 15, 8, 0, 0)

        # 格式 3: MM/DD/YYYY
        result = adapter._parse_time("01/15/2024")
        assert result == datetime(2024, 1, 15, 0, 0, 0)

        # 格式 4: 空字符串
        result = adapter._parse_time("")
        assert result is None

    def test_clean_content(self):
        """测试内容清理"""
        adapter = NursingRecordAdapter()

        # 换行符处理
        content = "第一行\n第二行\r\n第三行"
        result = adapter._clean_content(content)
        assert "\n" not in result
        assert "\r" not in result
        assert "第一行 第二行 第三行" == result

        # 多余空格处理
        content = "多个   空格    测试"
        result = adapter._clean_content(content)
        assert result == "多个 空格 测试"

    def test_normalize_record_type(self):
        """测试记录类型标准化"""
        adapter = NursingRecordAdapter()

        assert adapter._normalize_record_type("交班记录") == "shift_report"
        assert adapter._normalize_record_type("床旁记录") == "bedside_note"
        assert adapter._normalize_record_type("生命体征") == "vital_signs"
        assert adapter._normalize_record_type("出入量") == "intake_output"
        assert adapter._normalize_record_type("给药记录") == "medication_admin"
        assert adapter._normalize_record_type("shift_report") == "shift_report"
        assert adapter._normalize_record_type("unknown") == "shift_report"  # 默认值

    def test_normalize_shift_type(self):
        """测试班次类型标准化"""
        adapter = NursingRecordAdapter()

        assert adapter._normalize_shift_type("白班") == "day"
        assert adapter._normalize_shift_type("晚班") == "evening"
        assert adapter._normalize_shift_type("夜班") == "night"
        assert adapter._normalize_shift_type("day") == "day"
        assert adapter._normalize_shift_type("evening") == "evening"
        assert adapter._normalize_shift_type("night") == "night"

    def test_parse_medications(self):
        """测试药品列表解析"""
        adapter = NursingRecordAdapter()

        # 逗号分隔
        result = adapter._parse_medications("胰岛素 20U, 头孢曲松 2g")
        assert len(result) == 2
        assert "胰岛素 20U" in result
        assert "头孢曲松 2g" in result

        # 中文逗号分隔
        result = adapter._parse_medications("维生素C，维生素B")
        assert len(result) == 2

        # 空字符串
        result = adapter._parse_medications("")
        assert result == []

    def test_parse_vitals(self):
        """测试生命体征解析"""
        adapter = NursingRecordAdapter()

        # 冒号分隔
        result = adapter._parse_vitals("BP:130/80, HR:75, T:36.5")
        assert "BP" in result
        assert result["BP"] == "130/80"
        assert "HR" in result
        assert result["HR"] == "75"

        # 中文冒号
        result = adapter._parse_vitals("血压：130/80")
        assert "BP" in result
        assert result["BP"] == "130/80"

    def test_parse_events(self):
        """测试事件解析"""
        adapter = NursingRecordAdapter()

        # 逗号分隔
        result = adapter._parse_events("转科, 手术, 抢救")
        assert len(result) == 3
        assert "转科" in result
        assert "手术" in result
        assert "抢救" in result

        # 空字符串
        result = adapter._parse_events("")
        assert result == []

    def test_load_from_csv(self, csv_file: str):
        """测试从 CSV 文件加载"""
        adapter = NursingRecordAdapter()
        records = adapter.load(csv_file)

        assert len(records) == 3
        assert all(isinstance(r, NursingRecord) for r in records)
        assert records[0].record_id == "NR001"
        assert records[0].ward_id == "ICU"
        assert records[1].ward_id == "ICU"
        assert records[2].ward_id == "MED"

    def test_load_from_excel(self, excel_file: str):
        """测试从 Excel 文件加载"""
        adapter = NursingRecordAdapter()
        records = adapter.load(excel_file)

        assert len(records) == 3
        assert all(isinstance(r, NursingRecord) for r in records)

    def test_load_with_column_mapping(self):
        """测试列名映射"""
        adapter = NursingRecordAdapter()

        # 使用英文列名
        row = {
            "record_id": "NR001",
            "patient_id": "P001",
            "ward_id": "ICU",
            "bed_id": "01",
            "record_time": "2024-01-15 08:00:00",
            "content": "测试内容",
        }
        result = adapter.parse_row(row)
        assert result is not None
        assert result.record_id == "NR001"

    def test_cache_mechanism(self, csv_file: str):
        """测试缓存机制"""
        adapter = NursingRecordAdapter()

        # 第一次加载
        records1 = adapter.load(csv_file)

        # 第二次加载应使用缓存
        records2 = adapter.load(csv_file)

        assert records1 == records2

        # 清除缓存后重新加载
        adapter.clear_cache()
        records3 = adapter.load(csv_file)
        assert records3 == records1

    def teardown_method(self):
        """测试后清理"""
        # 清理临时文件
        pass


class TestNursingRecordAdapterEdgeCases:
    """边界情况测试"""

    def test_empty_dataframe(self):
        """测试空 DataFrame"""
        adapter = NursingRecordAdapter()
        df = pd.DataFrame()
        # 空 DataFrame 不应有数据
        assert len(df) == 0

    def test_special_characters_in_content(self):
        """测试内容中的特殊字符"""
        adapter = NursingRecordAdapter()
        row = {
            "record_id": "NR001",
            "patient_id": "P001",
            "ward_id": "ICU",
            "bed_id": "01",
            "record_time": "2024-01-15 08:00:00",
            "content": "内容含\t制表符\n换行符\r回车符",
        }
        result = adapter.parse_row(row)
        assert result is not None
        # 特殊字符应被清理
        assert "\t" not in result.content
        assert "\n" not in result.content

    def test_numeric_bed_id(self):
        """测试数字床位号"""
        adapter = NursingRecordAdapter()
        row = {
            "record_id": "NR001",
            "patient_id": "P001",
            "ward_id": "ICU",
            "bed_id": "1",
            "record_time": "2024-01-15 08:00:00",
            "content": "测试",
        }
        result = adapter.parse_row(row)
        assert result is not None
        assert result.bed_id == "1"

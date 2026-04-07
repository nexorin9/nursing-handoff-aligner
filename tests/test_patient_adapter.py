"""患者适配器单元测试"""
import os
import tempfile
from datetime import datetime

import pandas as pd
import pytest

from src.adapters.patient_adapter import PatientAdapter


class TestPatientAdapter:
    """PatientAdapter 单元测试"""

    @pytest.fixture
    def temp_csv_file(self):
        """创建临时 CSV 测试文件"""
        data = {
            "患者ID": ["P001", "P002", "P003", "P004"],
            "病区ID": ["ICU", "MED", "SUR", "ICU"],
            "床位号": ["ICU-01", "MED-05", "SUR-03", "ICU-02"],
            "姓名": ["张三", "李四", "王五", "赵六"],
            "性别": ["男", "女", "男", "女"],
            "年龄": ["65", "45", "58", "72"],
            "入院时间": [
                "2024-01-15 10:30:00",
                "2024-02-20 14:00:00",
                "2024-03-10 09:00:00",
                "2024-01-20 11:00:00",
            ],
            "出院时间": [
                "2024-01-25 10:00:00",
                "",
                "",
                "2024-02-01 15:00:00",
            ],
            "诊断": ["肺炎", "糖尿病", "胆结石", "心梗"],
            "患者类型": ["住院", "住院", "住院", "门诊"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        yield temp_path

        # 清理
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    @pytest.fixture
    def temp_excel_file(self):
        """创建临时 Excel 测试文件"""
        data = {
            "患者ID": ["P005", "P006"],
            "病区ID": ["CCU", "NICU"],
            "床位号": ["CCU-01", "NICU-01"],
            "姓名": ["孙七", "周八"],
            "性别": ["male", "female"],
            "年龄": ["55", "3"],
            "入院时间": ["2024/03/15 10:30:00", "2024/03/20 14:00:00"],
            "出院时间": ["", ""],
            "诊断": ["冠心病", "肺炎"],
            "患者类型": ["inpatient", "inpatient"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".xlsx", delete=False
        ) as f:
            # pandas to_excel 需要路径字符串
            temp_path = f.name

        df.to_excel(temp_path, index=False, engine="openpyxl")

        yield temp_path

        # 清理
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    @pytest.fixture
    def temp_ward_mapping_csv(self):
        """创建临时病区映射表 CSV 文件"""
        data = {
            "ward_id": ["ICU", "MED", "SUR", "CCU", "NICU"],
            "ward_name": [
                "重症监护室",
                "内科病区",
                "外科病区",
                "心脏监护室",
                "新生儿监护室",
            ],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        yield temp_path

        # 清理
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    def test_load_from_csv(self, temp_csv_file):
        """测试从 CSV 文件加载患者数据"""
        adapter = PatientAdapter()
        patients = adapter.load(temp_csv_file)

        assert len(patients) == 4
        assert patients[0].patient_id == "P001"
        assert patients[0].ward_id == "ICU"
        assert patients[0].bed_id == "ICU-01"
        assert patients[0].name == "张三"
        assert patients[0].gender == "male"
        assert patients[0].age == 65
        assert patients[0].diagnosis == "肺炎"
        assert patients[0].patient_type == "inpatient"

    def test_load_from_excel(self, temp_excel_file):
        """测试从 Excel 文件加载患者数据"""
        adapter = PatientAdapter()
        patients = adapter.load(temp_excel_file)

        assert len(patients) == 2
        assert patients[0].patient_id == "P005"
        assert patients[0].gender == "male"
        assert patients[0].age == 55

    def test_discharge_time_parsing(self, temp_csv_file):
        """测试出院时间解析（空值应返回 None）"""
        adapter = PatientAdapter()
        patients = adapter.load(temp_csv_file)

        # P001 有出院时间
        assert patients[0].discharge_time is not None
        # P002 无出院时间
        assert patients[2].discharge_time is None

    def test_gender_normalization(self):
        """测试性别标准化"""
        adapter = PatientAdapter()

        # 测试各种性别输入
        assert adapter._normalize_gender("男") == "male"
        assert adapter._normalize_gender("女") == "female"
        assert adapter._normalize_gender("male") == "male"
        assert adapter._normalize_gender("female") == "female"
        assert adapter._normalize_gender("m") == "male"
        assert adapter._normalize_gender("f") == "female"

    def test_patient_type_normalization(self):
        """测试患者类型标准化"""
        adapter = PatientAdapter()

        assert adapter._normalize_patient_type("住院") == "inpatient"
        assert adapter._normalize_patient_type("门诊") == "outpatient"
        assert adapter._normalize_patient_type("inpatient") == "inpatient"
        assert adapter._normalize_patient_type("outpatient") == "outpatient"

    def test_age_parsing(self):
        """测试年龄解析"""
        adapter = PatientAdapter()

        assert adapter._parse_age("65") == 65
        assert adapter._parse_age("  45  ") == 45
        assert adapter._parse_age("3岁") == 3
        assert adapter._parse_age("58周岁") == 58
        assert adapter._parse_age("") == 0
        assert adapter._parse_age("abc") == 0

    def test_time_parsing(self):
        """测试时间解析"""
        adapter = PatientAdapter()

        # 有效时间格式
        result = adapter._parse_time("2024-01-15 10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

        result = adapter._parse_time("2024/03/20 14:00:00")
        assert result is not None
        assert result.year == 2024

        result = adapter._parse_time("2024-03-10")
        assert result is not None

        result = adapter._parse_time("03/15/2024")
        assert result is not None

        # 无效时间
        assert adapter._parse_time("") is None
        assert adapter._parse_time("invalid") is None

    def test_ward_mapping(self, temp_ward_mapping_csv):
        """测试病区映射表加载"""
        adapter = PatientAdapter()
        mapping = adapter.load_ward_mapping(temp_ward_mapping_csv)

        assert len(mapping) == 5
        assert mapping["ICU"] == "重症监护室"
        assert mapping["MED"] == "内科病区"
        assert mapping["SUR"] == "外科病区"

        # 测试 get_ward_name
        assert adapter.get_ward_name("ICU") == "重症监护室"
        assert adapter.get_ward_name("UNKNOWN") == "UNKNOWN"

        # 测试 get_ward_id
        assert adapter.get_ward_id("内科病区") == "MED"
        assert adapter.get_ward_id("未知病区") is None

    def test_cache_behavior(self, temp_csv_file):
        """测试缓存行为"""
        adapter = PatientAdapter()

        # 第一次加载
        patients1 = adapter.load(temp_csv_file)
        assert len(patients1) == 4

        # 第二次加载（应使用缓存）
        patients2 = adapter.load(temp_csv_file)
        assert len(patients2) == 4

        # 验证是同一个对象（缓存）
        assert patients1 is patients2

        # 清除缓存后重新加载
        adapter.clear_cache()
        patients3 = adapter.load(temp_csv_file)
        assert len(patients3) == 4
        # 验证不是同一个对象（重新加载）
        assert patients1 is not patients3

    def test_parse_row_missing_patient_id(self):
        """测试缺少患者ID时返回 None"""
        adapter = PatientAdapter()

        row = {
            "patient_id": "",
            "ward_id": "ICU",
            "name": "测试",
            "gender": "male",
            "age": "30",
        }
        result = adapter.parse_row(row)
        assert result is None

    def test_parse_row_with_minimal_data(self):
        """测试最小必需字段"""
        adapter = PatientAdapter()

        row = {
            "patient_id": "P100",
        }
        result = adapter.parse_row(row)
        assert result is not None
        assert result.patient_id == "P100"
        assert result.ward_id == "未知"
        assert result.name == "未知"
        assert result.gender == "male"
        assert result.age == 0

    def test_field_mapping(self, temp_csv_file):
        """测试字段名映射"""
        # 使用原始列名创建测试数据
        data = {
            "patient_id": ["P200"],
            "ward_id": ["ICU"],
            "bed_id": ["ICU-01"],
            "name": ["测试"],
            "gender": ["male"],
            "age": ["40"],
            "admission_time": ["2024-01-01"],
            "discharge_time": [""],
            "diagnosis": ["测试诊断"],
            "patient_type": ["inpatient"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        try:
            adapter = PatientAdapter()
            patients = adapter.load(temp_path)
            assert len(patients) == 1
            assert patients[0].patient_id == "P200"
        finally:
            os.unlink(temp_path)


class TestPatientModelValidation:
    """Patient 模型验证测试"""

    def test_valid_patient(self):
        """测试有效患者数据"""
        from src.models.patient import Patient

        patient = Patient(
            patient_id="P001",
            ward_id="ICU",
            bed_id="ICU-01",
            name="张三",
            gender="male",
            age=65,
            admission_time=datetime.now(),
            discharge_time=None,
        )
        assert patient.patient_id == "P001"
        assert patient.is_inpatient()
        assert not patient.is_discharged()

    def test_invalid_gender(self):
        """测试无效性别"""
        from src.models.patient import Patient

        with pytest.raises(ValueError):
            Patient(
                patient_id="P001",
                ward_id="ICU",
                bed_id="ICU-01",
                name="张三",
                gender="unknown",
                age=65,
                admission_time=datetime.now(),
                discharge_time=None,
            )

    def test_invalid_age(self):
        """测试无效年龄"""
        from src.models.patient import Patient

        with pytest.raises(ValueError):
            Patient(
                patient_id="P001",
                ward_id="ICU",
                bed_id="ICU-01",
                name="张三",
                gender="male",
                age=200,
                admission_time=datetime.now(),
                discharge_time=None,
            )

    def test_get_stay_days(self):
        """测试住院天数计算"""
        from src.models.patient import Patient

        admission = datetime(2024, 1, 1)
        discharge = datetime(2024, 1, 10)

        patient = Patient(
            patient_id="P001",
            ward_id="ICU",
            bed_id="ICU-01",
            name="张三",
            gender="male",
            age=65,
            admission_time=admission,
            discharge_time=discharge,
        )
        assert patient.get_stay_days() == 9

    def test_discharged_patient(self):
        """测试出院患者"""
        from src.models.patient import Patient

        patient = Patient(
            patient_id="P001",
            ward_id="ICU",
            bed_id="ICU-01",
            name="张三",
            gender="male",
            age=65,
            admission_time=datetime(2024, 1, 1),
            discharge_time=datetime(2024, 1, 10),
        )
        assert patient.is_discharged()
        assert patient.get_stay_days() == 9


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
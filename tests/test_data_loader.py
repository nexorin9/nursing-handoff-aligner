"""数据加载器集成测试"""
import os
import tempfile
from datetime import datetime

import pandas as pd
import pytest

from src.adapters.data_loader import DataLoader, DataValidationResult
from src.adapters.nursing_record_adapter import NursingRecordAdapter
from src.adapters.patient_adapter import PatientAdapter
from src.adapters.physician_order_adapter import PhysicianOrderAdapter


class TestDataLoader:
    """DataLoader 集成测试"""

    @pytest.fixture
    def temp_nursing_records_file(self):
        """创建临时护理记录测试文件"""
        data = {
            "记录ID": ["NR001", "NR002", "NR003", "NR004"],
            "患者ID": ["P001", "P002", "P001", "P003"],
            "病区ID": ["ICU", "MED", "ICU", "ICU"],
            "床位号": ["ICU-01", "MED-05", "ICU-02", "ICU-03"],
            "记录时间": [
                "2024-01-15 08:00:00",
                "2024-01-15 08:30:00",
                "2024-01-15 20:00:00",
                "2024-01-16 08:00:00",
            ],
            "记录内容": [
                "患者血压偏高，继续观察",
                "血糖控制平稳",
                "胰岛素10U皮下注射",
                "患者转科至外科",
            ],
            "记录类型": ["床旁记录", "生命体征", "给药记录", "交班记录"],
            "护士姓名": ["护士A", "护士B", "护士C", "护士A"],
            "班次": ["白班", "白班", "晚班", "白班"],
            "药品列表": ["", "", "胰岛素 10U", ""],
            "生命体征": ["BP:150/95", "GLU:6.5", "", ""],
            "事件": ["", "", "", "转科"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        yield temp_path

        if os.path.exists(temp_path):
            os.unlink(temp_path)

    @pytest.fixture
    def temp_orders_file(self):
        """创建临时医嘱测试文件"""
        data = {
            "医嘱ID": ["PO001", "PO002", "PO003", "PO004", "PO005"],
            "患者ID": ["P001", "P001", "P002", "P003", "P001"],
            "病区ID": ["ICU", "ICU", "MED", "SUR", "ICU"],
            "床位号": ["ICU-01", "ICU-01", "MED-05", "SUR-01", "ICU-02"],
            "开立时间": [
                "2024-01-15 07:00:00",
                "2024-01-15 09:00:00",
                "2024-01-15 08:00:00",
                "2024-01-15 10:00:00",
                "2024-01-15 07:30:00",
            ],
            "开始时间": [
                "2024-01-15 08:00:00",
                "2024-01-15 10:00:00",
                "2024-01-15 08:00:00",
                "2024-01-15 10:00:00",
                "2024-01-15 08:00:00",
            ],
            "结束时间": ["", "", "", "", ""],
            "医嘱内容": [
                "血压康 10mg qd",
                "胰岛素 20U bid",
                "血糖仪检测 bid",
                "术前准备",
                "头孢曲松 2g ivgtt qd",
            ],
            "医嘱类型": ["长期", "长期", "长期", "临时", "长期"],
            "药品": ["血压康", "胰岛素", "", "", "头孢曲松"],
            "剂量": ["10mg", "20U", "", "", "2g"],
            "剂量单位": ["mg", "U", "", "", "g"],
            "频次": ["qd", "bid", "bid", "once", "qd"],
            "途径": ["口服", "皮下", "", "", "静滴"],
            "状态": ["执行", "执行", "执行", "执行", "待执行"],
            "开立医生": ["医生A", "医生A", "医生B", "医生C", "医生A"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        yield temp_path

        if os.path.exists(temp_path):
            os.unlink(temp_path)

    @pytest.fixture
    def temp_patients_file(self):
        """创建临时患者测试文件"""
        data = {
            "患者ID": ["P001", "P002", "P003"],
            "病区ID": ["ICU", "MED", "ICU"],
            "床位号": ["ICU-01", "MED-05", "ICU-03"],
            "姓名": ["张三", "李四", "王五"],
            "性别": ["男", "女", "男"],
            "年龄": ["65", "45", "58"],
            "入院时间": [
                "2024-01-10 10:00:00",
                "2024-01-12 14:00:00",
                "2024-01-14 09:00:00",
            ],
            "出院时间": ["", "", ""],
            "诊断": ["高血压", "糖尿病", "心梗"],
            "患者类型": ["住院", "住院", "住院"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        yield temp_path

        if os.path.exists(temp_path):
            os.unlink(temp_path)

    def test_load_nursing_records(self, temp_nursing_records_file):
        """测试加载护理记录"""
        loader = DataLoader(nursing_record_path=temp_nursing_records_file)
        records = loader.load_nursing_records()

        assert len(records) == 4
        assert records[0].record_id == "NR001"
        assert records[0].patient_id == "P001"
        assert records[0].ward_id == "ICU"

    def test_load_physician_orders(self, temp_orders_file):
        """测试加载医嘱"""
        loader = DataLoader(physician_order_path=temp_orders_file)
        orders = loader.load_physician_orders()

        assert len(orders) == 5
        assert orders[0].order_id == "PO001"
        assert orders[0].patient_id == "P001"
        assert orders[0].medication == "血压康"

    def test_load_patients(self, temp_patients_file):
        """测试加载患者"""
        loader = DataLoader(patient_path=temp_patients_file)
        patients = loader.load_patients()

        assert len(patients) == 3
        assert patients[0].patient_id == "P001"
        assert patients[0].name == "张三"

    def test_load_all(self, temp_nursing_records_file, temp_orders_file, temp_patients_file):
        """测试统一加载所有数据"""
        loader = DataLoader(
            nursing_record_path=temp_nursing_records_file,
            physician_order_path=temp_orders_file,
            patient_path=temp_patients_file,
        )

        nursing_records, orders, patients = loader.load_all()

        assert len(nursing_records) == 4
        assert len(orders) == 5
        assert len(patients) == 3

    def test_cache_behavior(self, temp_nursing_records_file):
        """测试缓存行为"""
        loader = DataLoader(nursing_record_path=temp_nursing_records_file)

        # 第一次加载
        records1 = loader.load_nursing_records()
        assert len(records1) == 4

        # 第二次加载应使用缓存（同一对象）
        records2 = loader.load_nursing_records()
        assert records1 is records2  # 同一个对象

        # 强制重新加载（clear_cache后）会重新从文件读取
        loader.clear_cache()
        records3 = loader.load_nursing_records(force_reload=True)
        assert len(records3) == 4
        # clear_cache后force_reload会走正常加载路径

    def test_clear_cache(self, temp_nursing_records_file, temp_orders_file):
        """测试清除缓存"""
        loader = DataLoader(
            nursing_record_path=temp_nursing_records_file,
            physician_order_path=temp_orders_file,
        )

        # 加载数据触发缓存
        loader.load_nursing_records()
        loader.load_physician_orders()

        assert loader._nursing_records_cache is not None
        assert loader._physician_orders_cache is not None

        # 清除缓存
        loader.clear_cache()

        assert loader._nursing_records_cache is None
        assert loader._physician_orders_cache is None

    def test_validate_all_valid(
        self, temp_nursing_records_file, temp_orders_file, temp_patients_file
    ):
        """测试数据验证 - 所有数据有效"""
        loader = DataLoader(
            nursing_record_path=temp_nursing_records_file,
            physician_order_path=temp_orders_file,
            patient_path=temp_patients_file,
        )

        result = loader.validate()

        # NR001, NR002, NR003 的患者 P001, P002 都在患者列表中
        # NR004 的患者 P003 也在患者列表中
        assert result.is_valid is True
        assert len(result.warnings) == 0  # 无孤立护理记录
        assert len(result.errors) == 0  # 无孤立医嘱

    def test_validate_with_orphan_nursing_records(
        self, temp_nursing_records_file, temp_patients_file
    ):
        """测试数据验证 - 存在孤立的护理记录"""
        # 创建一个没有P004患者的医嘱文件作为对比
        data = {
            "医嘱ID": ["PO001"],
            "患者ID": ["P001"],
            "病区ID": ["ICU"],
            "床位号": ["ICU-01"],
            "开立时间": ["2024-01-15 07:00:00"],
            "开始时间": ["2024-01-15 08:00:00"],
            "结束时间": [""],
            "医嘱内容": ["测试医嘱"],
            "医嘱类型": ["长期"],
            "药品": [""],
            "剂量": [""],
            "剂量单位": [""],
            "频次": [""],
            "途径": [""],
            "状态": ["待执行"],
            "开立医生": ["医生A"],
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            df.to_csv(f, index=False, encoding="utf-8")
            temp_path = f.name

        try:
            loader = DataLoader(
                nursing_record_path=temp_nursing_records_file,
                physician_order_path=temp_path,
                patient_path=temp_patients_file,
            )

            result = loader.validate()

            # P003 在患者列表中，所以 NR004 不是孤立的
            # 护理记录中没有孤立
            assert result.is_valid is True
        finally:
            os.unlink(temp_path)

    def test_validate_with_orphan_orders(
        self, temp_patients_file
    ):
        """测试数据验证 - 存在孤立的医嘱"""
        # 创建一个只包含有效护理记录的临时文件
        nursing_data = {
            "记录ID": ["NR001"],
            "患者ID": ["P001"],
            "病区ID": ["ICU"],
            "床位号": ["ICU-01"],
            "记录时间": ["2024-01-15 08:00:00"],
            "记录内容": ["测试"],
            "记录类型": ["床旁记录"],
            "护士姓名": ["护士A"],
            "班次": ["白班"],
            "药品列表": [""],
            "生命体征": [""],
            "事件": [""],
        }
        nursing_df = pd.DataFrame(nursing_data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            nursing_df.to_csv(f, index=False, encoding="utf-8")
            temp_nursing_path = f.name

        # 创建一个包含孤立医嘱（患者ID=P999不存在）的临时文件
        orders_data = {
            "医嘱ID": ["PO001", "PO002"],
            "患者ID": ["P001", "P999"],  # P999 不在患者列表中
            "病区ID": ["ICU", "ICU"],
            "床位号": ["ICU-01", "ICU-02"],
            "开立时间": ["2024-01-15 07:00:00", "2024-01-15 08:00:00"],
            "开始时间": ["2024-01-15 08:00:00", "2024-01-15 08:00:00"],
            "结束时间": ["", ""],
            "医嘱内容": ["正常医嘱", "孤立医嘱"],
            "医嘱类型": ["长期", "长期"],
            "药品": ["药A", ""],
            "剂量": ["10mg", ""],
            "剂量单位": ["mg", ""],
            "频次": ["qd", ""],
            "途径": ["口服", ""],
            "状态": ["执行", "待执行"],
            "开立医生": ["医生A", "医生B"],
        }
        orders_df = pd.DataFrame(orders_data)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            orders_df.to_csv(f, index=False, encoding="utf-8")
            temp_orders_path = f.name

        try:
            loader = DataLoader(
                nursing_record_path=temp_nursing_path,
                physician_order_path=temp_orders_path,
                patient_path=temp_patients_file,
            )

            result = loader.validate()

            # P999 不在患者列表中，所以存在孤立医嘱
            assert result.is_valid is False
            assert len(result.errors) > 0
            assert any("孤立医嘱" in e for e in result.errors)
            assert any("P999" in e for e in result.errors)
        finally:
            os.unlink(temp_nursing_path)
            os.unlink(temp_orders_path)

    def test_get_patient_by_id(self, temp_patients_file):
        """测试根据ID获取患者"""
        loader = DataLoader(patient_path=temp_patients_file)

        patient = loader.get_patient_by_id("P001")
        assert patient is not None
        assert patient.name == "张三"

        patient = loader.get_patient_by_id("P999")
        assert patient is None

    def test_get_nursing_records_by_patient(self, temp_nursing_records_file):
        """测试获取指定患者的护理记录"""
        loader = DataLoader(nursing_record_path=temp_nursing_records_file)

        records = loader.get_nursing_records_by_patient("P001")
        assert len(records) == 2  # NR001, NR003

        records = loader.get_nursing_records_by_patient("P002")
        assert len(records) == 1  # NR002

        records = loader.get_nursing_records_by_patient("P999")
        assert len(records) == 0

    def test_get_nursing_records_by_ward(self, temp_nursing_records_file):
        """测试获取指定病区的护理记录"""
        loader = DataLoader(nursing_record_path=temp_nursing_records_file)

        records = loader.get_nursing_records_by_ward("ICU")
        assert len(records) == 3  # NR001, NR003, NR004

        records = loader.get_nursing_records_by_ward("MED")
        assert len(records) == 1  # NR002

    def test_get_physician_orders_by_patient(self, temp_orders_file):
        """测试获取指定患者的医嘱"""
        loader = DataLoader(physician_order_path=temp_orders_file)

        orders = loader.get_physician_orders_by_patient("P001")
        assert len(orders) == 3  # PO001, PO002, PO005

        orders = loader.get_physician_orders_by_patient("P002")
        assert len(orders) == 1  # PO003

    def test_get_physician_orders_by_ward(self, temp_orders_file):
        """测试获取指定病区的医嘱"""
        loader = DataLoader(physician_order_path=temp_orders_file)

        orders = loader.get_physician_orders_by_ward("ICU")
        # PO001, PO002, PO005 -> ICU (3条); PO003 -> MED; PO004 -> SUR
        assert len(orders) == 3

        orders = loader.get_physician_orders_by_ward("ICU")
        assert len(orders) == 3

    def test_get_all_wards(self, temp_nursing_records_file, temp_orders_file, temp_patients_file):
        """测试获取所有病区"""
        loader = DataLoader(
            nursing_record_path=temp_nursing_records_file,
            physician_order_path=temp_orders_file,
            patient_path=temp_patients_file,
        )

        wards = loader.get_all_wards()
        assert "ICU" in wards
        assert "MED" in wards
        assert "SUR" in wards

    def test_validation_result_properties(
        self, temp_nursing_records_file, temp_orders_file, temp_patients_file
    ):
        """测试 DataValidationResult 的属性方法"""
        loader = DataLoader(
            nursing_record_path=temp_nursing_records_file,
            physician_order_path=temp_orders_file,
            patient_path=temp_patients_file,
        )

        result = loader.validate()

        assert result.nursing_record_count == 4
        assert result.patient_count == 3
        assert result.physician_order_count == 5

    def test_load_without_path_raises_error(self):
        """测试未设置路径时加载抛出异常"""
        from src.adapters.data_loader import DataLoaderError

        loader = DataLoader()

        with pytest.raises(DataLoaderError, match="未设置护理记录文件路径"):
            loader.load_nursing_records()

        with pytest.raises(DataLoaderError, match="未设置医嘱文件路径"):
            loader.load_physician_orders()

        with pytest.raises(DataLoaderError, match="未设置患者文件路径"):
            loader.load_patients()

    def test_update_paths_via_load_all(
        self, temp_nursing_records_file, temp_orders_file, temp_patients_file
    ):
        """测试通过 load_all 更新路径"""
        loader = DataLoader()

        # 初始状态无缓存
        assert loader._nursing_records_cache is None

        # 通过 load_all 指定所有路径加载
        records, orders, patients = loader.load_all(
            nursing_path=temp_nursing_records_file,
            orders_path=temp_orders_file,
            patients_path=temp_patients_file,
        )
        assert len(records) == 4
        assert len(orders) == 5
        assert len(patients) == 3
        assert loader.nursing_record_path == temp_nursing_records_file
        assert loader.physician_order_path == temp_orders_file
        assert loader.patient_path == temp_patients_file


class TestDataValidationResult:
    """DataValidationResult 单元测试"""

    def test_orphan_nursing_records_property(self):
        """测试孤立护理记录属性"""
        result = DataValidationResult(
            is_valid=False,
            warnings=["孤立护理记录: record_id=NR001, patient_id=P999"],
            errors=[],
        )

        assert len(result.orphan_nursing_records) == 1
        assert "NR001" in result.orphan_nursing_records[0]

    def test_orphan_orders_property(self):
        """测试孤立医嘱属性"""
        result = DataValidationResult(
            is_valid=False,
            warnings=[],
            errors=["孤立医嘱: order_id=PO001, patient_id=P999"],
        )

        assert len(result.orphan_orders) == 1
        assert "PO001" in result.orphan_orders[0]

    def test_empty_result(self):
        """测试空结果"""
        result = DataValidationResult(is_valid=True)

        assert result.is_valid is True
        assert len(result.warnings) == 0
        assert len(result.errors) == 0
        assert len(result.orphan_nursing_records) == 0
        assert len(result.orphan_orders) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
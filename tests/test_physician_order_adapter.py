"""医生医嘱数据适配器单元测试"""
import os
import tempfile
from datetime import datetime

import pandas as pd
import pytest

from src.adapters.physician_order_adapter import PhysicianOrderAdapter
from src.models.physician_order import PhysicianOrder


class TestPhysicianOrderAdapter:
    """PhysicianOrderAdapter 单元测试"""

    @pytest.fixture
    def adapter(self):
        """创建适配器实例"""
        return PhysicianOrderAdapter()

    @pytest.fixture
    def sample_data(self):
        """生成示例数据"""
        return [
            {
                "order_id": "ORD001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "start_time": "2024-01-15 08:00:00",
                "end_time": "2024-01-20 08:00:00",
                "content": "胰岛素 20U bid 皮下",
                "order_type": "long_term",
                "medication": "胰岛素",
                "dosage": "20",
                "dosage_unit": "U",
                "frequency": "bid",
                "route": "皮下",
                "status": "pending",
                "physician_name": "张三",
            },
            {
                "order_id": "ORD002",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 09:00:00",
                "start_time": "2024-01-15 09:00:00",
                "end_time": "",
                "content": "头孢曲松 2g 静注 qd",
                "order_type": "long_term",
                "medication": "头孢曲松",
                "dosage": "2",
                "dosage_unit": "g",
                "frequency": "qd",
                "route": "静注",
                "status": "executed",
                "physician_name": "李四",
            },
            {
                "order_id": "ORD003",
                "patient_id": "P002",
                "ward_id": "W002",
                "bed_id": "05",
                "order_time": "2024-01-15 10:00:00",
                "start_time": "2024-01-15 10:00:00",
                "end_time": "",
                "content": "地西泮 5mg st 静注",
                "order_type": "temporary",
                "medication": "地西泮",
                "dosage": "5",
                "dosage_unit": "mg",
                "frequency": "once",
                "route": "静注",
                "status": "executed",
                "physician_name": "王五",
            },
        ]

    def test_load_from_dict(self, adapter, sample_data):
        """测试从字典列表加载数据（无需文件）"""
        # 转换为 DataFrame
        df = pd.DataFrame(sample_data)

        # 手动调用 parse_row 测试
        orders = []
        for _, row in df.iterrows():
            order = adapter.parse_row(row.to_dict())
            if order:
                orders.append(order)

        assert len(orders) == 3
        assert orders[0].order_id == "ORD001"
        assert orders[0].medication == "胰岛素"
        assert orders[0].dosage == "20"
        assert orders[0].dosage_unit == "U"
        assert orders[0].frequency == "bid"
        assert orders[0].route == "皮下"
        assert orders[0].order_type == "long_term"
        assert orders[0].status == "pending"

    def test_load_from_csv(self, adapter, sample_data, tmp_path):
        """测试从 CSV 文件加载数据"""
        # 创建临时 CSV 文件
        csv_file = tmp_path / "physician_orders.csv"
        df = pd.DataFrame(sample_data)
        df.to_csv(csv_file, index=False, encoding="utf-8")

        # 使用适配器加载
        adapter.file_path = str(csv_file)
        orders = adapter.load()

        assert len(orders) == 3
        assert orders[0].order_id == "ORD001"
        assert orders[1].order_id == "ORD002"
        assert orders[2].order_id == "ORD003"

    def test_load_from_excel(self, adapter, sample_data, tmp_path):
        """测试从 Excel 文件加载数据"""
        # 创建临时 Excel 文件
        excel_file = tmp_path / "physician_orders.xlsx"
        df = pd.DataFrame(sample_data)
        df.to_excel(excel_file, index=False, engine="openpyxl")

        # 使用适配器加载
        adapter.file_path = str(excel_file)
        orders = adapter.load()

        assert len(orders) == 3

    def test_long_term_order_classification(self, adapter):
        """测试长期医嘱分类"""
        test_cases = [
            {"order_type": "long_term", "content": "", "expected": "long_term"},
            {"order_type": "长期", "content": "", "expected": "long_term"},
            {"order_type": "", "content": "胰岛素 20U bid", "expected": "long_term"},
            {"order_type": "", "content": "头孢 2g qd 静注", "expected": "long_term"},
            {"order_type": "", "content": "氨茶碱 0.25g q6h 静滴", "expected": "long_term"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": tc["content"],
                "order_type": tc["order_type"],
            }
            order = adapter.parse_row(row)
            assert order.order_type == tc["expected"], f"Failed for {tc}"

    def test_temporary_order_classification(self, adapter):
        """测试临时医嘱分类"""
        test_cases = [
            {"order_type": "temporary", "content": "", "expected": "temporary"},
            {"order_type": "临时", "content": "", "expected": "temporary"},
            {"order_type": "", "content": "地西泮 5mg st 静注", "expected": "temporary"},
            {"order_type": "", "content": "吗啡 10mg sos", "expected": "temporary"},
            {"order_type": "", "content": "葡萄糖 500ml 立即", "expected": "temporary"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": tc["content"],
                "order_type": tc["order_type"],
            }
            order = adapter.parse_row(row)
            assert order.order_type == tc["expected"], f"Failed for {tc}"

    def test_status_mapping(self, adapter):
        """测试医嘱状态映射"""
        test_cases = [
            {"status": "pending", "expected": "pending"},
            {"status": "待执行", "expected": "pending"},
            {"status": "未执行", "expected": "pending"},
            {"status": "executed", "expected": "executed"},
            {"status": "已执行", "expected": "executed"},
            {"status": "完成", "expected": "executed"},
            {"status": "cancelled", "expected": "cancelled"},
            {"status": "已取消", "expected": "cancelled"},
            {"status": "停止", "expected": "cancelled"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": "测试药品",
                "status": tc["status"],
            }
            order = adapter.parse_row(row)
            assert order.status == tc["expected"], f"Failed for {tc}"

    def test_dosage_parsing(self, adapter):
        """测试药品剂量解析"""
        test_cases = [
            {"content": "胰岛素 20U bid", "expected_dosage": "20", "expected_unit": "u"},
            {"content": "头孢曲松 2g qd", "expected_dosage": "2", "expected_unit": "g"},
            {"content": "地西泮 5mg st", "expected_dosage": "5", "expected_unit": "mg"},
            {"content": "氨茶碱 0.25g q6h", "expected_dosage": "0.25", "expected_unit": "g"},
            {"content": "葡萄糖 500ml", "expected_dosage": "500", "expected_unit": "ml"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": tc["content"],
            }
            order = adapter.parse_row(row)
            assert order.dosage == tc["expected_dosage"], f"Failed for {tc}"
            assert order.dosage_unit == tc["expected_unit"], f"Failed for {tc}"

    def test_frequency_parsing(self, adapter):
        """测试频次解析"""
        test_cases = [
            {"frequency": "qd", "expected": "qd"},
            {"frequency": "bid", "expected": "bid"},
            {"frequency": "每日一次", "expected": "qd"},
            {"frequency": "每日两次", "expected": "bid"},
            {"frequency": "每日三次", "expected": "tid"},
            {"frequency": "必要时", "expected": "prn"},
            {"frequency": "q12h", "expected": "q12h"},
            {"frequency": "q8h", "expected": "q8h"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": "测试药品",
                "frequency": tc["frequency"],
            }
            order = adapter.parse_row(row)
            assert order.frequency == tc["expected"], f"Failed for {tc}"

    def test_route_parsing(self, adapter):
        """测试给药途径解析"""
        test_cases = [
            {"route": "口服", "expected": "口服"},
            {"route": "静注", "expected": "静注"},
            {"route": "皮下", "expected": "皮下"},
            {"route": "外用", "expected": "外用"},
            {"route": "吸入", "expected": "吸入"},
            {"route": "静滴", "expected": "静滴"},
            {"route": "iv", "expected": "静注"},
            {"route": "po", "expected": "口服"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": "测试药品",
                "route": tc["route"],
            }
            order = adapter.parse_row(row)
            assert order.route == tc["expected"], f"Failed for {tc}"

    def test_time_parsing(self, adapter):
        """测试时间解析"""
        test_cases = [
            {"time": "2024-01-15 08:00:00", "expected": datetime(2024, 1, 15, 8, 0, 0)},
            {"time": "2024/01/15 08:00:00", "expected": datetime(2024, 1, 15, 8, 0, 0)},
            {"time": "2024-01-15", "expected": datetime(2024, 1, 15, 0, 0, 0)},
            {"time": "01/15/2024 08:00:00", "expected": datetime(2024, 1, 15, 8, 0, 0)},
        ]

        for tc in test_cases:
            result = adapter._parse_time(tc["time"])
            assert result == tc["expected"], f"Failed for {tc}"

    def test_missing_required_fields(self, adapter):
        """测试必填字段缺失时返回 None"""
        test_cases = [
            {"order_id": "", "patient_id": "P001", "ward_id": "W001"},  # 缺 order_id
            {"order_id": "ORD001", "patient_id": "", "ward_id": "W001"},  # 缺 patient_id
            {"order_id": "ORD001", "patient_id": "P001", "ward_id": ""},  # 缺 ward_id
        ]

        for tc in test_cases:
            row = {
                **tc,
                "order_time": "2024-01-15 08:00:00",
                "content": "测试",
            }
            order = adapter.parse_row(row)
            assert order is None, f"Should return None for {tc}"

    def test_cache_functionality(self, adapter, sample_data):
        """测试缓存功能"""
        csv_file = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False)
        try:
            df = pd.DataFrame(sample_data)
            df.to_csv(csv_file.name, index=False)
            csv_file.close()

            # 第一次加载
            orders1 = adapter.load(csv_file.name)
            # 第二次加载（应使用缓存，返回同一个列表对象）
            orders2 = adapter.load(csv_file.name)

            assert orders1 == orders2
            assert orders1 is orders2  # 缓存应返回同一个列表对象
        finally:
            os.unlink(csv_file.name)

    def test_content_parsing_frequencies(self, adapter):
        """测试从医嘱内容中解析频次"""
        test_cases = [
            {"content": "胰岛素 20U bid", "expected_freq": "bid"},
            {"content": "头孢 2g qd 静注", "expected_freq": "qd"},
            {"content": "地西泮 5mg st", "expected_freq": "once"},
            {"content": "氨茶碱 0.25g q6h 静滴", "expected_freq": "q6h"},
        ]

        for tc in test_cases:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": tc["content"],
            }
            order = adapter.parse_row(row)
            assert order.frequency == tc["expected_freq"], f"Failed for {tc}"

    def test_normalize_order_type_keywords(self, adapter):
        """测试基于关键词的医嘱类型推断"""
        # 临时医嘱关键词
        temp_keywords = ["st", "立即", "sos", "once", "临时"]
        for keyword in temp_keywords:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": f"药品 {keyword}",
                "order_type": "",
            }
            order = adapter.parse_row(row)
            assert order.order_type == "temporary", f"Failed for keyword: {keyword}"

        # 长期医嘱关键词
        long_keywords = ["qd", "bid", "tid", "qid", "q12h", "q8h", "持续"]
        for keyword in long_keywords:
            row = {
                "order_id": "TEST001",
                "patient_id": "P001",
                "ward_id": "W001",
                "bed_id": "01",
                "order_time": "2024-01-15 08:00:00",
                "content": f"药品 {keyword}",
                "order_type": "",
            }
            order = adapter.parse_row(row)
            assert order.order_type == "long_term", f"Failed for keyword: {keyword}"

    def test_column_normalization(self, adapter):
        """测试列名标准化"""
        # 中文列名
        df = pd.DataFrame([
            {
                "医嘱ID": "ORD001",
                "患者ID": "P001",
                "病区ID": "W001",
                "床位号": "01",
                "开立时间": "2024-01-15 08:00:00",
                "医嘱内容": "胰岛素 20U bid",
                "医嘱类型": "长期",
                "状态": "待执行",
            }
        ])

        normalized_df = adapter._normalize_columns(df)
        expected_cols = {"order_id", "patient_id", "ward_id", "bed_id", "order_time", "content", "order_type", "status"}
        assert set(normalized_df.columns) == expected_cols

    def test_empty_file(self, adapter, tmp_path):
        """测试空文件处理"""
        empty_file = tmp_path / "empty.csv"
        empty_file.write_text("")

        # 应该返回空列表，不抛出异常
        orders = adapter.load(str(empty_file))
        assert orders == []

    def test_special_characters_in_content(self, adapter):
        """测试内容中的特殊字符处理"""
        row = {
            "order_id": "TEST001",
            "patient_id": "P001",
            "ward_id": "W001",
            "bed_id": "01",
            "order_time": "2024-01-15 08:00:00",
            "content": "胰岛素  20U\tbid\n皮下",  # 包含制表符和换行
        }
        order = adapter.parse_row(row)
        assert order is not None
        assert order.content  # 内容已被清理
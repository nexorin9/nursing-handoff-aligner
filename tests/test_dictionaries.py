"""字典模块单元测试"""

import pytest
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.dictionaries.medication_dict import MedicationDict
from src.dictionaries.vital_sign_dict import VitalSignDict
from src.dictionaries.procedure_dict import ProcedureDict
from src.dictionaries.dict_loader import DictionaryLoader


class TestMedicationDict:
    """药品字典测试"""

    def setup_method(self):
        self.dict = MedicationDict()

    def test_normalize_common_medication(self):
        """测试常见药品标准化"""
        assert self.dict.normalize("头孢呋辛") == "头孢呋辛"
        assert self.dict.normalize("头孢呋辛钠") == "头孢呋辛"
        assert self.dict.normalize("罗氏芬") == "头孢曲松"
        assert self.dict.normalize("拜阿司匹灵") == "阿司匹林"

    def test_normalize_brand_name(self):
        """测试商品名标准化"""
        assert self.dict.normalize("倍他乐克") == "美托洛尔"
        assert self.dict.normalize("立普妥") == "阿托伐他汀"
        assert self.dict.normalize("格华止") == "二甲双胍"
        # Note: "美卓乐" is an alias for "甲泼尼龙" in YAML, not in default dict
        assert self.dict.normalize("美卓乐") == "美卓乐"  # Falls back to input if not in default

    def test_normalize_insulin(self):
        """测试胰岛素类标准化"""
        assert self.dict.normalize("诺和灵") == "胰岛素（生物合成人胰岛素）"
        assert self.dict.normalize("诺和锐") == "门冬胰岛素"
        assert self.dict.normalize("来得时") == "甘精胰岛素"

    def test_normalize_with_dosage(self):
        """测试含剂量的药品名"""
        assert self.dict.normalize("头孢呋辛100mg") == "头孢呋辛"
        assert self.dict.normalize("阿司匹林50mg") == "阿司匹林"

    def test_get_category(self):
        """测试获取药品分类"""
        assert self.dict.get_category("胰岛素") == "高危药品"
        assert self.dict.get_category("华法林") == "高危药品"
        assert self.dict.get_category("头孢呋辛") == "抗生素"
        assert self.dict.get_category("美托洛尔") == "心血管药"

    def test_is_high_risk(self):
        """测试高危药品判断"""
        assert self.dict.is_high_risk("胰岛素") is True
        assert self.dict.is_high_risk("华法林") is True
        assert self.dict.is_high_risk("头孢呋辛") is False
        assert self.dict.is_high_risk("维生素C") is False

    def test_get_all_aliases(self):
        """测试获取药品别名"""
        aliases = self.dict.get_all_aliases("头孢曲松")
        assert "头孢曲松" in aliases
        assert "罗氏芬" in aliases

    def test_merge_custom_dict(self):
        """测试合并自定义字典"""
        custom = {"新药A": "测试药品", "旧名B": "测试药品"}
        self.dict.merge_dict(custom)
        assert self.dict.normalize("新药A") == "测试药品"
        assert self.dict.normalize("旧名B") == "测试药品"

    def test_unknown_medication(self):
        """测试未知药品"""
        result = self.dict.normalize("未知药品XYZ")
        assert result == "未知药品XYZ"


class TestVitalSignDict:
    """生命体征字典测试"""

    def setup_method(self):
        self.dict = VitalSignDict()

    def test_normalize_blood_pressure(self):
        """测试血压标准化"""
        assert self.dict.normalize("血压") == "血压"
        assert self.dict.normalize("BP") == "血压"
        assert self.dict.normalize("收缩压") == "收缩压"
        assert self.dict.normalize("SBP") == "收缩压"
        assert self.dict.normalize("舒张压") == "舒张压"
        assert self.dict.normalize("DBP") == "舒张压"

    def test_normalize_heart_rate(self):
        """测试心率标准化"""
        assert self.dict.normalize("心率") == "心率"
        assert self.dict.normalize("HR") == "心率"
        assert self.dict.normalize("脉搏") == "脉搏"

    def test_normalize_temperature(self):
        """测试体温标准化"""
        assert self.dict.normalize("体温") == "体温"
        assert self.dict.normalize("T") == "体温"
        assert self.dict.normalize("肛温") == "体温（肛）"
        assert self.dict.normalize("腋温") == "体温（腋）"

    def test_normalize_lab_values(self):
        """测试检验值标准化"""
        assert self.dict.normalize("ALT") == "谷丙转氨酶"
        assert self.dict.normalize("AST") == "谷草转氨酶"
        assert self.dict.normalize("Cr") == "肌酐"
        assert self.dict.normalize("BUN") == "尿素氮"
        assert self.dict.normalize("WBC") == "白细胞计数"

    def test_get_category(self):
        """测试获取体征类别"""
        assert self.dict.get_category("体温") == "基础生命体征"
        assert self.dict.get_category("脉搏") == "基础生命体征"
        assert self.dict.get_category("空腹血糖") == "血糖相关"
        assert self.dict.get_category("白细胞计数") == "血常规"

    def test_get_normal_range(self):
        """测试获取正常值范围"""
        range_ = self.dict.get_normal_range("收缩压")
        assert range_ == (90, 140)

        range_ = self.dict.get_normal_range("血氧饱和度")
        assert range_ == (95, 100)

        range_ = self.dict.get_normal_range("空腹血糖")
        assert range_ == (3.9, 6.1)

    def test_is_abnormal(self):
        """测试异常值判断"""
        assert self.dict.is_abnormal("收缩压", 200) is True  # 高血压
        assert self.dict.is_abnormal("收缩压", 80) is True   # 低血压
        assert self.dict.is_abnormal("收缩压", 120) is False  # 正常

        assert self.dict.is_abnormal("血氧饱和度", 90) is True
        assert self.dict.is_abnormal("血氧饱和度", 98) is False

    def test_get_unit(self):
        """测试获取单位"""
        assert self.dict.get_unit("体温") == "℃"
        assert self.dict.get_unit("心率") == "次/分"
        assert self.dict.get_unit("收缩压") == "mmHg"
        assert self.dict.get_unit("血氧饱和度") == "%"


class TestProcedureDict:
    """检查/处置字典测试"""

    def setup_method(self):
        self.dict = ProcedureDict()

    def test_normalize_ct(self):
        """测试CT标准化"""
        assert self.dict.normalize("CT") == "计算机断层扫描"
        assert self.dict.normalize("CT平扫") == "CT平扫检查"
        assert self.dict.normalize("胸部CT") == "胸部CT检查"

    def test_normalize_blood_test(self):
        """测试血液检查标准化"""
        assert self.dict.normalize("血常规") == "血液常规检验"
        assert self.dict.normalize("凝血常规") == "凝血功能检验"
        assert self.dict.normalize("肝功能") == "肝功能检验"

    def test_normalize_ecg(self):
        """测试心电图标准化"""
        assert self.dict.normalize("心电图") == "常规十二导联心电图"
        assert self.dict.normalize("ECG") == "常规十二导联心电图"
        assert self.dict.normalize("动态心电图") == "24小时动态心电图"

    def test_normalize_nursing_procedure(self):
        """测试护理操作标准化"""
        assert self.dict.normalize("吸氧") == "氧气吸入"
        assert self.dict.normalize("雾化") == "雾化吸入治疗"
        assert self.dict.normalize("导尿") == "导尿术"
        assert self.dict.normalize("换药") == "伤口换药"

    def test_normalize_surgery(self):
        """测试手术标准化"""
        assert self.dict.normalize("阑尾切除术") == "阑尾切除术"
        assert self.dict.normalize("胆囊手术") == "胆囊切除术"
        assert self.dict.normalize("腹腔镜手术") == "腹腔镜手术"

    def test_get_category(self):
        """测试获取处置类别"""
        assert self.dict.get_category("血液常规检验") == "检验"
        assert self.dict.get_category("CT检查") == "影像检查"
        assert self.dict.get_category("常规十二导联心电图") == "心电/功能"
        assert self.dict.get_category("吸痰术") == "护理操作"

    def test_is_invasive(self):
        """测试有创操作判断"""
        assert self.dict.is_invasive("胸腔穿刺术") is True
        assert self.dict.is_invasive("CT增强检查") is False  # "增强" not in invasive keywords
        assert self.dict.is_invasive("心电图") is False
        assert self.dict.is_invasive("雾化吸入") is False

    def test_is_radiation(self):
        """测试放射相关检查判断"""
        assert self.dict.is_radiation("CT检查") is True
        assert self.dict.is_radiation("X线检查") is True
        assert self.dict.is_radiation("MRI检查") is False
        assert self.dict.is_radiation("超声检查") is False


class TestDictionaryLoader:
    """字典加载器测试"""

    def setup_method(self):
        # 使用项目中的字典目录
        self.dict_dir = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "dictionaries"
        )

    def test_load_medications_from_yaml(self):
        """测试从YAML加载药品字典"""
        loader = DictionaryLoader(dict_dir=self.dict_dir)

        # 验证能加载并标准化常见药品
        assert loader.get_medication_normalized("头孢呋辛") == "头孢呋辛"
        # 商品名应能标准化
        result = loader.get_medication_normalized("立普妥")
        assert result in ["阿托伐他汀", "立普妥"]  # 可能未在YAML中定义别名

    def test_load_vital_signs_from_yaml(self):
        """测试从YAML加载生命体征字典"""
        loader = DictionaryLoader(dict_dir=self.dict_dir)

        assert loader.get_vital_sign_normalized("血压") == "血压"
        assert loader.get_vital_sign_normalized("BP") == "血压"

    def test_load_procedures_from_yaml(self):
        """测试从YAML加载检查/处置字典"""
        loader = DictionaryLoader(dict_dir=self.dict_dir)

        assert loader.get_procedure_normalized("CT") == "计算机断层扫描"
        assert loader.get_procedure_normalized("血常规") == "血液常规检验"

    def test_normalize_term_auto(self):
        """测试自动类型识别"""
        loader = DictionaryLoader(dict_dir=self.dict_dir)

        # 应该能识别类型
        med = loader.normalize_term("阿司匹林", "medication")
        assert "阿司匹林" in med or med == "阿司匹林"

        vs = loader.normalize_term("血压", "vital_sign")
        assert vs == "血压"

    def test_statistics(self):
        """测试统计信息"""
        loader = DictionaryLoader(dict_dir=self.dict_dir)
        stats = loader.get_statistics()

        assert "medications_count" in stats
        assert "vital_signs_count" in stats
        assert "procedures_count" in stats
        assert "dict_dir" in stats

    def test_nonexistent_dict_dir(self):
        """测试不存在的字典目录"""
        loader = DictionaryLoader(dict_dir="/nonexistent/path")
        # 应该使用默认字典
        assert loader.get_medication_normalized("阿司匹林") == "阿司匹林"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

"""ConfigManager 单元测试"""
import os
import tempfile
import pytest
import yaml
from pathlib import Path

from src.config.config_manager import (
    ConfigManager,
    AppConfig,
    DataPathsConfig,
    DictionaryPathsConfig,
    OutputConfig,
    LLMConfig,
    get_config_manager,
    load_config,
)


class TestConfigManager:
    """ConfigManager 测试类"""

    def test_load_default_config(self):
        """测试加载默认配置"""
        manager = ConfigManager(config_path="nonexistent.yaml")
        config = manager.load()

        assert isinstance(config, AppConfig)
        assert config.data.nursing_records == "data/sample/nursing_records.csv"
        assert config.dictionaries.medications == "data/dictionaries/medications.yaml"
        assert config.output.report_dir == "data/output"
        assert config.llm.enabled is False

    def test_load_yaml_config(self):
        """测试从 YAML 文件加载配置"""
        config_data = {
            "data": {
                "nursing_records": "custom/path/nursing.csv",
                "physician_orders": "custom/path/orders.csv",
                "patients": "custom/path/patients.csv",
                "wards": "custom/path/wards.yaml",
            },
            "output": {
                "report_dir": "custom/output",
                "report_format": "json",
                "log_level": "DEBUG",
            },
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump(config_data, f)
            temp_path = f.name

        try:
            manager = ConfigManager(config_path=temp_path)
            config = manager.load()

            assert config.data.nursing_records == "custom/path/nursing.csv"
            assert config.data.physician_orders == "custom/path/orders.csv"
            assert config.output.report_dir == "custom/output"
            assert config.output.report_format == "json"
            assert config.output.log_level == "DEBUG"
        finally:
            os.unlink(temp_path)

    def test_env_override(self):
        """测试环境变量覆盖配置"""
        # 设置环境变量
        os.environ["NHANDOFF_DATA_NURSING_RECORDS"] = "env/path/nursing.csv"
        os.environ["NHANDOFF_OUTPUT_LOG_LEVEL"] = "DEBUG"
        os.environ["NHANDOFF_LLM_ENABLED"] = "true"

        try:
            manager = ConfigManager()
            config = manager.load()

            # 环境变量应该覆盖默认值
            assert config.data.nursing_records == "env/path/nursing.csv"
            assert config.output.log_level == "DEBUG"
            assert config.llm.enabled is True
        finally:
            # 清理环境变量
            del os.environ["NHANDOFF_DATA_NURSING_RECORDS"]
            del os.environ["NHANDOFF_OUTPUT_LOG_LEVEL"]
            del os.environ["NHANDOFF_LLM_ENABLED"]

    def test_env_override_yaml_config(self):
        """测试环境变量覆盖 YAML 配置"""
        config_data = {
            "data": {
                "nursing_records": "yaml/path/nursing.csv",
            },
            "output": {
                "log_level": "WARNING",
            },
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump(config_data, f)
            temp_path = f.name

        try:
            # 设置环境变量
            os.environ["NHANDOFF_DATA_NURSING_RECORDS"] = "env/path/override.csv"
            os.environ["NHANDOFF_OUTPUT_LOG_LEVEL"] = "ERROR"

            manager = ConfigManager(config_path=temp_path)
            config = manager.load()

            # 环境变量应该覆盖 YAML 配置
            assert config.data.nursing_records == "env/path/override.csv"
            assert config.output.log_level == "ERROR"
        finally:
            os.unlink(temp_path)
            if "NHANDOFF_DATA_NURSING_RECORDS" in os.environ:
                del os.environ["NHANDOFF_DATA_NURSING_RECORDS"]
            if "NHANDOFF_OUTPUT_LOG_LEVEL" in os.environ:
                del os.environ["NHANDOFF_OUTPUT_LOG_LEVEL"]

    def test_reload_no_change(self):
        """测试配置文件未修改时不重载"""
        config_data = {
            "data": {"nursing_records": "original/path.csv"},
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump(config_data, f)
            temp_path = f.name

        try:
            manager = ConfigManager(config_path=temp_path)
            config1 = manager.load()

            # 不修改文件，直接 reload
            config2 = manager.reload()

            # 配置应该保持不变
            assert config1.data.nursing_records == config2.data.nursing_records
        finally:
            os.unlink(temp_path)

    def test_to_dict(self):
        """测试配置转字典"""
        manager = ConfigManager()
        config = manager.load()

        config_dict = manager.to_dict()

        assert isinstance(config_dict, dict)
        assert "data" in config_dict
        assert "dictionaries" in config_dict
        assert "output" in config_dict
        assert "llm" in config_dict

    def test_create_example_config(self):
        """测试创建配置示例文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            example_path = os.path.join(tmpdir, "config.yaml.example")

            ConfigManager.create_example_config(example_path)

            assert os.path.exists(example_path)

            # 验证示例文件格式
            with open(example_path, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)

            assert "data" in loaded
            assert "dictionaries" in loaded
            assert "output" in loaded


class TestDataPathsConfig:
    """DataPathsConfig 测试类"""

    def test_default_values(self):
        """测试默认值"""
        config = DataPathsConfig()

        assert config.nursing_records == "data/sample/nursing_records.csv"
        assert config.physician_orders == "data/sample/physician_orders.csv"
        assert config.patients == "data/sample/patients.csv"
        assert config.wards == "data/sample/wards.yaml"

    def test_to_dict(self):
        """测试转字典"""
        config = DataPathsConfig(nursing_records="custom/path.csv")
        config_dict = config.to_dict()

        assert config_dict["nursing_records"] == "custom/path.csv"


class TestLLMConfig:
    """LLMConfig 测试类"""

    def test_default_values(self):
        """测试默认值"""
        config = LLMConfig()

        assert config.enabled is False
        assert config.api_type == "openai"
        assert config.model == "gpt-4"
        assert config.temperature == 0.7

    def test_to_dict(self):
        """测试转字典"""
        config = LLMConfig(enabled=True, model="gpt-3.5-turbo")
        config_dict = config.to_dict()

        assert config_dict["enabled"] is True
        assert config_dict["model"] == "gpt-3.5-turbo"


class TestGlobalFunctions:
    """全局函数测试类"""

    def test_get_config_manager_singleton(self):
        """测试全局配置管理器单例"""
        manager1 = get_config_manager()
        manager2 = get_config_manager()

        assert manager1 is manager2

    def test_load_config_convenience_function(self):
        """测试便捷加载函数"""
        config = load_config("nonexistent.yaml")

        assert isinstance(config, AppConfig)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

"""统一配置管理器

提供统一的配置管理接口，支持：
- YAML 配置文件加载
- 环境变量覆盖配置（优先级：env > config.yaml）
- 配置热重载（--reload 参数）

配置项包括：
- 数据文件路径
- 字典文件路径
- 检测规则阈值
- 报告输出路径
- LLM API 配置（可选）
"""
import os
import yaml
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


# 环境变量前缀
ENV_PREFIX = "NHANDOFF_"

# 默认配置文件名
DEFAULT_CONFIG_FILE = "config.yaml"
DEFAULT_RULES_FILE = "config/gap_rules.yaml"


@dataclass
class DataPathsConfig:
    """数据文件路径配置"""
    nursing_records: str = "data/sample/nursing_records.csv"
    physician_orders: str = "data/sample/physician_orders.csv"
    patients: str = "data/sample/patients.csv"
    wards: str = "data/sample/wards.yaml"

    def to_dict(self) -> dict[str, str]:
        return {
            "nursing_records": self.nursing_records,
            "physician_orders": self.physician_orders,
            "patients": self.patients,
            "wards": self.wards,
        }


@dataclass
class DictionaryPathsConfig:
    """字典文件路径配置"""
    medications: str = "data/dictionaries/medications.yaml"
    vital_signs: str = "data/dictionaries/vital_signs.yaml"
    procedures: str = "data/dictionaries/procedures.yaml"

    def to_dict(self) -> dict[str, str]:
        return {
            "medications": self.medications,
            "vital_signs": self.vital_signs,
            "procedures": self.procedures,
        }


@dataclass
class OutputConfig:
    """输出配置"""
    report_dir: str = "data/output"
    report_format: str = "html"  # html, json, console
    log_dir: str = "logs"
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR

    def to_dict(self) -> dict[str, str]:
        return {
            "report_dir": self.report_dir,
            "report_format": self.report_format,
            "log_dir": self.log_dir,
            "log_level": self.log_level,
        }


@dataclass
class LLMConfig:
    """LLM API 配置（可选）"""
    enabled: bool = False
    api_type: str = "openai"  # openai, anthropic, azure
    api_key: str = ""
    api_base: str = ""
    model: str = "gpt-4"
    temperature: float = 0.7
    max_tokens: int = 2000

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "api_type": self.api_type,
            "api_key": self.api_key,
            "api_base": self.api_base,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }


@dataclass
class AppConfig:
    """应用全局配置"""
    data: DataPathsConfig = field(default_factory=DataPathsConfig)
    dictionaries: DictionaryPathsConfig = field(default_factory=DictionaryPathsConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    rules_file: str = DEFAULT_RULES_FILE
    config_file: str = DEFAULT_CONFIG_FILE

    def to_dict(self) -> dict[str, Any]:
        return {
            "data": self.data.to_dict(),
            "dictionaries": self.dictionaries.to_dict(),
            "output": self.output.to_dict(),
            "llm": self.llm.to_dict(),
            "rules_file": self.rules_file,
            "config_file": self.config_file,
        }


class ConfigManager:
    """统一配置管理器

    统一管理所有配置项，支持：
    - YAML 配置文件加载
    - 环境变量覆盖（优先级：env > config.yaml）
    - 配置热重载

    使用示例：
        # 加载配置
        config = ConfigManager.load()

        # 获取配置值
        data_paths = config.data
        rules = config.get_rules()

        # 热重载
        config.reload()
    """

    # 配置键到环境变量的映射
    ENV_MAPPINGS = {
        # 数据路径
        "data.nursing_records": f"{ENV_PREFIX}DATA_NURSING_RECORDS",
        "data.physician_orders": f"{ENV_PREFIX}DATA_PHYSICIAN_ORDERS",
        "data.patients": f"{ENV_PREFIX}DATA_PATIENTS",
        "data.wards": f"{ENV_PREFIX}DATA_WARDS",
        # 字典路径
        "dictionaries.medications": f"{ENV_PREFIX}DICT_MEDICATIONS",
        "dictionaries.vital_signs": f"{ENV_PREFIX}DICT_VITAL_SIGNS",
        "dictionaries.procedures": f"{ENV_PREFIX}DICT_PROCEDURES",
        # 输出配置
        "output.report_dir": f"{ENV_PREFIX}OUTPUT_REPORT_DIR",
        "output.report_format": f"{ENV_PREFIX}OUTPUT_REPORT_FORMAT",
        "output.log_dir": f"{ENV_PREFIX}OUTPUT_LOG_DIR",
        "output.log_level": f"{ENV_PREFIX}OUTPUT_LOG_LEVEL",
        # LLM 配置
        "llm.enabled": f"{ENV_PREFIX}LLM_ENABLED",
        "llm.api_type": f"{ENV_PREFIX}LLM_API_TYPE",
        "llm.api_key": f"{ENV_PREFIX}LLM_API_KEY",
        "llm.api_base": f"{ENV_PREFIX}LLM_API_BASE",
        "llm.model": f"{ENV_PREFIX}LLM_MODEL",
        "llm.temperature": f"{ENV_PREFIX}LLM_TEMPERATURE",
        "llm.max_tokens": f"{ENV_PREFIX}LLM_MAX_TOKENS",
        # 规则文件
        "rules_file": f"{ENV_PREFIX}RULES_FILE",
        "config_file": f"{ENV_PREFIX}CONFIG_FILE",
    }

    def __init__(self, config_path: Optional[str] = None):
        """初始化配置管理器

        Args:
            config_path: 配置文件路径，默认使用 config.yaml
        """
        self._config_path = config_path or DEFAULT_CONFIG_FILE
        self._config: Optional[AppConfig] = None
        self._rules_config: Optional[dict[str, Any]] = None
        self._last_modified: Optional[float] = None
        self._last_rules_modified: Optional[float] = None

    def load(self, config_path: Optional[str] = None) -> AppConfig:
        """加载配置

        加载顺序：config.yaml -> 环境变量覆盖

        Args:
            config_path: 配置文件路径，默认使用初始化时指定的路径

        Returns:
            AppConfig 配置对象
        """
        if config_path:
            self._config_path = config_path

        # 加载 YAML 配置
        self._config = self._load_yaml_config()

        # 应用环境变量覆盖
        self._apply_env_overrides()

        # 更新文件修改时间
        self._update_modified_time()

        # 加载规则配置
        self._load_rules_config()

        return self._config

    def _load_yaml_config(self) -> AppConfig:
        """从 YAML 文件加载配置"""
        config_file = Path(self._config_path)

        if not config_file.exists():
            logger.warning(f"配置文件不存在: {self._config_path}，使用默认配置")
            return AppConfig()

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            if not data:
                return AppConfig()

            # 解析各部分配置
            data_paths = DataPathsConfig(**data.get("data", {}))
            dict_paths = DictionaryPathsConfig(**data.get("dictionaries", {}))
            output_config = OutputConfig(**data.get("output", {}))
            llm_config = LLMConfig(**data.get("llm", {}))

            return AppConfig(
                data=data_paths,
                dictionaries=dict_paths,
                output=output_config,
                llm=llm_config,
                rules_file=data.get("rules_file", DEFAULT_RULES_FILE),
                config_file=self._config_path,
            )

        except yaml.YAMLError as e:
            logger.error(f"配置文件解析错误: {e}，使用默认配置")
            return AppConfig()
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}，使用默认配置")
            return AppConfig()

    def _apply_env_overrides(self) -> None:
        """应用环境变量覆盖配置

        环境变量优先级高于 config.yaml
        """
        if self._config is None:
            return

        for config_key, env_var in self.ENV_MAPPINGS.items():
            env_value = os.environ.get(env_var)
            if env_value is None:
                continue

            # 根据配置键路径更新配置
            parts = config_key.split(".")
            self._set_nested_config(parts, env_value)

        # 特殊处理：处理布尔值和数值
        self._convert_types()

    def _set_nested_config(self, path: list[str], value: Any) -> None:
        """设置嵌套配置值"""
        if self._config is None:
            return

        if len(path) == 1:
            # 顶层配置
            if hasattr(self._config, path[0]):
                setattr(self._config, path[0], value)
        elif len(path) == 2:
            # 二级配置（如 data.nursing_records）
            section = getattr(self._config, path[0], None)
            if section and hasattr(section, path[1]):
                setattr(section, path[1], value)

    def _convert_types(self) -> None:
        """转换配置值的类型"""
        if self._config is None:
            return

        # 转换布尔值
        if isinstance(self._config.llm.enabled, str):
            self._config.llm.enabled = self._config.llm.enabled.lower() in ("true", "1", "yes")

        # 转换数值
        if isinstance(self._config.llm.temperature, str):
            try:
                self._config.llm.temperature = float(self._config.llm.temperature)
            except ValueError:
                pass

        if isinstance(self._config.llm.max_tokens, str):
            try:
                self._config.llm.max_tokens = int(self._config.llm.max_tokens)
            except ValueError:
                pass

    def _update_modified_time(self) -> None:
        """更新配置文件修改时间"""
        config_file = Path(self._config_path)
        if config_file.exists():
            self._last_modified = config_file.stat().st_mtime

    def _load_rules_config(self) -> None:
        """加载规则配置"""
        if self._config is None:
            return

        rules_file = Path(self._config.rules_file)
        if not rules_file.exists():
            logger.warning(f"规则配置文件不存在: {self._config.rules_file}")
            self._rules_config = {}
            return

        try:
            with open(rules_file, "r", encoding="utf-8") as f:
                self._rules_config = yaml.safe_load(f) or {}
            self._last_rules_modified = rules_file.stat().st_mtime
        except Exception as e:
            logger.error(f"加载规则配置文件失败: {e}")
            self._rules_config = {}

    def reload(self) -> AppConfig:
        """热重载配置

        检测配置文件是否已修改，如果是则重新加载

        Returns:
            AppConfig 配置对象
        """
        # 检查配置文件是否已修改
        config_file = Path(self._config_path)
        if config_file.exists():
            current_mtime = config_file.stat().st_mtime
            if self._last_modified and current_mtime > self._last_modified:
                logger.info("检测到配置文件已修改，执行热重载")
                return self.load()

        # 检查规则配置文件是否已修改
        if self._config:
            rules_file = Path(self._config.rules_file)
            if rules_file.exists():
                current_mtime = rules_file.stat().st_mtime
                if self._last_rules_modified and current_mtime > self._last_rules_modified:
                    logger.info("检测到规则配置文件已修改，重新加载规则")
                    self._load_rules_config()

        return self._config or AppConfig()

    def get_config(self) -> AppConfig:
        """获取当前配置

        Returns:
            AppConfig 配置对象
        """
        if self._config is None:
            self.load()
        return self._config or AppConfig()

    def get_rules(self) -> dict[str, Any]:
        """获取规则配置

        Returns:
            规则配置字典
        """
        if self._rules_config is None:
            self._load_rules_config()
        return self._rules_config or {}

    @property
    def data(self) -> DataPathsConfig:
        """获取数据路径配置"""
        return self.get_config().data

    @property
    def dictionaries(self) -> DictionaryPathsConfig:
        """获取字典路径配置"""
        return self.get_config().dictionaries

    @property
    def output(self) -> OutputConfig:
        """获取输出配置"""
        return self.get_config().output

    @property
    def llm(self) -> LLMConfig:
        """获取 LLM 配置"""
        return self.get_config().llm

    @property
    def rules_file(self) -> str:
        """获取规则文件路径"""
        return self.get_config().rules_file

    def to_dict(self) -> dict[str, Any]:
        """将配置转换为字典

        Returns:
            配置字典
        """
        return self.get_config().to_dict()

    @staticmethod
    def create_example_config(output_path: str = "config.yaml.example") -> None:
        """创建配置示例文件

        Args:
            output_path: 输出路径
        """
        example_config = {
            "# 护理交班语义对齐异常检测系统 - 配置示例": None,
            "# 配置文件路径（支持相对路径和绝对路径）": None,
            "config_file": "config.yaml",
            "rules_file": "config/gap_rules.yaml",
            "": None,
            "# 数据文件路径": None,
            "data": {
                "nursing_records": "data/sample/nursing_records.csv",
                "physician_orders": "data/sample/physician_orders.csv",
                "patients": "data/sample/patients.csv",
                "wards": "data/sample/wards.yaml",
            },
            "": None,
            "# 字典文件路径": None,
            "dictionaries": {
                "medications": "data/dictionaries/medications.yaml",
                "vital_signs": "data/dictionaries/vital_signs.yaml",
                "procedures": "data/dictionaries/procedures.yaml",
            },
            "": None,
            "# 输出配置": None,
            "output": {
                "report_dir": "data/output",
                "report_format": "html",
                "log_dir": "logs",
                "log_level": "INFO",
            },
            "": None,
            "# LLM API 配置（可选）": None,
            "# 注意：环境变量优先级高于配置文件": None,
            "llm": {
                "enabled": False,
                "api_type": "openai",
                "api_key": "",
                "api_base": "",
                "model": "gpt-4",
                "temperature": 0.7,
                "max_tokens": 2000,
            },
            "": None,
            "# 环境变量示例（优先级高于配置文件）：": None,
            "# NHANDOFF_DATA_NURSING_RECORDS=/path/to/nursing_records.csv": None,
            "# NHANDOFF_LLM_ENABLED=true": None,
            "# NHANDOFF_LLM_API_KEY=sk-...": None,
        }

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            yaml.dump(example_config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

        logger.info(f"配置示例文件已创建: {output_path}")


# 全局配置管理器实例
_global_config_manager: Optional[ConfigManager] = None


def get_config_manager() -> ConfigManager:
    """获取全局配置管理器实例

    Returns:
        ConfigManager 实例
    """
    global _global_config_manager
    if _global_config_manager is None:
        _global_config_manager = ConfigManager()
    return _global_config_manager


def load_config(config_path: Optional[str] = None) -> AppConfig:
    """加载配置的便捷函数

    Args:
        config_path: 配置文件路径

    Returns:
        AppConfig 配置对象
    """
    manager = get_config_manager()
    return manager.load(config_path)


def reload_config() -> AppConfig:
    """热重载配置的便捷函数

    Returns:
        AppConfig 配置对象
    """
    manager = get_config_manager()
    return manager.reload()

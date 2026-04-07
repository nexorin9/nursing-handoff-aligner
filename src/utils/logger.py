"""统一日志系统

支持 DEBUG/INFO/WARNING/ERROR 四级，按病区/患者过滤，
支持输出到文件（logs/aligner.log）和控制台。
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from typing import Optional


# 全局日志过滤器
class ContextFilter(logging.Filter):
    """日志上下文过滤器，支持按病区/患者过滤"""

    def __init__(self):
        super().__init__()
        self.ward_filter: Optional[str] = None
        self.patient_filter: Optional[str] = None

    def set_ward_filter(self, ward_id: Optional[str]):
        """设置病区过滤

        Args:
            ward_id: 病区ID，为None时不过滤
        """
        self.ward_filter = ward_id

    def set_patient_filter(self, patient_id: Optional[str]):
        """设置患者过滤

        Args:
            patient_id: 患者ID，为None时不过滤
        """
        self.patient_filter = patient_id

    def filter(self, record: logging.LogRecord) -> bool:
        """过滤日志记录

        Args:
            record: 日志记录

        Returns:
            True表示通过过滤，False表示丢弃
        """
        # 如果设置了病区过滤，检查 ward_id 属性
        if self.ward_filter and hasattr(record, "ward_id"):
            if record.ward_id != self.ward_filter:
                return False

        # 如果设置了患者过滤，检查 patient_id 属性
        if self.patient_filter and hasattr(record, "patient_id"):
            if record.patient_id != self.patient_filter:
                return False

        return True


class Logger:
    """统一日志管理器

    Features:
        - DEBUG/INFO/WARNING/ERROR 四级日志
        - 按病区/患者过滤
        - 日志轮转（RotatingFileHandler）
        - 同时输出到文件和控制台
    """

    _instance: Optional["Logger"] = None
    _initialized: bool = False

    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """初始化日志系统"""
        if Logger._initialized:
            return

        self._logger: Optional[logging.Logger] = None
        self._context_filter = ContextFilter()
        self._log_dir = "logs"
        self._log_file = "aligner.log"
        self._max_bytes = 10 * 1024 * 1024  # 10MB
        self._backup_count = 5
        self._level = logging.INFO
        Logger._initialized = True

    def setup(
        self,
        level: int = logging.INFO,
        log_dir: Optional[str] = None,
        log_file: Optional[str] = None,
        max_bytes: int = 10 * 1024 * 1024,
        backup_count: int = 5,
        ward_filter: Optional[str] = None,
        patient_filter: Optional[str] = None,
    ) -> "Logger":
        """配置日志系统

        Args:
            level: 日志级别（DEBUG/INFO/WARNING/ERROR）
            log_dir: 日志目录路径
            log_file: 日志文件名
            max_bytes: 单个日志文件最大字节数
            backup_count: 保留的备份文件数量
            ward_filter: 病区过滤（只记录指定病区的日志）
            patient_filter: 患者过滤（只记录指定患者的日志）

        Returns:
            self
        """
        self._level = level
        if log_dir:
            self._log_dir = log_dir
        if log_file:
            self._log_file = log_file
        self._max_bytes = max_bytes
        self._backup_count = backup_count

        # 设置过滤器
        if ward_filter:
            self._context_filter.set_ward_filter(ward_filter)
        if patient_filter:
            self._context_filter.set_patient_filter(patient_filter)

        # 创建logger
        self._logger = logging.getLogger("nursing_handoff_aligner")
        self._logger.setLevel(level)
        self._logger.handlers.clear()

        # 创建格式器
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        self._logger.addHandler(console_handler)

        # 文件处理器（带轮转）
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, log_file or "aligner.log")
            file_handler = RotatingFileHandler(
                log_path,
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding="utf-8"
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            self._logger.addHandler(file_handler)

        # 添加过滤器
        self._logger.addFilter(self._context_filter)

        return self

    def set_ward_filter(self, ward_id: Optional[str]):
        """设置病区过滤

        Args:
            ward_id: 病区ID，为None时清除过滤
        """
        self._context_filter.set_ward_filter(ward_id)
        if self._logger:
            self._logger.info(f"病区过滤已{'设置为: ' + ward_id if ward_id else '清除'}")

    def set_patient_filter(self, patient_id: Optional[str]):
        """设置患者过滤

        Args:
            patient_id: 患者ID，为None时清除过滤
        """
        self._context_filter.set_patient_filter(patient_id)
        if self._logger:
            self._logger.info(f"患者过滤已{'设置为: ' + patient_id if patient_id else '清除'}")

    def clear_filters(self):
        """清除所有过滤"""
        self._context_filter.set_ward_filter(None)
        self._context_filter.set_patient_filter(None)
        if self._logger:
            self._logger.info("已清除所有日志过滤")

    @property
    def logger(self) -> logging.Logger:
        """获取logger实例"""
        if self._logger is None:
            self.setup(level=self._level, log_dir=self._log_dir, log_file=self._log_file)
        return self._logger

    def debug(self, msg: str, *args, **kwargs):
        """记录DEBUG级别日志"""
        self.logger.debug(msg, *args, **kwargs)

    def info(self, msg: str, *args, **kwargs):
        """记录INFO级别日志"""
        self.logger.info(msg, *args, **kwargs)

    def warning(self, msg: str, *args, **kwargs):
        """记录WARNING级别日志"""
        self.logger.warning(msg, *args, **kwargs)

    def error(self, msg: str, *args, **kwargs):
        """记录ERROR级别日志"""
        self.logger.error(msg, *args, **kwargs)

    def critical(self, msg: str, *args, **kwargs):
        """记录CRITICAL级别日志"""
        self.logger.critical(msg, *args, **kwargs)


# 全局Logger实例
_global_logger = Logger()


def setup_logger(
    level: int = logging.INFO,
    log_dir: Optional[str] = None,
    log_file: Optional[str] = None,
    max_bytes: int = 10 * 1024 * 1024,
    backup_count: int = 5,
    ward_filter: Optional[str] = None,
    patient_filter: Optional[str] = None,
) -> Logger:
    """快捷函数：配置全局日志系统

    Args:
        level: 日志级别
        log_dir: 日志目录
        log_file: 日志文件名
        max_bytes: 单个日志文件最大字节数
        backup_count: 保留的备份文件数量
        ward_filter: 病区过滤
        patient_filter: 患者过滤

    Returns:
        Logger实例
    """
    return _global_logger.setup(
        level=level,
        log_dir=log_dir,
        log_file=log_file,
        max_bytes=max_bytes,
        backup_count=backup_count,
        ward_filter=ward_filter,
        patient_filter=patient_filter,
    )


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取logger实例

    Args:
        name: logger名称，默认为"nursing_handoff_aligner"

    Returns:
        logging.Logger实例
    """
    if name:
        return logging.getLogger(f"nursing_handoff_aligner.{name}")
    return _global_logger.logger


def set_ward_filter(ward_id: Optional[str]):
    """快捷函数：设置病区过滤"""
    _global_logger.set_ward_filter(ward_id)


def set_patient_filter(patient_id: Optional[str]):
    """快捷函数：设置患者过滤"""
    _global_logger.set_patient_filter(patient_id)

"""统一数据加载器 - 整合护理记录、医嘱、患者三个数据源"""
import logging
import os
from dataclasses import dataclass, field
from typing import Optional

from src.adapters.nursing_record_adapter import NursingRecordAdapter
from src.adapters.physician_order_adapter import PhysicianOrderAdapter
from src.adapters.patient_adapter import PatientAdapter
from src.models.nursing_record import NursingRecord
from src.models.patient import Patient
from src.models.physician_order import PhysicianOrder


# 配置日志
_logger = logging.getLogger(__name__)


@dataclass
class DataValidationResult:
    """数据交叉验证结果"""

    is_valid: bool
    nursing_record_count: int = 0
    patient_count: int = 0
    physician_order_count: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def orphan_nursing_records(self) -> list[str]:
        """返回护理记录中患者ID不在患者主索引中的记录ID"""
        return [w for w in self.warnings if w.startswith("孤立护理记录:")]

    @property
    def orphan_orders(self) -> list[str]:
        """返回医嘱中患者ID不在患者主索引中的记录ID"""
        return [e for e in self.errors if e.startswith("孤立医嘱:")]


class DataLoaderError(Exception):
    """数据加载器异常基类"""
    pass


class DataLoader:
    """统一数据加载器

    整合三个数据适配器，支持：
    - 统一加载接口
    - 增量加载和缓存
    - 数据交叉验证（护理记录与患者主索引对齐）
    - 大文件分块加载
    - Dry-run 模式（仅验证数据，不执行分析）
    """

    # 默认 chunk 大小
    DEFAULT_CHUNK_SIZE = 5000

    def __init__(
        self,
        nursing_record_path: Optional[str] = None,
        physician_order_path: Optional[str] = None,
        patient_path: Optional[str] = None,
        ward_mapping_path: Optional[str] = None,
        chunk_size: Optional[int] = None,
    ):
        """初始化 DataLoader

        Args:
            nursing_record_path: 护理记录文件路径
            physician_order_path: 医嘱文件路径
            patient_path: 患者文件路径
            ward_mapping_path: 病区映射表文件路径
            chunk_size: 大文件分块加载的块大小，None 时一次性加载
        """
        self.nursing_record_path = nursing_record_path
        self.physician_order_path = physician_order_path
        self.patient_path = patient_path
        self.ward_mapping_path = ward_mapping_path
        self.chunk_size = chunk_size or self.DEFAULT_CHUNK_SIZE

        # 创建适配器
        self._nursing_adapter = NursingRecordAdapter(nursing_record_path)
        self._order_adapter = PhysicianOrderAdapter(physician_order_path)
        self._patient_adapter = PatientAdapter(patient_path, ward_mapping_path)

        # 缓存已加载的数据
        self._nursing_records_cache: Optional[list[NursingRecord]] = None
        self._physician_orders_cache: Optional[list[PhysicianOrder]] = None
        self._patients_cache: Optional[list[Patient]] = None

        # 是否已执行交叉验证
        self._validation_result: Optional[DataValidationResult] = None

        # Dry-run 模式
        self._dry_run_mode = False

    def set_dry_run(self, dry_run: bool = True) -> None:
        """设置 dry-run 模式

        Args:
            dry_run: 是否启用 dry-run 模式
        """
        self._dry_run_mode = dry_run
        _logger.info(f"数据加载器 dry-run 模式: {'启用' if dry_run else '禁用'}")

    def _check_all_files_exist(self) -> list[str]:
        """检查所有数据文件是否存在

        Returns:
            不存在的文件路径列表
        """
        missing_files = []
        path_mapping = {
            "护理记录": self.nursing_record_path,
            "医嘱": self.physician_order_path,
            "患者": self.patient_path,
        }

        for name, path in path_mapping.items():
            if path and not os.path.exists(path):
                missing_files.append(path)
                _logger.error(f"{name}文件不存在: {path}")

        return missing_files

    def load_nursing_records(
        self,
        force_reload: bool = False,
        chunk_size: Optional[int] = None
    ) -> list[NursingRecord]:
        """加载护理记录

        Args:
            force_reload: 是否强制重新加载（忽略缓存）
            chunk_size: 块大小，None 时使用默认值

        Returns:
            NursingRecord 对象列表
        """
        if self._nursing_records_cache is None or force_reload:
            if not self.nursing_record_path:
                raise DataLoaderError("未设置护理记录文件路径 (nursing_record_path)")

            chunk = chunk_size or self.chunk_size
            _logger.info(f"正在加载护理记录，chunk_size={chunk}...")

            self._nursing_records_cache = self._nursing_adapter.load(
                self.nursing_record_path,
                chunk_size=chunk if not self._dry_run_mode else None
            )
            _logger.info(f"护理记录加载完成: {len(self._nursing_records_cache)} 条")
        return self._nursing_records_cache

    def load_physician_orders(
        self,
        force_reload: bool = False,
        chunk_size: Optional[int] = None
    ) -> list[PhysicianOrder]:
        """加载医嘱

        Args:
            force_reload: 是否强制重新加载（忽略缓存）
            chunk_size: 块大小，None 时使用默认值

        Returns:
            PhysicianOrder 对象列表
        """
        if self._physician_orders_cache is None or force_reload:
            if not self.physician_order_path:
                raise DataLoaderError("未设置医嘱文件路径 (physician_order_path)")

            chunk = chunk_size or self.chunk_size
            _logger.info(f"正在加载医嘱，chunk_size={chunk}...")

            self._physician_orders_cache = self._order_adapter.load(
                self.physician_order_path,
                chunk_size=chunk if not self._dry_run_mode else None
            )
            _logger.info(f"医嘱加载完成: {len(self._physician_orders_cache)} 条")
        return self._physician_orders_cache

    def load_patients(
        self,
        force_reload: bool = False,
        chunk_size: Optional[int] = None
    ) -> list[Patient]:
        """加载患者

        Args:
            force_reload: 是否强制重新加载（忽略缓存）
            chunk_size: 块大小，None 时使用默认值

        Returns:
            Patient 对象列表
        """
        if self._patients_cache is None or force_reload:
            if not self.patient_path:
                raise DataLoaderError("未设置患者文件路径 (patient_path)")

            chunk = chunk_size or self.chunk_size
            _logger.info(f"正在加载患者数据，chunk_size={chunk}...")

            self._patients_cache = self._patient_adapter.load(
                self.patient_path,
                chunk_size=chunk if not self._dry_run_mode else None
            )
            _logger.info(f"患者数据加载完成: {len(self._patients_cache)} 名")
        return self._patients_cache

    def load_all(
        self,
        nursing_path: Optional[str] = None,
        orders_path: Optional[str] = None,
        patients_path: Optional[str] = None,
        force_reload: bool = False,
        chunk_size: Optional[int] = None,
    ) -> tuple[list[NursingRecord], list[PhysicianOrder], list[Patient]]:
        """统一加载所有数据

        Args:
            nursing_path: 护理记录文件路径（可选，会覆盖初始化时的设置）
            orders_path: 医嘱文件路径（可选，会覆盖初始化时的设置）
            patients_path: 患者文件路径（可选，会覆盖初始化时的设置）
            force_reload: 是否强制重新加载
            chunk_size: 大文件分块大小，None 时使用默认值

        Returns:
            (护理记录列表, 医嘱列表, 患者列表)
        """
        # 更新路径（如果提供）
        if nursing_path:
            self.nursing_record_path = nursing_path
            self._nursing_adapter = NursingRecordAdapter(nursing_path)
            self._nursing_records_cache = None
        if orders_path:
            self.physician_order_path = orders_path
            self._order_adapter = PhysicianOrderAdapter(orders_path)
            self._physician_orders_cache = None
        if patients_path:
            self.patient_path = patients_path
            self._patient_adapter = PatientAdapter(
                patients_path, self.ward_mapping_path
            )
            self._patients_cache = None

        # Dry-run 模式下只检查文件存在性
        if self._dry_run_mode:
            return self._dry_run_validate()

        # 加载数据
        nursing_records = self.load_nursing_records(force_reload, chunk_size)
        physician_orders = self.load_physician_orders(force_reload, chunk_size)
        patients = self.load_patients(force_reload, chunk_size)

        return nursing_records, physician_orders, patients

    def _dry_run_validate(self) -> tuple[list, list, list]:
        """Dry-run 模式：只验证数据文件，不加载实际数据

        Returns:
            (空列表, 空列表, 空列表)
        """
        _logger.info("=" * 50)
        _logger.info("Dry-run 模式：仅验证数据文件")
        _logger.info("=" * 50)

        missing_files = self._check_all_files_exist()
        errors = []
        warnings = []

        if missing_files:
            errors.append(f"缺少 {len(missing_files)} 个数据文件")
            for f in missing_files:
                errors.append(f"  - {f}")
        else:
            _logger.info("所有数据文件存在")

        # 检查文件大小
        for name, path in [
            ("护理记录", self.nursing_record_path),
            ("医嘱", self.physician_order_path),
            ("患者", self.patient_path),
        ]:
            if path and os.path.exists(path):
                size = os.path.getsize(path)
                size_str = self._format_size(size)
                _logger.info(f"{name}: {path} ({size_str})")

        # 尝试只读取文件头验证格式
        for name, adapter, path in [
            ("护理记录", self._nursing_adapter, self.nursing_record_path),
            ("医嘱", self._order_adapter, self.physician_order_path),
            ("患者", self._patient_adapter, self.patient_path),
        ]:
            if path and os.path.exists(path):
                try:
                    # 只读取前5行验证格式
                    import pandas as pd
                    if path.endswith(".csv"):
                        df = pd.read_csv(path, nrows=5, dtype=str, keep_default_na=False)
                    else:
                        df = pd.read_excel(path, nrows=5, dtype=str, keep_default_na=False)
                    _logger.info(f"{name}: 格式验证通过，列数={len(df.columns)}")
                except Exception as e:
                    warnings.append(f"{name}格式验证失败: {e}")
                    _logger.warning(f"{name}: 格式验证失败 - {e}")

        _logger.info("=" * 50)
        if errors:
            _logger.error("Dry-run 验证失败:")
            for e in errors:
                _logger.error(f"  {e}")
            # 严重错误：文件不存在时抛出异常
            error_msg = "; ".join(errors)
            raise DataLoaderError(f"Dry-run 验证失败: {error_msg}")
        if warnings:
            _logger.warning("Dry-run 验证警告:")
            for w in warnings:
                _logger.warning(f"  {w}")
        _logger.info("Dry-run 验证通过: 所有数据文件有效")

        return [], [], []

    @staticmethod
    def _format_size(size: int) -> str:
        """格式化文件大小

        Args:
            size: 字节数

        Returns:
            格式化的大小字符串
        """
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    def validate(self, force_reload: bool = False) -> DataValidationResult:
        """执行数据交叉验证

        检查：
        1. 护理记录中的患者ID是否都在患者主索引中
        2. 医嘱中的患者ID是否都在患者主索引中
        3. 数据量一致性

        Args:
            force_reload: 是否强制重新加载数据

        Returns:
            DataValidationResult 验证结果
        """
        # 加载所有数据
        nursing_records, physician_orders, patients = self.load_all(
            force_reload=force_reload
        )

        # 构建患者ID集合
        patient_ids = {p.patient_id for p in patients}

        # 构建护理记录ID集合（用于去重警告）
        nursing_record_ids = {r.record_id for r in nursing_records}

        result = DataValidationResult(
            is_valid=True,
            nursing_record_count=len(nursing_records),
            patient_count=len(patients),
            physician_order_count=len(physician_orders),
        )

        # 检查护理记录中的患者是否都在患者主索引中
        for record in nursing_records:
            if record.patient_id not in patient_ids:
                result.warnings.append(f"孤立护理记录: record_id={record.record_id}, patient_id={record.patient_id}")
                result.is_valid = False

        # 检查医嘱中的患者是否都在患者主索引中
        for order in physician_orders:
            if order.patient_id not in patient_ids:
                result.errors.append(f"孤立医嘱: order_id={order.order_id}, patient_id={order.patient_id}")
                result.is_valid = False

        # 数据量合理性检查
        if len(nursing_records) == 0:
            result.warnings.append("警告：未加载任何护理记录")
        if len(physician_orders) == 0:
            result.warnings.append("警告：未加载任何医嘱")
        if len(patients) == 0:
            result.errors.append("错误：未加载任何患者数据")
            result.is_valid = False

        self._validation_result = result
        return result

    def get_validation_result(self) -> Optional[DataValidationResult]:
        """获取上次验证结果

        Returns:
            上次的验证结果，若未执行验证则返回 None
        """
        return self._validation_result

    def get_patient_by_id(self, patient_id: str) -> Optional[Patient]:
        """根据患者ID获取患者信息

        Args:
            patient_id: 患者ID

        Returns:
            Patient 对象，若不存在则返回 None
        """
        patients = self.load_patients()
        for patient in patients:
            if patient.patient_id == patient_id:
                return patient
        return None

    def get_nursing_records_by_patient(
        self, patient_id: str
    ) -> list[NursingRecord]:
        """获取指定患者的护理记录

        Args:
            patient_id: 患者ID

        Returns:
            该患者的护理记录列表
        """
        records = self.load_nursing_records()
        return [r for r in records if r.patient_id == patient_id]

    def get_nursing_records_by_ward(self, ward_id: str) -> list[NursingRecord]:
        """获取指定病区的护理记录

        Args:
            ward_id: 病区ID

        Returns:
            该病区的护理记录列表
        """
        records = self.load_nursing_records()
        return [r for r in records if r.ward_id == ward_id]

    def get_physician_orders_by_patient(
        self, patient_id: str
    ) -> list[PhysicianOrder]:
        """获取指定患者的医嘱

        Args:
            patient_id: 患者ID

        Returns:
            该患者的医嘱列表
        """
        orders = self.load_physician_orders()
        return [o for o in orders if o.patient_id == patient_id]

    def get_physician_orders_by_ward(self, ward_id: str) -> list[PhysicianOrder]:
        """获取指定病区的医嘱

        Args:
            ward_id: 病区ID

        Returns:
            该病区的医嘱列表
        """
        orders = self.load_physician_orders()
        return [o for o in orders if o.ward_id == ward_id]

    def get_all_wards(self) -> list[str]:
        """获取所有病区ID列表

        Returns:
            病区ID列表（去重）
        """
        wards: set[str] = set()

        # 从患者中收集病区
        for patient in self.load_patients():
            wards.add(patient.ward_id)

        # 从护理记录中收集病区
        for record in self.load_nursing_records():
            wards.add(record.ward_id)

        # 从医嘱中收集病区
        for order in self.load_physician_orders():
            wards.add(order.ward_id)

        return sorted(list(wards))

    def clear_cache(self) -> None:
        """清除所有缓存，强制重新加载"""
        self._nursing_records_cache = None
        self._physician_orders_cache = None
        self._patients_cache = None
        self._validation_result = None

        # 清除各个适配器的缓存
        self._nursing_adapter.clear_cache()
        self._order_adapter.clear_cache()
        self._patient_adapter.clear_cache()
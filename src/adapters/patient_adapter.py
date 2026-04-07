"""患者数据适配器"""
from datetime import datetime
from typing import Optional

import pandas as pd

from src.adapters.base_adapter import AbstractAdapter
from src.models.patient import Patient


class PatientAdapter(AbstractAdapter):
    """患者数据适配器

    从 Excel/CSV 文件读取患者基本信息，处理病区映射表缓存，
    支持入院/出院时间解析。
    """

    # 字段映射表：源字段名 → 目标字段名
    FIELD_MAPPING: dict[str, str] = {
        "患者ID": "patient_id",
        "patient_id": "patient_id",
        "病区ID": "ward_id",
        "ward_id": "ward_id",
        "床位号": "bed_id",
        "bed_id": "bed_id",
        "姓名": "name",
        "name": "name",
        "性别": "gender",
        "gender": "gender",
        "年龄": "age",
        "age": "age",
        "入院时间": "admission_time",
        "admission_time": "admission_time",
        "出院时间": "discharge_time",
        "discharge_time": "discharge_time",
        "诊断": "diagnosis",
        "diagnosis": "diagnosis",
        "患者类型": "patient_type",
        "patient_type": "patient_type",
    }

    # 时间格式列表（按优先级尝试解析）
    TIME_FORMATS: list[str] = [
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y",
    ]

    # 性别有效值
    VALID_GENDERS: set[str] = {"male", "female", "男", "女"}

    # 患者类型有效值
    VALID_PATIENT_TYPES: set[str] = {"inpatient", "outpatient", "住院", "门诊"}

    def __init__(self, file_path: str | None = None, ward_mapping_path: str | None = None):
        super().__init__(file_path)
        self.ward_mapping_path = ward_mapping_path
        self._ward_name_cache: dict[str, str] = {}
        self._ward_id_cache: dict[str, str] = {}

    def load(
        self,
        file_path: str | None = None,
        chunk_size: int | None = None,
        skip_validation: bool = False
    ) -> list[Patient]:
        """加载患者数据

        Args:
            file_path: 患者数据文件路径，支持 xlsx/csv/xls
            chunk_size: 块大小，None 时一次性加载所有数据
            skip_validation: 是否跳过数据验证（用于 dry-run 模式）

        Returns:
            Patient 对象列表
        """
        target_path = file_path or self.file_path
        if not target_path:
            raise ValueError("必须提供 file_path 参数")

        cache_key = f"patients:{target_path}"
        cached = self.get_cache(cache_key)
        if cached is not None:
            return cached

        # 检查文件是否存在
        import os
        if not os.path.exists(target_path):
            self._logger.error(f"患者文件不存在: {target_path}")
            raise FileNotFoundError(f"患者文件不存在: {target_path}")

        # 分块加载大数据文件
        if chunk_size:
            return self._load_chunked(target_path, chunk_size, skip_validation)

        # 读取文件
        try:
            df = self._read_file_safe(target_path)
        except Exception as e:
            self._logger.error(f"读取患者文件失败: {e}")
            raise

        if df.empty:
            self._logger.warning(f"患者文件为空: {target_path}")
            return []

        # 预处理：统一字段名
        df = self._normalize_columns(df)

        # 加载病区映射表
        if self.ward_mapping_path:
            self._load_ward_mapping(self.ward_mapping_path)

        # 解析每行数据
        patients: list[Patient] = []
        error_count = 0
        for idx, row in df.iterrows():
            row_num = idx + 2
            try:
                patient = self.parse_row(row.to_dict())
                if patient is not None:
                    patients.append(patient)
            except Exception as e:
                error_count += 1
                self._logger.warning(f"第 {row_num} 行解析失败: {row.get('patient_id', 'unknown')}, 错误: {e}")

        if error_count > 0:
            self._logger.warning(f"共有 {error_count} 行解析失败，已跳过")

        self._logger.info(f"成功加载 {len(patients)} 名患者")
        self.set_cache(cache_key, patients)
        return patients

    def _load_chunked(
        self,
        file_path: str,
        chunk_size: int,
        skip_validation: bool = False
    ) -> list[Patient]:
        """分块加载患者数据

        Args:
            file_path: 文件路径
            chunk_size: 块大小
            skip_validation: 是否跳过验证

        Returns:
            Patient 对象列表
        """
        patients: list[Patient] = []
        total_rows = 0
        error_count = 0

        for chunk_df in self._read_file_chunks(file_path, chunk_size):
            # 预处理：统一字段名
            chunk_df = self._normalize_columns(chunk_df)

            chunk_start = total_rows
            for idx, row in chunk_df.iterrows():
                row_num = chunk_start + idx + 2
                try:
                    patient = self.parse_row(row.to_dict())
                    if patient is not None:
                        patients.append(patient)
                except Exception as e:
                    error_count += 1
                    self._logger.warning(f"第 {row_num} 行解析失败: {e}")

            total_rows += len(chunk_df)

        if error_count > 0:
            self._logger.warning(f"分块加载完成，共有 {error_count} 行解析失败")

        self._logger.info(f"分块加载完成，共 {total_rows} 行，{len(patients)} 条有效记录")
        return patients

    def load_ward_mapping(self, ward_mapping_path: str) -> dict[str, str]:
        """加载病区映射表

        Args:
            ward_mapping_path: 病区映射表文件路径，支持 xlsx/csv/yaml

        Returns:
            ward_id → ward_name 映射字典
        """
        cache_key = f"ward_mapping:{ward_mapping_path}"
        cached = self.get_cache(cache_key)
        if cached is not None:
            return cached

        try:
            if ward_mapping_path.endswith(".csv"):
                df = pd.read_csv(ward_mapping_path, dtype=str, keep_default_na=False)
            elif ward_mapping_path.endswith((".xlsx", ".xls")):
                df = pd.read_excel(ward_mapping_path, dtype=str, keep_default_na=False)
            else:
                # 假设是 YAML 格式
                import yaml
                with open(ward_mapping_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if isinstance(data, dict):
                    self._ward_name_cache.update(data)
                    self._ward_id_cache.update({v: k for k, v in data.items()})
                    self.set_cache(cache_key, self._ward_name_cache)
                    return self._ward_name_cache
                return {}

            # 从 DataFrame 构建映射
            # 假设列名为 ward_id, ward_name 或 id, name
            if "ward_id" in df.columns and "ward_name" in df.columns:
                for _, row in df.iterrows():
                    ward_id = str(row["ward_id"]).strip()
                    ward_name = str(row["ward_name"]).strip()
                    self._ward_name_cache[ward_id] = ward_name
                    self._ward_id_cache[ward_name] = ward_id
            elif "id" in df.columns and "name" in df.columns:
                for _, row in df.iterrows():
                    ward_id = str(row["id"]).strip()
                    ward_name = str(row["name"]).strip()
                    self._ward_name_cache[ward_id] = ward_name
                    self._ward_id_cache[ward_name] = ward_id

        except Exception as e:
            print(f"警告：加载病区映射表失败: {e}")

        self.set_cache(cache_key, self._ward_name_cache)
        return self._ward_name_cache

    def _load_ward_mapping(self, ward_mapping_path: str) -> None:
        """内部方法：加载病区映射表"""
        self.load_ward_mapping(ward_mapping_path)

    def get_ward_name(self, ward_id: str) -> str:
        """获取病区名称

        Args:
            ward_id: 病区ID

        Returns:
            病区名称，若未找到则返回 ward_id
        """
        return self._ward_name_cache.get(ward_id, ward_id)

    def get_ward_id(self, ward_name: str) -> Optional[str]:
        """通过病区名称获取病区ID

        Args:
            ward_name: 病区名称

        Returns:
            病区ID，若未找到则返回 None
        """
        return self._ward_id_cache.get(ward_name)

    def parse_row(self, row: dict) -> Optional[Patient]:
        """将一行数据解析为 Patient 模型

        Args:
            row: 原始数据字典（已统一字段名）

        Returns:
            Patient 对象，若必填字段缺失则返回 None
        """
        # 提取必填字段
        patient_id = row.get("patient_id", "").strip()
        ward_id = row.get("ward_id", "").strip()
        name = row.get("name", "").strip()

        if not patient_id:
            return None

        # 性别标准化
        gender = self._normalize_gender(row.get("gender", ""))

        # 年龄解析
        age = self._parse_age(row.get("age", "0"))

        # 入院时间
        admission_time = self._parse_time(row.get("admission_time", ""))
        if admission_time is None:
            admission_time = datetime.now()

        # 出院时间
        discharge_time = self._parse_time(row.get("discharge_time", ""))

        # 患者类型
        patient_type = self._normalize_patient_type(row.get("patient_type", "inpatient"))

        # 诊断
        diagnosis = row.get("diagnosis", "").strip() or None

        # 床位号
        bed_id = row.get("bed_id", "").strip() or "未知"

        # 病区名称标准化（如果 ward_id 是名称而非ID，尝试转换）
        if ward_id and ward_id not in self._ward_name_cache:
            # 尝试通过反向映射查找
            possible_id = self._ward_id_cache.get(ward_id)
            if possible_id:
                ward_id = possible_id

        # 构建扩展字段
        extra = {k: v for k, v in row.items() if k not in (
            "patient_id", "ward_id", "bed_id", "name", "gender",
            "age", "admission_time", "discharge_time", "diagnosis", "patient_type"
        )}

        try:
            return Patient(
                patient_id=patient_id,
                ward_id=ward_id or "未知",
                bed_id=bed_id,
                name=name or "未知",
                gender=gender,
                age=age,
                admission_time=admission_time,
                discharge_time=discharge_time,
                diagnosis=diagnosis,
                patient_type=patient_type,
                extra=extra,
            )
        except ValueError as e:
            print(f"警告：患者数据验证失败: {e}")
            return None

    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """统一 DataFrame 列名"""
        new_columns = {}
        for col in df.columns:
            normalized = self.FIELD_MAPPING.get(col, col)
            new_columns[col] = normalized
        return df.rename(columns=new_columns)

    def _normalize_gender(self, gender: str) -> str:
        """标准化性别

        Args:
            gender: 原始性别字段

        Returns:
            标准化后的性别 (male/female)
        """
        gender_map: dict[str, str] = {
            "男": "male",
            "男": "male",
            "女性": "female",
            "女": "female",
            "m": "male",
            "f": "female",
        }

        g = gender.strip().lower()
        if g in ("male", "female"):
            return g
        return gender_map.get(gender, "male")

    def _normalize_patient_type(self, patient_type: str) -> str:
        """标准化患者类型

        Args:
            patient_type: 原始患者类型字段

        Returns:
            标准化后的患者类型 (inpatient/outpatient)
        """
        pt = patient_type.strip().lower()
        if pt in ("inpatient", "outpatient"):
            return pt

        type_map: dict[str, str] = {
            "住院": "inpatient",
            "住院患者": "inpatient",
            "门诊": "outpatient",
            "门诊患者": "outpatient",
        }
        return type_map.get(patient_type, "inpatient")

    def _parse_age(self, age_str: str) -> int:
        """解析年龄

        Args:
            age_str: 年龄字符串

        Returns:
            年龄整数
        """
        if not age_str:
            return 0

        age_str = age_str.strip()
        # 尝试直接解析整数
        try:
            return int(age_str)
        except ValueError:
            pass

        # 尝试提取数字
        import re
        match = re.search(r"\d+", age_str)
        if match:
            try:
                return int(match.group())
            except ValueError:
                pass

        return 0

    def _parse_time(self, time_str: str) -> datetime | None:
        """解析时间字符串，尝试多种格式

        Args:
            time_str: 时间字符串

        Returns:
            datetime 对象，解析失败返回 None
        """
        if not time_str:
            return None

        time_str = time_str.strip()
        for fmt in self.TIME_FORMATS:
            try:
                return datetime.strptime(time_str, fmt)
            except ValueError:
                continue
        return None
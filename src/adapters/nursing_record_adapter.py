"""护理记录数据适配器"""
import re
from datetime import datetime
from typing import Optional

import pandas as pd

from src.adapters.base_adapter import AbstractAdapter
from src.models.nursing_record import NursingRecord


class NursingRecordAdapter(AbstractAdapter):
    """护理记录数据适配器

    从 Excel/CSV 文件读取护理记录，解析字段并映射为 NursingRecord 模型。
    支持时间格式自动解析和特殊符号过滤。
    """

    # 字段映射表：源字段名 → 目标字段名
    FIELD_MAPPING: dict[str, str] = {
        "记录ID": "record_id",
        "记录编号": "record_id",
        "record_id": "record_id",
        "患者ID": "patient_id",
        "patient_id": "patient_id",
        "病区ID": "ward_id",
        "ward_id": "ward_id",
        "床位号": "bed_id",
        "bed_id": "bed_id",
        "记录时间": "record_time",
        "record_time": "record_time",
        "记录内容": "content",
        "content": "content",
        "记录类型": "record_type",
        "record_type": "record_type",
        "护士姓名": "nurse_name",
        "nurse_name": "nurse_name",
        "班次": "shift_type",
        "shift_type": "shift_type",
        "药品列表": "medications",
        "medications": "medications",
        "生命体征": "vitals",
        "vitals": "vitals",
        "事件": "events",
        "events": "events",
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

    # 护理记录类型有效值
    VALID_RECORD_TYPES: set[str] = {
        "shift_report",
        "bedside_note",
        "vital_signs",
        "intake_output",
        "medication_admin",
    }

    # 班次类型有效值
    VALID_SHIFT_TYPES: set[str] = {"day", "evening", "night", "白班", "晚班", "夜班"}

    def __init__(self, file_path: str | None = None):
        super().__init__(file_path)
        self._field_cache: dict[str, str] = {}

    def load(
        self,
        file_path: str | None = None,
        chunk_size: int | None = None,
        skip_validation: bool = False
    ) -> list[NursingRecord]:
        """加载护理记录数据

        Args:
            file_path: 数据文件路径，支持 xlsx/csv/xls
            chunk_size: 块大小，None 时一次性加载所有数据
            skip_validation: 是否跳过数据验证（用于 dry-run 模式）

        Returns:
            NursingRecord 对象列表
        """
        target_path = file_path or self.file_path
        if not target_path:
            raise ValueError("必须提供 file_path 参数")

        cache_key = f"nursing_records:{target_path}"
        cached = self.get_cache(cache_key)
        if cached is not None:
            return cached

        # 检查文件是否存在
        import os
        if not os.path.exists(target_path):
            self._logger.error(f"护理记录文件不存在: {target_path}")
            raise FileNotFoundError(f"护理记录文件不存在: {target_path}")

        # 分块加载大数据文件
        if chunk_size:
            return self._load_chunked(target_path, chunk_size, skip_validation)

        # 读取文件
        try:
            df = self._read_file_safe(target_path)
        except Exception as e:
            self._logger.error(f"读取护理记录文件失败: {e}")
            raise

        if df.empty:
            self._logger.warning(f"护理记录文件为空: {target_path}")
            return []

        # 预处理：统一字段名
        df = self._normalize_columns(df)

        # 解析每行数据
        records: list[NursingRecord] = []
        error_count = 0
        for idx, row in df.iterrows():
            row_num = idx + 2  # DataFrame index 从 0 开始，Excel 行号从 1 开始，标题行占 1
            try:
                record = self.parse_row(row.to_dict())
                if record is not None:
                    records.append(record)
                else:
                    # 必填字段缺失，不计入错误（可能是空行过滤后的正常情况）
                    pass
            except Exception as e:
                error_count += 1
                self._logger.warning(f"第 {row_num} 行解析失败: {row.get('record_id', 'unknown')}, 错误: {e}")

        if error_count > 0:
            self._logger.warning(f"共有 {error_count} 行解析失败，已跳过")

        self._logger.info(f"成功加载 {len(records)} 条护理记录")
        self.set_cache(cache_key, records)
        return records

    def _load_chunked(
        self,
        file_path: str,
        chunk_size: int,
        skip_validation: bool = False
    ) -> list[NursingRecord]:
        """分块加载护理记录数据

        Args:
            file_path: 文件路径
            chunk_size: 块大小
            skip_validation: 是否跳过验证

        Returns:
            NursingRecord 对象列表
        """
        records: list[NursingRecord] = []
        total_rows = 0
        error_count = 0

        for chunk_df in self._read_file_chunks(file_path, chunk_size):
            # 预处理：统一字段名
            chunk_df = self._normalize_columns(chunk_df)

            chunk_start = total_rows
            for idx, row in chunk_df.iterrows():
                row_num = chunk_start + idx + 2
                try:
                    record = self.parse_row(row.to_dict())
                    if record is not None:
                        records.append(record)
                except Exception as e:
                    error_count += 1
                    self._logger.warning(f"第 {row_num} 行解析失败: {e}")

            total_rows += len(chunk_df)

        if error_count > 0:
            self._logger.warning(f"分块加载完成，共有 {error_count} 行解析失败")

        self._logger.info(f"分块加载完成，共 {total_rows} 行，{len(records)} 条有效记录")
        return records

    def parse_row(self, row: dict) -> Optional[NursingRecord]:
        """将一行数据解析为 NursingRecord 模型

        Args:
            row: 原始数据字典（已统一字段名）

        Returns:
            NursingRecord 对象，若必填字段缺失则返回 None
        """
        # 提取必填字段
        record_id = row.get("record_id", "").strip()
        patient_id = row.get("patient_id", "").strip()
        ward_id = row.get("ward_id", "").strip()
        content = row.get("content", "").strip()

        if not record_id or not patient_id or not ward_id:
            return None

        # 解析时间
        record_time = self._parse_time(row.get("record_time", ""))
        if record_time is None:
            record_time = datetime.now()

        # 过滤特殊符号
        content = self._clean_content(content)

        # 解析可选字段
        record_type = self._normalize_record_type(row.get("record_type", "shift_report"))
        nurse_name = row.get("nurse_name", "").strip() or None
        shift_type = self._normalize_shift_type(row.get("shift_type", "day"))

        # 解析药品列表
        medications = self._parse_medications(row.get("medications", ""))

        # 解析生命体征
        vitals = self._parse_vitals(row.get("vitals", ""))

        # 解析事件
        events = self._parse_events(row.get("events", ""))

        # 构建扩展字段（保留原始数据）
        extra = {k: v for k, v in row.items() if k not in (
            "record_id", "patient_id", "ward_id", "bed_id", "record_time",
            "content", "record_type", "nurse_name", "shift_type",
            "medications", "vitals", "events"
        )}

        return NursingRecord(
            record_id=record_id,
            patient_id=patient_id,
            ward_id=ward_id,
            bed_id=row.get("bed_id", "").strip() or "未知",
            record_time=record_time,
            content=content,
            record_type=record_type,
            nurse_name=nurse_name,
            shift_type=shift_type,
            medications=medications,
            vitals=vitals,
            events=events,
            extra=extra,
        )

    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """统一 DataFrame 列名"""
        new_columns = {}
        for col in df.columns:
            normalized = self.FIELD_MAPPING.get(col, col)
            new_columns[col] = normalized
        return df.rename(columns=new_columns)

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

    def _clean_content(self, content: str) -> str:
        """过滤内容中的特殊符号

        Args:
            content: 原始内容

        Returns:
            清理后的内容
        """
        if not content:
            return ""

        # 替换换行符为空格
        content = re.sub(r"[\r\n\t]+", " ", content)
        # 合并多余空格
        content = re.sub(r"\s{2,}", " ", content)
        # 去除首尾空白
        content = content.strip()

        return content

    def _normalize_record_type(self, record_type: str) -> str:
        """标准化记录类型

        Args:
            record_type: 原始记录类型

        Returns:
            标准化后的记录类型
        """
        type_map: dict[str, str] = {
            "交班记录": "shift_report",
            "床旁记录": "bedside_note",
            "生命体征": "vital_signs",
            "出入量": "intake_output",
            "给药记录": "medication_admin",
            "交班": "shift_report",
            "床旁": "bedside_note",
            "体征": "vital_signs",
            "出入": "intake_output",
            "给药": "medication_admin",
        }

        rt = record_type.strip().lower()
        if rt in self.VALID_RECORD_TYPES:
            return rt
        return type_map.get(record_type, "shift_report")

    def _normalize_shift_type(self, shift_type: str) -> str:
        """标准化班次类型

        Args:
            shift_type: 原始班次类型

        Returns:
            标准化后的班次类型
        """
        shift_map: dict[str, str] = {
            "白班": "day",
            "day": "day",
            "日班": "day",
            "上午": "day",
            "晚班": "evening",
            "evening": "evening",
            "夜班": "night",
            "night": "night",
        }

        st = shift_type.strip().lower()
        if st in ("day", "evening", "night"):
            return st
        return shift_map.get(shift_type, "day")

    def _parse_medications(self, med_str: str) -> list[str]:
        """解析药品列表字符串

        Args:
            med_str: 药品字符串，如 "胰岛素 20U, 头孢曲松 2g"

        Returns:
            药品名称列表
        """
        if not med_str:
            return []

        # 按逗号、分号或换行分割
        meds = re.split(r"[,;，；\n]+", med_str)
        result = []
        for med in meds:
            med = med.strip()
            if med:
                result.append(med)
        return result

    # 中文生命体征名称映射
    VITAL_SIGN_NAME_MAP: dict[str, str] = {
        "血压": "BP",
        "心率": "HR",
        "体温": "T",
        "呼吸": "RR",
        "血氧": "SpO2",
        "脉搏": "P",
        "血糖": "GLU",
        "尿量": "UO",
    }

    def _parse_vitals(self, vitals_str: str) -> dict[str, any]:
        """解析生命体征字符串

        Args:
            vitals_str: 生命体征字符串，如 "BP:130/80, HR:75, T:36.5"

        Returns:
            生命体征字典
        """
        if not vitals_str:
            return {}

        result = {}
        # 按逗号、分号分割
        items = re.split(r"[,;，；\n]+", vitals_str)
        for item in items:
            item = item.strip()
            if not item:
                continue

            # 尝试用冒号或等号分割
            parts = re.split(r"[:=：＝]", item, maxsplit=1)
            if len(parts) == 2:
                key = parts[0].strip().upper()
                value = parts[1].strip()
                # 标准化中文生命体征名称
                key = self.VITAL_SIGN_NAME_MAP.get(key, key)
                result[key] = value

        return result

    def _parse_events(self, events_str: str) -> list[str]:
        """解析事件字符串

        Args:
            events_str: 事件字符串，如 "转科, 手术, 抢救"

        Returns:
            事件列表
        """
        if not events_str:
            return []

        # 按逗号、分号或换行分割
        events = re.split(r"[,;，；\n]+", events_str)
        return [e.strip() for e in events if e.strip()]

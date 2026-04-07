"""数据适配器基类"""
import os
import logging
from abc import ABC, abstractmethod
from typing import Any, Iterator, Optional

import pandas as pd


class AdapterError(Exception):
    """适配器异常基类"""

    def __init__(self, message: str, file_path: Optional[str] = None, row_num: Optional[int] = None):
        self.message = message
        self.file_path = file_path
        self.row_num = row_num
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        parts = [self.message]
        if self.file_path:
            parts.append(f"文件: {self.file_path}")
        if self.row_num is not None:
            parts.append(f"行号: {self.row_num}")
        return " | ".join(parts)


class FileNotFoundError_(AdapterError):
    """文件不存在异常"""
    pass


class DataFormatError(AdapterError):
    """数据格式错误异常"""
    pass


class AbstractAdapter(ABC):
    """数据适配器抽象基类

    所有数据适配器需实现统一的加载接口，
    支持从不同格式（Excel/CSV/JSON）读取数据。
    默认chunk大小：5000行
    """

    # 默认chunk大小
    DEFAULT_CHUNK_SIZE = 5000

    def __init__(self, file_path: str | None = None):
        self.file_path = file_path
        self._cache: dict[str, Any] = {}
        self._logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    def load(self, file_path: str | None = None) -> list[Any]:
        """加载数据并返回对象列表"""
        pass

    @abstractmethod
    def parse_row(self, row: dict) -> Any:
        """将一行数据解析为对应的数据模型"""
        pass

    def clear_cache(self) -> None:
        """清除缓存"""
        self._cache.clear()

    def get_cache(self, key: str) -> Any | None:
        """获取缓存数据"""
        return self._cache.get(key)

    def set_cache(self, key: str, value: Any) -> None:
        """设置缓存数据"""
        self._cache[key] = value

    def _check_file_exists(self, file_path: str) -> None:
        """检查文件是否存在

        Args:
            file_path: 文件路径

        Raises:
            FileNotFoundError_: 文件不存在时抛出
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError_(
                f"数据文件不存在，请检查路径是否正确",
                file_path=file_path
            )

    def _read_file_chunks(
        self,
        file_path: str,
        chunk_size: Optional[int] = None,
        skip_empty_rows: bool = True
    ) -> Iterator[pd.DataFrame]:
        """分块读取文件

        Args:
            file_path: 文件路径
            chunk_size: 块大小，默认 DEFAULT_CHUNK_SIZE
            skip_empty_rows: 是否跳过空行

        Yields:
            DataFrame 块

        Raises:
            FileNotFoundError_: 文件不存在
            DataFormatError: 文件格式错误
        """
        self._check_file_exists(file_path)

        chunk_size = chunk_size or self.DEFAULT_CHUNK_SIZE

        # 检查文件扩展名
        if file_path.endswith(".csv"):
            reader = pd.read_csv(
                file_path,
                dtype=str,
                keep_default_na=False,
                chunksize=chunk_size,
                on_bad_lines="warn"
            )
        elif file_path.endswith((".xlsx", ".xls")):
            # Excel 文件不支持原生 chunk，先全部读入再分块
            df = pd.read_excel(file_path, dtype=str, keep_default_na=False)
            total_rows = len(df)
            for start in range(0, total_rows, chunk_size):
                end = min(start + chunk_size, total_rows)
                yield df.iloc[start:end]
            return
        else:
            raise DataFormatError(
                f"不支持的文件格式，仅支持 .csv, .xlsx, .xls",
                file_path=file_path
            )

        for chunk in reader:
            if skip_empty_rows:
                # 跳过空行（所有单元格都为空）
                chunk = chunk.dropna(how="all")
                # 跳过只有空白字符的行
                chunk = chunk[~chunk.apply(lambda row: all(str(v).strip() == "" for v in row), axis=1)]
            yield chunk

    def _read_file_safe(
        self,
        file_path: str,
        skip_empty_rows: bool = True
    ) -> pd.DataFrame:
        """安全读取整个文件

        Args:
            file_path: 文件路径
            skip_empty_rows: 是否跳过空行

        Returns:
            DataFrame

        Raises:
            FileNotFoundError_: 文件不存在
            DataFormatError: 文件格式错误
        """
        self._check_file_exists(file_path)

        try:
            if file_path.endswith(".csv"):
                df = pd.read_csv(
                    file_path,
                    dtype=str,
                    keep_default_na=False,
                    on_bad_lines="warn"
                )
            elif file_path.endswith((".xlsx", ".xls")):
                df = pd.read_excel(file_path, dtype=str, keep_default_na=False)
            else:
                raise DataFormatError(
                    f"不支持的文件格式，仅支持 .csv, .xlsx, .xls",
                    file_path=file_path
                )
        except pd.errors.EmptyDataError:
            self._logger.warning(f"文件为空: {file_path}")
            df = pd.DataFrame()
        except Exception as e:
            raise DataFormatError(
                f"读取文件失败: {str(e)}",
                file_path=file_path
            )

        if skip_empty_rows:
            df = df.dropna(how="all")
            df = df[~df.apply(lambda row: all(str(v).strip() == "" for v in row), axis=1)]

        self._logger.info(f"成功读取文件: {file_path}, 共 {len(df)} 行")
        return df

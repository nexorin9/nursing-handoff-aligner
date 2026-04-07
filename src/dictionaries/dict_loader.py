"""字典加载器

支持 YAML 配置热加载（watch 模式）。
"""

import os
import time
from pathlib import Path
from typing import Dict, Optional, Callable, List
import yaml

from .medication_dict import MedicationDict
from .vital_sign_dict import VitalSignDict
from .procedure_dict import ProcedureDict


class DictionaryLoader:
    """字典加载器，支持 YAML 配置文件热加载"""

    DEFAULT_DICT_DIR = "data/dictionaries"

    def __init__(
        self,
        dict_dir: Optional[str] = None,
        watch: bool = False,
        on_reload: Optional[Callable[[str], None]] = None
    ):
        """初始化字典加载器

        Args:
            dict_dir: 字典文件目录，默认使用 data/dictionaries
            watch: 是否启用文件监视（热加载）
            on_reload: 重新加载时的回调函数
        """
        self.dict_dir = dict_dir or self.DEFAULT_DICT_DIR
        self.watch = watch
        self.on_reload = on_reload

        # 字典实例
        self.medications = MedicationDict()
        self.vital_signs = VitalSignDict()
        self.procedures = ProcedureDict()

        # 文件修改时间缓存
        self._file_mtimes: Dict[str, float] = {}

        # 监视线程
        self._watching = False
        self._watch_thread = None

        # 加载字典
        self.reload()

    def _get_yaml_files(self) -> List[str]:
        """获取字典目录下的所有 YAML 文件"""
        yaml_files = []
        if os.path.isdir(self.dict_dir):
            for fname in os.listdir(self.dict_dir):
                if fname.endswith(('.yaml', '.yml')):
                    yaml_files.append(os.path.join(self.dict_dir, fname))
        return yaml_files

    def _load_yaml_file(self, filepath: str) -> Dict:
        """加载单个 YAML 文件"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                return data if data else {}
        except FileNotFoundError:
            return {}
        except yaml.YAMLError as e:
            print(f"Warning: Failed to parse {filepath}: {e}")
            return {}
        except Exception as e:
            print(f"Warning: Error reading {filepath}: {e}")
            return {}

    def _parse_medications_yaml(self, data: Dict) -> Dict[str, str]:
        """解析药品 YAML"""
        medications = {}
        if 'medications' in data:
            for item in data['medications']:
                if isinstance(item, dict):
                    standard = item.get('standard', '')
                    aliases = item.get('aliases', [])
                    if standard:
                        medications[standard] = standard
                        for alias in aliases:
                            medications[alias] = standard
                elif isinstance(item, str):
                    medications[item] = item
        return medications

    def _parse_vital_signs_yaml(self, data: Dict) -> Dict[str, str]:
        """解析生命体征 YAML"""
        vital_signs = {}
        if 'vital_signs' in data:
            for item in data['vital_signs']:
                if isinstance(item, dict):
                    standard = item.get('standard', '')
                    aliases = item.get('aliases', [])
                    if standard:
                        vital_signs[standard] = standard
                        for alias in aliases:
                            vital_signs[alias] = standard
                elif isinstance(item, str):
                    vital_signs[item] = item
        return vital_signs

    def _parse_procedures_yaml(self, data: Dict) -> Dict[str, str]:
        """解析检查/处置 YAML"""
        procedures = {}
        if 'procedures' in data:
            for item in data['procedures']:
                if isinstance(item, dict):
                    standard = item.get('standard', '')
                    aliases = item.get('aliases', [])
                    if standard:
                        procedures[standard] = standard
                        for alias in aliases:
                            procedures[alias] = standard
                elif isinstance(item, str):
                    procedures[item] = item
        return procedures

    def reload(self) -> None:
        """重新加载所有字典文件"""
        yaml_files = self._get_yaml_files()

        # 合并所有字典
        all_medications = {}
        all_vital_signs = {}
        all_procedures = {}

        for filepath in yaml_files:
            data = self._load_yaml_file(filepath)
            all_medications.update(self._parse_medications_yaml(data))
            all_vital_signs.update(self._parse_vital_signs_yaml(data))
            all_procedures.update(self._parse_procedures_yaml(data))

        # 更新字典实例
        if all_medications:
            self.medications = MedicationDict(all_medications)
        if all_vital_signs:
            self.vital_signs = VitalSignDict(all_vital_signs)
        if all_procedures:
            self.procedures = ProcedureDict(all_procedures)

        # 更新文件修改时间
        for filepath in yaml_files:
            try:
                self._file_mtimes[filepath] = os.path.getmtime(filepath)
            except OSError:
                pass

        # 触发回调
        if self.on_reload:
            self.on_reload("dictionaries")

    def check_and_reload(self) -> bool:
        """检查文件变化并重新加载

        Returns:
            是否发生了重新加载
        """
        if not self.watch:
            return False

        reloaded = False
        for filepath, old_mtime in list(self._file_mtimes.items()):
            try:
                current_mtime = os.path.getmtime(filepath)
                if current_mtime > old_mtime:
                    print(f"Detected change in {filepath}, reloading...")
                    self.reload()
                    reloaded = True
                    break
            except OSError:
                pass

        return reloaded

    def start_watching(self) -> None:
        """启动文件监视"""
        if self._watching:
            return

        self._watching = True
        self._watch_loop()

    def stop_watching(self) -> None:
        """停止文件监视"""
        self._watching = False

    def _watch_loop(self) -> None:
        """文件监视循环"""
        while self._watching:
            self.check_and_reload()
            time.sleep(1)  # 每秒检查一次

    def get_medication_normalized(self, medication_name: str) -> str:
        """标准化药品名称"""
        return self.medications.normalize(medication_name)

    def get_vital_sign_normalized(self, vital_sign_name: str) -> str:
        """标准化生命体征名称"""
        return self.vital_signs.normalize(vital_sign_name)

    def get_procedure_normalized(self, procedure_name: str) -> str:
        """标准化检查/处置名称"""
        return self.procedures.normalize(procedure_name)

    def normalize_term(self, term: str, term_type: str = "auto") -> str:
        """标准化术语

        Args:
            term: 术语名称
            term_type: 术语类型 ("medication", "vital_sign", "procedure", "auto")
                      auto 模式会依次尝试各字典

        Returns:
            标准化后的术语
        """
        if term_type == "medication":
            return self.get_medication_normalized(term)
        elif term_type == "vital_sign":
            return self.get_vital_sign_normalized(term)
        elif term_type == "procedure":
            return self.get_procedure_normalized(term)
        else:
            # auto 模式：依次尝试
            result = self.get_medication_normalized(term)
            if result == term:  # 未匹配，尝试生命体征
                result = self.get_vital_sign_normalized(term)
            if result == term:  # 仍未匹配，尝试检查/处置
                result = self.get_procedure_normalized(term)
            return result

    def get_statistics(self) -> Dict:
        """获取字典统计信息"""
        return {
            "medications_count": len(self.medications.to_dict()),
            "vital_signs_count": len(self.vital_signs.to_dict()),
            "procedures_count": len(self.procedures.to_dict()),
            "dict_dir": self.dict_dir,
            "yaml_files": self._get_yaml_files(),
            "watching": self._watching,
        }

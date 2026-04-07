"""医生医嘱数据适配器"""
import re
from datetime import datetime
from typing import Optional

import pandas as pd

from src.adapters.base_adapter import AbstractAdapter
from src.models.physician_order import PhysicianOrder


class PhysicianOrderAdapter(AbstractAdapter):
    """医生医嘱数据适配器

    从 Excel/CSV 文件读取医嘱数据，处理长期/临时医嘱分类、
    药品剂量解析、频次解析、状态映射。
    """

    # 字段映射表：源字段名 → 目标字段名
    FIELD_MAPPING: dict[str, str] = {
        "医嘱ID": "order_id",
        "医嘱编号": "order_id",
        "order_id": "order_id",
        "患者ID": "patient_id",
        "patient_id": "patient_id",
        "病区ID": "ward_id",
        "ward_id": "ward_id",
        "床位号": "bed_id",
        "bed_id": "bed_id",
        "开立时间": "order_time",
        "order_time": "order_time",
        "开始时间": "start_time",
        "start_time": "start_time",
        "结束时间": "end_time",
        "end_time": "end_time",
        "医嘱内容": "content",
        "content": "content",
        "医嘱类型": "order_type",
        "order_type": "order_type",
        "药品": "medication",
        "medication": "medication",
        "剂量": "dosage",
        "dosage": "dosage",
        "剂量单位": "dosage_unit",
        "dosage_unit": "dosage_unit",
        "频次": "frequency",
        "frequency": "frequency",
        "途径": "route",
        "route": "route",
        "给药途径": "route",
        "状态": "status",
        "status": "status",
        "开立医生": "physician_name",
        "physician_name": "physician_name",
        "医生": "physician_name",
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

    # 医嘱类型有效值
    VALID_ORDER_TYPES: set[str] = {"long_term", "temporary"}

    # 医嘱状态有效值
    VALID_STATUSES: set[str] = {"pending", "executed", "cancelled"}

    # 频次标准化映射
    FREQUENCY_MAP: dict[str, str] = {
        "每日一次": "qd",
        "每日两次": "bid",
        "每日三次": "tid",
        "每日四次": "qid",
        "必要时": "prn",
        "每12小时一次": "q12h",
        "每8小时一次": "q8h",
        "每6小时一次": "q6h",
        "每4小时一次": "q4h",
        "每晚一次": "qn",
        "每12h": "q12h",
        "每8h": "q8h",
        "每6h": "q6h",
        "每4h": "q4h",
        "qd": "qd",
        "bid": "bid",
        "tid": "tid",
        "qid": "qid",
        "prn": "prn",
        "q12h": "q12h",
        "q8h": "q8h",
        "q6h": "q6h",
        "q4h": "q4h",
        "qn": "qn",
        "once": "once",
        "st": "once",  # 立即执行
        "sos": "once",  # 必要时
    }

    # 给药途径标准化映射
    ROUTE_MAP: dict[str, str] = {
        "口服": "口服",
        "po": "口服",
        "静脉注射": "静注",
        "静注": "静注",
        "iv": "静注",
        "皮下注射": "皮下",
        "皮下": "皮下",
        "im": "皮下",
        "外用": "外用",
        "局部": "外用",
        "吸入": "吸入",
        "inh": "吸入",
        "舌下含服": "舌下",
        "舌下": "舌下",
        "皮内": "皮内",
        "id": "皮内",
        "静脉滴注": "静滴",
        "静滴": "静滴",
        "ivgtt": "静滴",
        "输液": "静滴",
    }

    # 长期医嘱关键词
    LONG_TERM_KEYWORDS: set[str] = {
        "长期", "long_term", "持续", "qd", "bid", "tid", "qid",
        "q12h", "q8h", "q6h", "q4h", "qn", "prn",
    }

    # 临时医嘱关键词
    TEMPORARY_KEYWORDS: set[str] = {
        "临时", "temporary", "st", "立即", "sos", "once",
    }

    # 医嘱类型直接映射
    ORDER_TYPE_DIRECT_MAP: dict[str, str] = {
        "长期": "long_term",
        "long_term": "long_term",
        "临时": "temporary",
        "temporary": "temporary",
    }

    def __init__(self, file_path: str | None = None):
        super().__init__(file_path)

    def load(
        self,
        file_path: str | None = None,
        chunk_size: int | None = None,
        skip_validation: bool = False
    ) -> list[PhysicianOrder]:
        """加载医嘱数据

        Args:
            file_path: 数据文件路径，支持 xlsx/csv/xls
            chunk_size: 块大小，None 时一次性加载所有数据
            skip_validation: 是否跳过数据验证（用于 dry-run 模式）

        Returns:
            PhysicianOrder 对象列表
        """
        target_path = file_path or self.file_path
        if not target_path:
            raise ValueError("必须提供 file_path 参数")

        cache_key = f"physician_orders:{target_path}"
        cached = self.get_cache(cache_key)
        if cached is not None:
            return cached

        # 检查文件是否存在
        import os
        if not os.path.exists(target_path):
            self._logger.error(f"医嘱文件不存在: {target_path}")
            raise FileNotFoundError(f"医嘱文件不存在: {target_path}")

        # 分块加载大数据文件
        if chunk_size:
            return self._load_chunked(target_path, chunk_size, skip_validation)

        # 读取文件
        try:
            df = self._read_file_safe(target_path)
        except Exception as e:
            self._logger.error(f"读取医嘱文件失败: {e}")
            raise

        if df.empty:
            self._logger.warning(f"医嘱文件为空: {target_path}")
            return []

        # 预处理：统一字段名
        df = self._normalize_columns(df)

        # 解析每行数据
        orders: list[PhysicianOrder] = []
        error_count = 0
        for idx, row in df.iterrows():
            row_num = idx + 2
            try:
                order = self.parse_row(row.to_dict())
                if order is not None:
                    orders.append(order)
            except Exception as e:
                error_count += 1
                self._logger.warning(f"第 {row_num} 行解析失败: {row.get('order_id', 'unknown')}, 错误: {e}")

        if error_count > 0:
            self._logger.warning(f"共有 {error_count} 行解析失败，已跳过")

        self._logger.info(f"成功加载 {len(orders)} 条医嘱")
        self.set_cache(cache_key, orders)
        return orders

    def _load_chunked(
        self,
        file_path: str,
        chunk_size: int,
        skip_validation: bool = False
    ) -> list[PhysicianOrder]:
        """分块加载医嘱数据

        Args:
            file_path: 文件路径
            chunk_size: 块大小
            skip_validation: 是否跳过验证

        Returns:
            PhysicianOrder 对象列表
        """
        orders: list[PhysicianOrder] = []
        total_rows = 0
        error_count = 0

        for chunk_df in self._read_file_chunks(file_path, chunk_size):
            # 预处理：统一字段名
            chunk_df = self._normalize_columns(chunk_df)

            chunk_start = total_rows
            for idx, row in chunk_df.iterrows():
                row_num = chunk_start + idx + 2
                try:
                    order = self.parse_row(row.to_dict())
                    if order is not None:
                        orders.append(order)
                except Exception as e:
                    error_count += 1
                    self._logger.warning(f"第 {row_num} 行解析失败: {e}")

            total_rows += len(chunk_df)

        if error_count > 0:
            self._logger.warning(f"分块加载完成，共有 {error_count} 行解析失败")

        self._logger.info(f"分块加载完成，共 {total_rows} 行，{len(orders)} 条有效记录")
        return orders

    def parse_row(self, row: dict) -> Optional[PhysicianOrder]:
        """将一行数据解析为 PhysicianOrder 模型

        Args:
            row: 原始数据字典（已统一字段名）

        Returns:
            PhysicianOrder 对象，若必填字段缺失则返回 None
        """
        # 提取必填字段
        order_id = row.get("order_id", "").strip()
        patient_id = row.get("patient_id", "").strip()
        ward_id = row.get("ward_id", "").strip()
        content = row.get("content", "").strip()

        if not order_id or not patient_id or not ward_id:
            return None

        # 解析时间
        order_time = self._parse_time(row.get("order_time", ""))
        if order_time is None:
            order_time = datetime.now()

        start_time = self._parse_time(row.get("start_time", ""))
        end_time = self._parse_time(row.get("end_time", ""))

        # 标准化医嘱类型
        order_type = self._normalize_order_type(row.get("order_type", ""), content)

        # 标准化状态
        status = self._normalize_status(row.get("status", ""))

        # 解析药品、剂量、频次（优先从单独字段获取，其次从内容中提取）
        medication = row.get("medication", "").strip() or None
        dosage = row.get("dosage", "").strip() or None
        dosage_unit = row.get("dosage_unit", "").strip() or None
        frequency = self._normalize_frequency(row.get("frequency", ""))
        route = self._normalize_route(row.get("route", ""))

        # 如果内容中有药品信息，尝试从中提取
        if content and (medication is None or dosage is None):
            parsed = self._parse_content(content)
            medication = medication or parsed.get("medication")
            dosage = dosage or parsed.get("dosage")
            dosage_unit = dosage_unit or parsed.get("dosage_unit")
            if frequency == "":
                frequency = parsed.get("frequency", "")
            if route == "":
                route = parsed.get("route", "")

        # 如果仍未解析出频次，尝试从医嘱类型推断
        if frequency == "" and order_type == "temporary":
            frequency = "once"

        physician_name = row.get("physician_name", "").strip() or None

        # 构建扩展字段
        extra = {k: v for k, v in row.items() if k not in (
            "order_id", "patient_id", "ward_id", "bed_id", "order_time",
            "start_time", "end_time", "content", "order_type", "medication",
            "dosage", "dosage_unit", "frequency", "route", "status", "physician_name"
        )}

        return PhysicianOrder(
            order_id=order_id,
            patient_id=patient_id,
            ward_id=ward_id,
            bed_id=row.get("bed_id", "").strip() or "未知",
            order_time=order_time,
            start_time=start_time,
            end_time=end_time,
            content=content,
            order_type=order_type,
            medication=medication,
            dosage=dosage,
            dosage_unit=dosage_unit,
            frequency=frequency or None,
            route=route or None,
            status=status,
            physician_name=physician_name,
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

    def _normalize_order_type(self, order_type: str, content: str) -> str:
        """标准化医嘱类型

        Args:
            order_type: 原始医嘱类型字段
            content: 医嘱内容（用于辅助判断）

        Returns:
            标准化后的医嘱类型 (long_term/temporary)
        """
        # 首先检查直接映射
        ot = order_type.strip()
        if ot in self.ORDER_TYPE_DIRECT_MAP:
            return self.ORDER_TYPE_DIRECT_MAP[ot]

        ot_lower = ot.lower()
        if ot_lower in self.VALID_ORDER_TYPES:
            return ot_lower

        # 从内容中推断医嘱类型
        content_lower = content.lower()

        # 检查是否包含临时医嘱关键词
        for keyword in self.TEMPORARY_KEYWORDS:
            if keyword.lower() in content_lower:
                return "temporary"

        # 检查是否包含长期医嘱关键词
        for keyword in self.LONG_TERM_KEYWORDS:
            if keyword.lower() in content_lower:
                return "long_term"

        # 默认按长期处理
        return "long_term"

    def _normalize_status(self, status: str) -> str:
        """标准化医嘱状态

        Args:
            status: 原始状态字段

        Returns:
            标准化后的状态 (pending/executed/cancelled)
        """
        status_map: dict[str, str] = {
            "待执行": "pending",
            "pending": "pending",
            "未执行": "pending",
            "已执行": "executed",
            "executed": "executed",
            "完成": "executed",
            "执行": "executed",
            "已取消": "cancelled",
            "cancelled": "cancelled",
            "取消": "cancelled",
            "停止": "cancelled",
            "停": "cancelled",
        }

        st = status.strip().lower()
        if st in self.VALID_STATUSES:
            return st
        return status_map.get(status, "pending")

    def _normalize_frequency(self, frequency: str) -> str:
        """标准化频次

        Args:
            frequency: 原始频次字段

        Returns:
            标准化后的频次编码
        """
        freq = frequency.strip().lower()
        return self.FREQUENCY_MAP.get(frequency, freq)

    def _normalize_route(self, route: str) -> str:
        """标准化给药途径

        Args:
            route: 原始途径字段

        Returns:
            标准化后的给药途径
        """
        r = route.strip().lower()
        return self.ROUTE_MAP.get(route, route)

    def _parse_content(self, content: str) -> dict:
        """从医嘱内容中解析药品信息

        支持格式示例：
        - "胰岛素 20U bid"
        - "头孢曲松 2g 静注 bid"
        - "50mg/drip"
        - "胰岛素 20U"

        Args:
            content: 医嘱内容原文

        Returns:
            包含 medication, dosage, dosage_unit, frequency, route 的字典
        """
        result = {
            "medication": None,
            "dosage": None,
            "dosage_unit": None,
            "frequency": "",
            "route": "",
        }

        if not content:
            return result

        # 标准化空白字符
        content = re.sub(r"\s+", " ", content.strip())

        # 匹配频次和给药途径（可能混合在一起，需要多次尝试）
        # 频次和给药途径通常在内容末尾，顺序可能是：频次 途径 或 途径
        freq_pattern = r"(qd|bid|tid|qid|prn|q12h|q8h|q6h|q4h|qn|once|st|sos)$"
        route_pattern = r"(口服|静注|皮下|外用|吸入|舌下|皮内|静滴|输液|po|iv|im|inh|id|ivgtt)$"

        # 尝试多次匹配，直到没有变化
        max_iterations = 3
        for _ in range(max_iterations):
            original_content = content

            # 尝试匹配频次（避免与 route 中的 'id' 混淆，使用负向查找）
            # 只匹配不在 route 关键词中间的情况
            freq_match = re.search(freq_pattern, content, re.IGNORECASE)
            if freq_match:
                # 检查匹配位置是否合理（频次前面应该有空格或数字）
                match_start = freq_match.start()
                if match_start > 0 and content[match_start - 1] in (" ", "\t", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
                    result["frequency"] = self._normalize_frequency(freq_match.group(1))
                    content = content[:freq_match.start()].strip()
                    continue  # 重新检查是否还有频次

            # 尝试匹配给药途径
            route_match = re.search(route_pattern, content, re.IGNORECASE)
            if route_match:
                result["route"] = self._normalize_route(route_match.group(1))
                content = content[:route_match.start()].strip()
                continue  # 重新检查是否还有频次

            # 没有更多匹配，退出循环
            break

        # 匹配剂量（格式：数字+单位）
        dosage_pattern = r"(\d+(?:\.\d+)?)\s*(mg|g|ml|U|IU|μg|mcg|万单位|万u)"
        dosage_match = re.search(dosage_pattern, content, re.IGNORECASE)
        if dosage_match:
            result["dosage"] = dosage_match.group(1)
            result["dosage_unit"] = dosage_match.group(2).lower()
            # 将剂量部分从内容中移除，剩下的可能是药品名
            content = content[:dosage_match.start()].strip()

        # 剩余部分尝试作为药品名
        # 常见药品名关键词
        medication_keywords = [
            "胰岛素", "头孢", "青霉素", "阿莫西林", "红霉素", "氯霉素",
            "庆大霉素", "阿奇霉素", "克拉霉素", "左氧氟沙星", "氧氟沙星",
            "甲硝唑", "奥美拉唑", "兰索拉唑", "泮托拉唑", "埃索美拉唑",
            "法莫替丁", "雷尼替丁", "西咪替丁", "硫糖铝", "蒙脱石",
            "地塞米松", "氢化可的松", "泼尼松", "甲泼尼龙", "强的松",
            "速尿", "呋塞米", "螺内酯", "氢氯噻嗪", "氨苯蝶啶",
            "硝苯地平", "氨氯地平", "非洛地平", "贝那普利", "卡托普利",
            "培哚普利", "氯沙坦", "缬沙坦", "厄贝沙坦", "替米沙坦",
            "美托洛尔", "比索洛尔", "阿替洛尔", "卡维地洛", "拉贝洛尔",
            "胺碘酮", "利多卡因", "普罗帕酮", "美西律",
            "阿司匹林", "氯吡格雷", "替格瑞洛", "华法林", "低分子肝素",
            "普通肝素", "凝血酶原", "维生素", "葡萄糖", "氯化钠", "生理盐水",
            "林格", "乳酸钠", "碳酸氢钠", "氯化钾", "硫酸镁", "葡萄糖酸钙",
            "氨茶碱", "茶碱", "沙丁胺醇", "特布他林", "异丙托溴铵",
            "布地奈德", "氟替卡松", "倍氯米松", "孟鲁司特", "顺尔宁",
            "奥司他韦", "金刚烷胺", "利巴韦林", "阿昔洛韦", "更昔洛韦",
            "干扰素", "胸腺肽", "丙种球蛋白", "白蛋白", "氨基酸", "脂肪乳",
            "顺铂", "卡铂", "奥沙利铂", "紫杉醇", "多西他赛", "吉西他滨",
            "氟尿嘧啶", "替吉奥", "卡培他滨", "伊马替尼", "吉非替尼",
            "厄洛替尼", "索拉非尼", "舒尼替尼", "贝伐单抗", "曲妥珠单抗",
            "利妥昔单抗", "西妥昔单抗", "帕尼单抗", "PD-1", "PD-L1",
            "吗啡", "芬太尼", "哌替啶", "曲马多", "羟考酮", "丁丙诺啡",
            "地西泮", "苯巴比妥", "地西泮", "氯硝西泮", "劳拉西泮", "咪达唑仑",
            "氯丙嗪", "奋乃静", "氟哌啶醇", "奥氮平", "利培酮", "喹硫平",
            "阿普唑仑", "艾司唑仑", "氯硝西泮", "佐匹克隆", "唑吡坦",
            "氟伏沙明", "帕罗西汀", "舍曲林", "氟西汀", "西酞普兰", "艾司西酞普兰",
            "文拉法辛", "度洛西汀", "米氮平", "曲唑酮", "安非他酮",
        ]

        content_lower = content.lower()
        for med in medication_keywords:
            if med.lower() in content_lower:
                result["medication"] = med
                break

        # 如果没有匹配到药品名但有内容，把整个内容作为药品名
        if result["medication"] is None and content:
            result["medication"] = content

        return result
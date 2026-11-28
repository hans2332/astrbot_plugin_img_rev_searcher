"""与 AstrBot 无关的图片链接和文本处理工具。"""

import os
from typing import Iterable, List, Optional
from urllib.parse import urlparse

try:
    from .constants import EXTENSIONLESS_IMAGE_HOSTS
except ImportError:  # 兼容独立导入工具模块
    from constants import EXTENSIONLESS_IMAGE_HOSTS


def is_image_url(text: str) -> bool:
    """
    判断文本是否为 HTTP(S) 图片 URL，允许指定图床的无扩展名链接

    参数:
        text (str): 待检测文本

    返回:
        bool: 是图片则True，否则False

    异常:
        无
    """
    try:
        parsed = urlparse(text)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if parsed.path.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")):
        return True
    return parsed.hostname in EXTENSIONLESS_IMAGE_HOSTS and not os.path.splitext(parsed.path)[1]


def split_text_by_length(text: str, max_length: int = 4000) -> List[str]:
    """
    按最大长度将长文本智能断行拆分，优先按50连字符切分

    参数:
        text (str): 待分割文本
        max_length (int): 每段最大长度

    返回:
        List[str]: 拆分碎片

    异常:
        无
    """
    if len(text) <= max_length:
        return [text]
    separator = "-" * 50
    result = []
    while text:
        if len(text) <= max_length:
            result.append(text)
            break
        cut_index = max_length
        separator_index = text.rfind(separator, 0, max_length)
        if separator_index != -1 and separator_index > max_length // 2:
            cut_index = separator_index + len(separator)
        result.append(text[:cut_index])
        text = text[cut_index:]
    return result


def format_trigger_examples(trigger_keywords: Iterable[str]) -> str:
    """按配置顺序展示当前触发词。"""
    return "、".join(f"「{keyword}」" for keyword in trigger_keywords)


def first_enabled_alias(engines: Iterable[str], engine_keywords: dict) -> Optional[str]:
    """查找当前可用引擎的首个配置别名。"""
    return next(
        (alias for engine in engines for alias, target in engine_keywords.items() if target == engine),
        None,
    )

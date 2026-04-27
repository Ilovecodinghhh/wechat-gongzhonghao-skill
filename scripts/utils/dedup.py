"""
去重逻辑模块
- 基于"公司名+岗位名" MD5 唯一标识
- 避免推送重复的招聘信息
- 通用的文章去重（基于标题 + 内容摘要）
"""

import hashlib
from typing import Dict, List, Optional


def _md5(text: str) -> str:
    return hashlib.md5(text.strip().lower().encode("utf-8")).hexdigest()


def dedup_recruitment(items: List[Dict], key_fields: Optional[List[str]] = None) -> List[Dict]:
    """
    招聘信息去重
    默认基于 company + job_title 生成唯一标识
    
    Args:
        items: 招聘信息列表，每项是一个 dict
        key_fields: 用于生成唯一标识的字段名列表
    
    Returns:
        去重后的列表
    """
    if key_fields is None:
        key_fields = ["company", "job_title"]

    seen = set()
    result = []

    for item in items:
        key_parts = [str(item.get(f, "")) for f in key_fields]
        key = _md5("|".join(key_parts))

        if key not in seen:
            seen.add(key)
            item["_dedup_key"] = key
            result.append(item)

    return result


def dedup_articles(articles: List[Dict], threshold: float = 0.85) -> List[Dict]:
    """
    文章去重（基于标题相似度）
    
    简单策略：标题完全一致或者非常相似（去除空格和标点后一致）则去重
    
    Args:
        articles: 文章列表
        threshold: 相似度阈值（预留，当前使用精确匹配）
    
    Returns:
        去重后的文章列表
    """
    import re

    seen_titles = set()
    result = []

    for article in articles:
        title = article.get("title", "")
        # 标准化标题：去除空格、标点
        normalized = re.sub(r"[\s\u3000\W]+", "", title.lower())

        if normalized and normalized not in seen_titles:
            seen_titles.add(normalized)
            result.append(article)
        elif not normalized:
            # 无标题的文章保留
            result.append(article)

    return result


def generate_recruitment_id(company: str, job_title: str, location: str = "") -> str:
    """
    生成招聘信息的唯一标识符
    
    Args:
        company: 公司名称
        job_title: 岗位名称
        location: 工作地点（可选）
    
    Returns:
        MD5 哈希字符串
    """
    raw = f"{company}|{job_title}|{location}".strip().lower()
    return _md5(raw)

"""
质量评分模块
- 引用密度：文章是否引用了正规文献（高分）
- 广告比率：文中是否插入了过多无关营销内容（低分）
- 主体资质：发布者是否为该领域的认证主体
- 原创性：内容原创度
- 情感中立性：是否含有过度煽动性词汇
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# 默认权重
DEFAULT_WEIGHTS = {
    "citation_density": 0.25,
    "ad_ratio": -0.20,
    "account_authority": 0.25,
    "originality": 0.15,
    "sentiment_neutrality": 0.15,
}

# 广告/营销关键词
AD_KEYWORDS = [
    "关注我", "点击关注", "长按识别", "扫码关注", "点赞在看",
    "优惠券", "限时特价", "折扣", "返利", "代购",
    "免费领取", "立即抢购", "加微信", "群聊", "私聊",
    "点击阅读原文", "往期回顾", "转发朋友圈",
]

# 煽动性/标题党关键词
SENSATIONAL_KEYWORDS = [
    "震惊", "惊呆了", "万万没想到", "细思极恐", "不转不是中国人",
    "速看", "紧急扩散", "刚刚", "突发", "炸裂",
    "99%的人不知道", "太可怕了", "千万别", "必须转发",
]


@dataclass
class QualityScore:
    """文章质量评分结果"""
    overall: float = 0.0
    citation_density: float = 0.0
    ad_ratio: float = 0.0
    account_authority: float = 0.0
    originality: float = 0.0
    sentiment_neutrality: float = 0.0
    details: Dict = field(default_factory=dict)
    level: str = "unknown"  # low / medium / high


def count_citations(text: str) -> int:
    """统计文中引用/参考文献数量"""
    patterns = [
        r"\b10\.\d{4,}/\S+",       # DOI
        r"\[\d+\]",                  # [1] 类引用
        r"参考文献|References",
        r"arXiv:\d{4}\.\d+",        # arXiv ID
        r"PMID:\s*\d+",             # PubMed ID
        r"ISBN[\s:-]*[\d-]+",        # ISBN
    ]
    count = 0
    for p in patterns:
        count += len(re.findall(p, text, re.IGNORECASE))
    return count


def count_ad_elements(text: str) -> int:
    """统计广告/营销元素数量"""
    count = 0
    for kw in AD_KEYWORDS:
        if kw in text:
            count += 1
    return count


def count_sensational_elements(text: str) -> int:
    """统计煽动性/标题党元素数量"""
    count = 0
    for kw in SENSATIONAL_KEYWORDS:
        if kw in text:
            count += 1
    return count


def score_article(
    text: str,
    title: str = "",
    is_whitelist: bool = False,
    is_verified_entity: bool = False,
    weights: Optional[Dict] = None,
) -> QualityScore:
    """
    对文章进行质量评分
    
    Args:
        text: 文章正文
        title: 文章标题
        is_whitelist: 是否来自白名单账号
        is_verified_entity: 是否为认证主体
        weights: 自定义权重
    
    Returns:
        QualityScore 评分结果
    """
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    full_text = f"{title}\n{text}"
    text_len = max(len(text), 1)

    # 1. 引用密度 (0-1)
    citations = count_citations(text)
    citation_score = min(citations / 5.0, 1.0)  # 5+ 引用 = 满分

    # 2. 广告比率 (0-1, 越高越差)
    ads = count_ad_elements(text)
    ad_score = max(1.0 - (ads / 8.0), 0.0)  # 8+ 广告元素 = 0分

    # 3. 主体资质 (0-1)
    authority_score = 0.5  # 默认中等
    if is_whitelist:
        authority_score = 0.9
    if is_verified_entity:
        authority_score = min(authority_score + 0.3, 1.0)

    # 4. 原创性估算 (简化版: 基于文章长度和结构)
    originality_score = 0.5
    if text_len > 2000:
        originality_score += 0.2
    if citations > 0:
        originality_score += 0.1
    if re.search(r"(笔者|我们团队|本文作者|课题组)", text):
        originality_score += 0.2
    originality_score = min(originality_score, 1.0)

    # 5. 情感中立性 (0-1)
    sensational = count_sensational_elements(full_text)
    sentiment_score = max(1.0 - (sensational / 5.0), 0.0)

    # 加权总分
    overall = (
        w["citation_density"] * citation_score
        + w["ad_ratio"] * (1 - ad_score)  # 注意: ad_ratio 是负权重
        + w["account_authority"] * authority_score
        + w["originality"] * originality_score
        + w["sentiment_neutrality"] * sentiment_score
    )
    overall = max(min(overall, 1.0), 0.0)

    # 等级
    if overall >= 0.75:
        level = "high"
    elif overall >= 0.4:
        level = "medium"
    else:
        level = "low"

    return QualityScore(
        overall=round(overall, 3),
        citation_density=round(citation_score, 3),
        ad_ratio=round(1 - ad_score, 3),
        account_authority=round(authority_score, 3),
        originality=round(originality_score, 3),
        sentiment_neutrality=round(sentiment_score, 3),
        level=level,
        details={
            "citation_count": citations,
            "ad_element_count": ads,
            "sensational_count": sensational,
            "text_length": text_len,
            "is_whitelist": is_whitelist,
            "is_verified_entity": is_verified_entity,
        },
    )

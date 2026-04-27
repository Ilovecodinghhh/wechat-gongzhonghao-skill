#!/usr/bin/env python3
"""
微信公众号深度搜索模块

功能：
- 多维搜索：公众号名称 + 关键词 + 时间段组合查询
- 白名单优先路由：优先检索高权重账号
- 双步检索法：第三方 API 获取列表 → RAG 深度语义检索
- 缓存机制：减少重复请求

使用示例：
    python search.py --keyword "钙钛矿电池" --days 7 --source academic
    python search.py --account "腾讯招聘" --days 30 --source recruitment
    python search.py --keyword "低空经济 补贴" --region "上海" --source policy
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import requests
import yaml

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from utils.cache_manager import CacheManager, make_cache_key
from utils.proxy_pool import ProxyPool


def load_config() -> dict:
    """加载配置"""
    config_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def load_whitelist(source: str) -> List[Dict]:
    """加载白名单"""
    config_dir = Path(__file__).parent.parent / "config"
    mapping = {
        "academic": "whitelist_academic.json",
        "recruitment": "whitelist_recruitment.json",
        "policy": "whitelist_official.json",
        "official": "whitelist_official.json",
    }

    filename = mapping.get(source)
    if not filename:
        return []

    filepath = config_dir / filename
    if not filepath.exists():
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    accounts = []
    for cat in data.get("categories", {}).values():
        for acc in cat.get("accounts", []):
            accounts.append(acc)
    return accounts


class WeChatSearcher:
    """微信公众号搜索引擎"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or load_config()
        self.cache = CacheManager(self.config.get("cache"))
        self.proxy = ProxyPool(self.config.get("proxy"))
        self.search_config = self.config.get("search", {})

    def search(
        self,
        keyword: str = "",
        account: str = "",
        days: int = 7,
        source: str = "general",
        region: str = "",
        max_results: int = 20,
    ) -> List[Dict]:
        """
        执行搜索
        
        Args:
            keyword: 搜索关键词
            account: 指定公众号名称
            days: 搜索时间范围（天）
            source: 信源类型 (academic / recruitment / policy / general)
            region: 地区筛选
            max_results: 最大结果数
        
        Returns:
            文章列表 [{"title", "url", "account", "date", "summary"}, ...]
        """
        # 1. 检查缓存
        cache_key = make_cache_key(
            "search", keyword=keyword, account=account,
            days=days, source=source, region=region
        )
        cached = self.cache.get(cache_key)
        if cached:
            print(f"[CACHE HIT] Found {len(cached)} cached results")
            return cached

        # 2. 加载白名单
        whitelist = load_whitelist(source)
        whitelist_names = {a["name"] for a in whitelist}

        # 3. 执行搜索（双步检索法 - 第一步）
        results = []

        # 尝试搜狗微信搜索
        if self.search_config.get("sogou", {}).get("enabled"):
            sogou_results = self._search_sogou(keyword, account, days)
            results.extend(sogou_results)

        # 尝试第三方 API
        if self.search_config.get("third_party", {}).get("enabled"):
            tp_results = self._search_third_party(keyword, account, days)
            results.extend(tp_results)

        # 如果没有配置 API，使用 Jina/Tavily 等通用方法
        if not results:
            results = self._search_fallback(keyword, account, days, region)

        # 4. 白名单优先排序
        def sort_key(article):
            is_whitelisted = article.get("account", "") in whitelist_names
            return (0 if is_whitelisted else 1, article.get("date", ""))

        results.sort(key=sort_key)

        # 5. 标记白名单来源
        for r in results:
            r["is_whitelist"] = r.get("account", "") in whitelist_names

        # 6. 截断结果
        results = results[:max_results]

        # 7. 缓存结果
        self.cache.set(cache_key, results, "search_results")

        print(f"[SEARCH] Found {len(results)} results for: {keyword or account}")
        return results

    def _search_sogou(self, keyword: str, account: str, days: int) -> List[Dict]:
        """通过搜狗微信搜索"""
        api_url = self.search_config.get("sogou", {}).get("api_url", "")
        api_key = self.search_config.get("sogou", {}).get("api_key", "")

        if not api_url:
            return []

        params = {
            "query": keyword or account,
            "type": "article" if keyword else "account",
            "days": days,
        }

        try:
            self.proxy.wait_for_rate_limit()
            resp = requests.get(
                api_url,
                params=params,
                headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
                **self.proxy.get_request_kwargs(),
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            return self._normalize_results(data.get("results", []))
        except Exception as e:
            print(f"[WARN] Sogou search failed: {e}")
            return []

    def _search_third_party(self, keyword: str, account: str, days: int) -> List[Dict]:
        """通过第三方 API 搜索"""
        api_url = self.search_config.get("third_party", {}).get("api_url", "")
        api_key = self.search_config.get("third_party", {}).get("api_key", "")

        if not api_url:
            return []

        try:
            self.proxy.wait_for_rate_limit()
            resp = requests.get(
                api_url,
                params={"q": keyword or account, "days": days},
                headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            return self._normalize_results(data.get("data", []))
        except Exception as e:
            print(f"[WARN] Third-party search failed: {e}")
            return []

    def _search_fallback(
        self, keyword: str, account: str, days: int, region: str = ""
    ) -> List[Dict]:
        """
        降级搜索：使用通用搜索引擎
        构造针对性的搜索查询
        """
        query_parts = []
        if keyword:
            query_parts.append(keyword)
        if account:
            query_parts.append(f'"{account}"')
        if region:
            query_parts.append(region)
        query_parts.append("微信公众号")
        query_parts.append("site:mp.weixin.qq.com")

        query = " ".join(query_parts)

        print(f"[FALLBACK] Using general search: {query}")
        print("[INFO] Configure search APIs in settings.yaml for better results")

        # 返回一个占位结果，提示需要配置 API
        return [{
            "title": f"[请配置搜索 API] 搜索: {keyword or account}",
            "url": "",
            "account": account or "unknown",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "summary": f"请在 config/settings.yaml 中配置搜索 API 以获得真实结果。"
                       f"推荐搜索查询: {query}",
            "is_fallback": True,
        }]

    def _normalize_results(self, raw_results: List) -> List[Dict]:
        """标准化搜索结果格式"""
        normalized = []
        for item in raw_results:
            normalized.append({
                "title": item.get("title", ""),
                "url": item.get("url", item.get("link", "")),
                "account": item.get("account", item.get("source", "")),
                "date": item.get("date", item.get("publish_time", "")),
                "summary": item.get("summary", item.get("description", "")),
            })
        return normalized


def main():
    parser = argparse.ArgumentParser(description="微信公众号深度搜索")
    parser.add_argument("--keyword", "-k", default="", help="搜索关键词")
    parser.add_argument("--account", "-a", default="", help="指定公众号名称")
    parser.add_argument("--days", "-d", type=int, default=7, help="搜索时间范围（天）")
    parser.add_argument("--source", "-s", default="general",
                        choices=["academic", "recruitment", "policy", "general"],
                        help="信源类型")
    parser.add_argument("--region", "-r", default="", help="地区筛选")
    parser.add_argument("--max", "-m", type=int, default=20, help="最大结果数")
    parser.add_argument("--output", "-o", default="", help="输出文件路径")

    args = parser.parse_args()

    if not args.keyword and not args.account:
        parser.error("至少指定 --keyword 或 --account 之一")

    searcher = WeChatSearcher()
    results = searcher.search(
        keyword=args.keyword,
        account=args.account,
        days=args.days,
        source=args.source,
        region=args.region,
        max_results=args.max,
    )

    output = json.dumps(results, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"[OUTPUT] Results saved to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()

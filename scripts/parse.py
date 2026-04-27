#!/usr/bin/env python3
"""
微信公众号内容解析模块

功能：
- 将公众号 URL 转化为干净的 Markdown 文本
- 过滤"关注我"、"往期回顾"等干扰信息
- 支持多种解析模式：full / recruitment / academic / policy
- 结构化信息提取（招聘岗位、学术文献、政策条文）

使用示例：
    python parse.py --url "https://mp.weixin.qq.com/s/xxx" --mode full
    python parse.py --url "https://mp.weixin.qq.com/s/xxx" --mode recruitment
    python parse.py --url "https://mp.weixin.qq.com/s/xxx" --mode academic
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import yaml

sys.path.insert(0, str(Path(__file__).parent))

from utils.cache_manager import CacheManager, make_cache_key

# 需要过滤的干扰文本模式
NOISE_PATTERNS = [
    r"关注.*?公众号",
    r"点击.*?关注",
    r"长按.*?识别",
    r"扫码.*?关注",
    r"往期.*?回顾",
    r"精彩.*?推荐",
    r"点赞.*?在看",
    r"转发.*?朋友圈",
    r"阅读原文",
    r"↓↓↓",
    r"👇👇👇",
    r"▼.*?▼",
    r"广告\s*$",
]


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


class ArticleParser:
    """公众号文章解析器"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or load_config()
        self.cache = CacheManager(self.config.get("cache"))
        self.parser_config = self.config.get("parser", {})

    def parse(self, url: str, mode: str = "full") -> Dict:
        """
        解析公众号文章
        
        Args:
            url: 文章 URL
            mode: 解析模式 (full / recruitment / academic / policy)
        
        Returns:
            解析结果字典
        """
        # 检查缓存
        cache_key = make_cache_key("article", url=url, mode=mode)
        cached = self.cache.get(cache_key)
        if cached:
            print(f"[CACHE HIT] Article cached")
            return cached

        # 获取文章内容
        raw_content = self._fetch_content(url)
        if not raw_content:
            return {"error": "Failed to fetch article content", "url": url}

        # 清理干扰内容
        clean_content = self._clean_content(raw_content.get("content", ""))

        # 基础结果
        result = {
            "url": url,
            "title": raw_content.get("title", ""),
            "author": raw_content.get("author", ""),
            "date": raw_content.get("date", ""),
            "content": clean_content,
            "word_count": len(clean_content),
            "images": raw_content.get("images", []),
            "mode": mode,
            "parsed_at": datetime.now().isoformat(),
        }

        # 根据模式进行结构化提取
        if mode == "recruitment":
            result["structured"] = self._extract_recruitment(clean_content)
        elif mode == "academic":
            result["structured"] = self._extract_academic(clean_content)
        elif mode == "policy":
            result["structured"] = self._extract_policy(clean_content)
        else:
            result["structured"] = self._extract_summary(clean_content)

        # 缓存
        self.cache.set(cache_key, result, "article_content")
        return result

    def _fetch_content(self, url: str) -> Optional[Dict]:
        """获取文章内容（通过 Jina Reader 或 Firecrawl）"""

        # 尝试 Jina Reader
        if self.parser_config.get("jina", {}).get("enabled", True):
            content = self._fetch_via_jina(url)
            if content:
                return content

        # 尝试 Firecrawl
        if self.parser_config.get("firecrawl", {}).get("enabled"):
            content = self._fetch_via_firecrawl(url)
            if content:
                return content

        # 降级：直接请求 + readability
        return self._fetch_direct(url)

    def _fetch_via_jina(self, url: str) -> Optional[Dict]:
        """通过 Jina Reader API 获取内容"""
        base_url = self.parser_config.get("jina", {}).get("base_url", "https://r.jina.ai")
        api_key = self.parser_config.get("jina", {}).get("api_key", "")

        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

            resp = requests.get(f"{base_url}/{url}", headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            return {
                "title": data.get("data", {}).get("title", ""),
                "content": data.get("data", {}).get("content", ""),
                "author": data.get("data", {}).get("author", ""),
                "date": data.get("data", {}).get("publishedTime", ""),
                "images": data.get("data", {}).get("images", []),
            }
        except Exception as e:
            print(f"[WARN] Jina Reader failed: {e}")
            return None

    def _fetch_via_firecrawl(self, url: str) -> Optional[Dict]:
        """通过 Firecrawl API 获取内容"""
        base_url = self.parser_config.get("firecrawl", {}).get("base_url", "")
        api_key = self.parser_config.get("firecrawl", {}).get("api_key", "")

        if not base_url or not api_key:
            return None

        try:
            resp = requests.post(
                f"{base_url}/v0/scrape",
                json={"url": url},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()

            return {
                "title": data.get("data", {}).get("metadata", {}).get("title", ""),
                "content": data.get("data", {}).get("markdown", ""),
                "author": "",
                "date": "",
                "images": [],
            }
        except Exception as e:
            print(f"[WARN] Firecrawl failed: {e}")
            return None

    def _fetch_direct(self, url: str) -> Optional[Dict]:
        """直接请求并使用 readability 解析"""
        try:
            resp = requests.get(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                                  "Chrome/120.0.0.0 Safari/537.36"
                },
                timeout=30,
            )
            resp.raise_for_status()

            try:
                from readability import Document
                doc = Document(resp.text)
                from markdownify import markdownify
                content = markdownify(doc.summary())
                title = doc.title()
            except ImportError:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "lxml")
                content = soup.get_text(separator="\n", strip=True)
                title = soup.title.string if soup.title else ""

            return {
                "title": title,
                "content": content,
                "author": "",
                "date": "",
                "images": [],
            }
        except Exception as e:
            print(f"[WARN] Direct fetch failed: {e}")
            return None

    def _clean_content(self, text: str) -> str:
        """清理干扰内容"""
        for pattern in NOISE_PATTERNS:
            text = re.sub(pattern, "", text, flags=re.DOTALL)

        # 清理多余空行
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _extract_summary(self, text: str) -> Dict:
        """提取核心摘要"""
        sentences = re.split(r"[。！？\n]", text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 10]

        return {
            "type": "summary",
            "key_points": sentences[:5],  # 前 5 个关键句
            "total_sentences": len(sentences),
        }

    def _extract_recruitment(self, text: str) -> Dict:
        """提取招聘信息"""
        jobs = []

        # 提取岗位名称
        job_patterns = [
            r"(?:岗位|职位|招聘)[:：\s]*([^\n,，。]+)",
            r"【([^】]*(?:工程师|研发|产品|设计|运营|分析|算法)[^】]*)】",
        ]

        found_jobs = set()
        for p in job_patterns:
            for m in re.finditer(p, text):
                job_title = m.group(1).strip()
                if job_title and len(job_title) < 50:
                    found_jobs.add(job_title)

        # 提取薪资
        salary_pattern = r"(\d+[kK万]?\s*[-~至到]\s*\d+[kK万]?(?:/月)?)"
        salaries = re.findall(salary_pattern, text)

        # 提取工作地点
        location_pattern = r"(?:地[点址]|坐标|工作城市)[:：\s]*([^\n,，。]{2,20})"
        locations = re.findall(location_pattern, text)

        # 提取截止日期
        deadline_pattern = r"(?:截止|deadline|截至|申请.*?前)[:：\s]*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2})"
        deadlines = re.findall(deadline_pattern, text, re.IGNORECASE)

        # 提取投递链接/邮箱
        emails = re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
        links = re.findall(r"(https?://[^\s<>\"']+)", text)
        apply_links = [l for l in links if any(k in l.lower() for k in
                       ["apply", "career", "job", "recruit", "hr", "zhaopin"])]

        return {
            "type": "recruitment",
            "jobs": list(found_jobs),
            "salaries": salaries[:5],
            "locations": locations[:5],
            "deadlines": deadlines[:3],
            "apply_emails": emails[:3],
            "apply_links": apply_links[:5],
            "job_count": len(found_jobs),
        }

    def _extract_academic(self, text: str) -> Dict:
        """提取学术信息"""
        # DOI
        dois = re.findall(r"10\.\d{4,}/\S+", text)

        # arXiv ID
        arxiv_ids = re.findall(r"arXiv:\s*(\d{4}\.\d+(?:v\d+)?)", text, re.IGNORECASE)

        # 论文标题（引号中的内容，可能是论文名）
        paper_titles = re.findall(r"[《「"](.*?(?:研究|分析|方法|模型|Theory|Method|Learning|Network)[^》」"]*)[》」"]", text)

        # 核心结论关键句
        conclusion_indicators = ["研究发现", "结果表明", "表明", "发现", "证明", "揭示",
                                  "This study", "We found", "Results show"]
        conclusions = []
        for indicator in conclusion_indicators:
            for m in re.finditer(f"{indicator}[,，:]?([^。！？.!?]+)", text):
                conclusions.append(f"{indicator}{m.group(1).strip()}")

        # 参考文献计数
        ref_count = len(re.findall(r"\[\d+\]", text))

        return {
            "type": "academic",
            "dois": list(set(dois)),
            "arxiv_ids": list(set(arxiv_ids)),
            "paper_titles": paper_titles[:10],
            "key_conclusions": conclusions[:5],
            "reference_count": ref_count,
        }

    def _extract_policy(self, text: str) -> Dict:
        """提取政策信息"""
        # 金额
        amounts = re.findall(r"(\d+(?:\.\d+)?(?:万元|亿元|元|万|亿))", text)

        # 政策文号
        doc_numbers = re.findall(r"[（(]\d{4}[)）]\s*第?\d+号?", text)

        # 日期
        dates = re.findall(r"\d{4}年\d{1,2}月\d{1,2}日", text)

        # 补贴/优惠条件
        subsidy_patterns = [
            r"(?:补贴|奖励|资助|扶持)[:：]?([^。！？\n]{5,50})",
            r"(?:最高|不超过)(\d+(?:\.\d+)?(?:万元|亿元|元))",
        ]
        subsidies = []
        for p in subsidy_patterns:
            subsidies.extend(re.findall(p, text))

        return {
            "type": "policy",
            "amounts": amounts[:10],
            "document_numbers": doc_numbers[:5],
            "key_dates": dates[:5],
            "subsidies": subsidies[:10],
        }


def main():
    parser = argparse.ArgumentParser(description="微信公众号内容解析")
    parser.add_argument("--url", "-u", required=True, help="文章 URL")
    parser.add_argument("--mode", "-m", default="full",
                        choices=["full", "recruitment", "academic", "policy"],
                        help="解析模式")
    parser.add_argument("--output", "-o", default="", help="输出文件路径")

    args = parser.parse_args()

    article_parser = ArticleParser()
    result = article_parser.parse(args.url, mode=args.mode)

    output = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"[OUTPUT] Parsed result saved to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()

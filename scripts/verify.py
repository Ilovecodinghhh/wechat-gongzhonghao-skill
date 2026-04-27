#!/usr/bin/env python3
"""
验证与评分模块

功能：
- 学术验证：通过 Semantic Scholar / Arxiv / Crossref 确认论文真实性
- 企业验证：校验发布者企业信用
- 文章质量评分：引用密度 + 广告比率 + 主体资质 + 原创性 + 情感中立性
- 交叉验证：数据与外部知识库比对

使用示例：
    python verify.py --url "https://mp.weixin.qq.com/s/xxx" --check all
    python verify.py --doi "10.1234/example" --check citation
    python verify.py --company "腾讯科技" --check enterprise
"""

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional

import requests
import yaml

sys.path.insert(0, str(Path(__file__).parent))

from utils.cache_manager import CacheManager, make_cache_key
from utils.scoring import score_article, QualityScore


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


class ArticleVerifier:
    """文章验证与评分引擎"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or load_config()
        self.cache = CacheManager(self.config.get("cache"))
        self.verify_config = self.config.get("verification", {})

    def verify(
        self,
        url: str = "",
        doi: str = "",
        company: str = "",
        text: str = "",
        title: str = "",
        check: str = "all",
    ) -> Dict:
        """
        执行验证
        
        Args:
            url: 文章 URL（配合 parse 模块使用）
            doi: DOI 编号
            company: 公司名称
            text: 文章正文
            title: 文章标题
            check: 检查类型 (all / citation / enterprise / quality)
        
        Returns:
            验证结果字典
        """
        result = {
            "url": url,
            "checks_performed": [],
            "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

        if check in ("all", "citation") and doi:
            citation_result = self.verify_citation(doi)
            result["citation"] = citation_result
            result["checks_performed"].append("citation")

        if check in ("all", "enterprise") and company:
            enterprise_result = self.verify_enterprise(company)
            result["enterprise"] = enterprise_result
            result["checks_performed"].append("enterprise")

        if check in ("all", "quality") and text:
            quality_result = self.score_quality(text, title)
            result["quality"] = asdict(quality_result)
            result["checks_performed"].append("quality")

        return result

    def verify_citation(self, doi: str) -> Dict:
        """
        验证学术引用
        通过 Semantic Scholar / Crossref 查询论文信息
        """
        result = {
            "doi": doi,
            "verified": False,
            "sources_checked": [],
        }

        # 1. Semantic Scholar
        if self.verify_config.get("semantic_scholar", {}).get("enabled", True):
            ss_result = self._check_semantic_scholar(doi)
            result["semantic_scholar"] = ss_result
            result["sources_checked"].append("semantic_scholar")
            if ss_result.get("found"):
                result["verified"] = True

        # 2. Crossref
        if self.verify_config.get("crossref", {}).get("enabled", True):
            cr_result = self._check_crossref(doi)
            result["crossref"] = cr_result
            result["sources_checked"].append("crossref")
            if cr_result.get("found"):
                result["verified"] = True

        # 3. Arxiv (if arxiv ID)
        if self.verify_config.get("arxiv", {}).get("enabled", True) and "arxiv" in doi.lower():
            arxiv_result = self._check_arxiv(doi)
            result["arxiv"] = arxiv_result
            result["sources_checked"].append("arxiv")

        return result

    def _check_semantic_scholar(self, doi: str) -> Dict:
        """查询 Semantic Scholar"""
        cache_key = make_cache_key("ss", doi=doi)
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        base_url = self.verify_config.get("semantic_scholar", {}).get(
            "base_url", "https://api.semanticscholar.org/graph/v1"
        )
        api_key = self.verify_config.get("semantic_scholar", {}).get("api_key", "")

        try:
            headers = {}
            if api_key:
                headers["x-api-key"] = api_key

            resp = requests.get(
                f"{base_url}/paper/DOI:{doi}",
                headers=headers,
                params={"fields": "title,authors,year,citationCount,abstract,venue,url"},
                timeout=15,
            )

            if resp.status_code == 200:
                data = resp.json()
                result = {
                    "found": True,
                    "title": data.get("title", ""),
                    "authors": [a.get("name", "") for a in data.get("authors", [])],
                    "year": data.get("year"),
                    "citation_count": data.get("citationCount", 0),
                    "venue": data.get("venue", ""),
                    "url": data.get("url", ""),
                }
                self.cache.set(cache_key, result, "academic_data")
                return result
            elif resp.status_code == 404:
                return {"found": False, "message": "Paper not found in Semantic Scholar"}
            else:
                return {"found": False, "error": f"HTTP {resp.status_code}"}

        except Exception as e:
            return {"found": False, "error": str(e)}

    def _check_crossref(self, doi: str) -> Dict:
        """查询 Crossref"""
        cache_key = make_cache_key("crossref", doi=doi)
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        base_url = self.verify_config.get("crossref", {}).get(
            "base_url", "https://api.crossref.org"
        )
        mailto = self.verify_config.get("crossref", {}).get("mailto", "")

        try:
            params = {}
            if mailto:
                params["mailto"] = mailto

            resp = requests.get(
                f"{base_url}/works/{doi}",
                params=params,
                timeout=15,
            )

            if resp.status_code == 200:
                data = resp.json().get("message", {})
                result = {
                    "found": True,
                    "title": " ".join(data.get("title", [])),
                    "publisher": data.get("publisher", ""),
                    "type": data.get("type", ""),
                    "created": data.get("created", {}).get("date-time", ""),
                    "references_count": data.get("references-count", 0),
                    "is_referenced_by_count": data.get("is-referenced-by-count", 0),
                }
                self.cache.set(cache_key, result, "academic_data")
                return result
            elif resp.status_code == 404:
                return {"found": False, "message": "DOI not found in Crossref"}
            else:
                return {"found": False, "error": f"HTTP {resp.status_code}"}

        except Exception as e:
            return {"found": False, "error": str(e)}

    def _check_arxiv(self, arxiv_id: str) -> Dict:
        """查询 Arxiv"""
        # 清理 arXiv ID
        clean_id = arxiv_id.replace("arXiv:", "").strip()

        try:
            resp = requests.get(
                "http://export.arxiv.org/api/query",
                params={"id_list": clean_id},
                timeout=15,
            )

            if resp.status_code == 200:
                # 简单解析 Atom XML
                text = resp.text
                if "<entry>" in text:
                    import re
                    title = re.search(r"<title>(.*?)</title>", text, re.DOTALL)
                    summary = re.search(r"<summary>(.*?)</summary>", text, re.DOTALL)
                    return {
                        "found": True,
                        "title": title.group(1).strip() if title else "",
                        "abstract": summary.group(1).strip()[:200] if summary else "",
                    }
            return {"found": False}

        except Exception as e:
            return {"found": False, "error": str(e)}

    def verify_enterprise(self, company: str) -> Dict:
        """
        验证企业信息
        通过企查查/天眼查 API 校验
        """
        if not self.verify_config.get("enterprise", {}).get("enabled"):
            return {
                "verified": False,
                "message": "Enterprise verification not configured. "
                           "Set up tianyancha/qichacha API in settings.yaml",
            }

        api_key = self.verify_config.get("enterprise", {}).get("api_key", "")
        provider = self.verify_config.get("enterprise", {}).get("provider", "tianyancha")

        # 占位实现 - 需要实际 API
        return {
            "verified": False,
            "provider": provider,
            "company": company,
            "message": f"Please configure {provider} API key for enterprise verification",
        }

    def score_quality(
        self,
        text: str,
        title: str = "",
        is_whitelist: bool = False,
    ) -> QualityScore:
        """对文章进行质量评分"""
        weights = self.config.get("scoring", {}).get("weights")
        return score_article(
            text=text,
            title=title,
            is_whitelist=is_whitelist,
            weights=weights,
        )


def main():
    parser = argparse.ArgumentParser(description="文章验证与评分")
    parser.add_argument("--url", default="", help="文章 URL")
    parser.add_argument("--doi", default="", help="DOI 编号")
    parser.add_argument("--company", default="", help="公司名称")
    parser.add_argument("--text", default="", help="文章正文（或从 stdin 读取）")
    parser.add_argument("--title", default="", help="文章标题")
    parser.add_argument("--check", default="all",
                        choices=["all", "citation", "enterprise", "quality"],
                        help="检查类型")
    parser.add_argument("--output", "-o", default="", help="输出文件路径")

    args = parser.parse_args()

    # 如果没有提供文本，尝试从 stdin 读取
    text = args.text
    if not text and not sys.stdin.isatty():
        text = sys.stdin.read()

    verifier = ArticleVerifier()
    result = verifier.verify(
        url=args.url,
        doi=args.doi,
        company=args.company,
        text=text,
        title=args.title,
        check=args.check,
    )

    output = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"[OUTPUT] Verification result saved to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
批量处理模块

功能：
- 批量解析多篇文章
- 批量验证
- 去重
- 生成汇总报告

使用示例：
    python batch.py --input results.json --actions parse,verify,deduplicate
    python batch.py --input results.json --actions parse --mode recruitment --output report.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).parent))

from parse import ArticleParser
from verify import ArticleVerifier
from utils.dedup import dedup_articles, dedup_recruitment


def batch_process(
    articles: List[Dict],
    actions: List[str],
    mode: str = "full",
) -> Dict:
    """
    批量处理文章列表
    
    Args:
        articles: 文章列表（至少包含 url 字段）
        actions: 要执行的操作 ["parse", "verify", "deduplicate"]
        mode: 解析模式
    
    Returns:
        处理结果
    """
    parser = ArticleParser()
    verifier = ArticleVerifier()

    results = []
    stats = {
        "total_input": len(articles),
        "parsed": 0,
        "verified": 0,
        "deduplicated": 0,
        "errors": 0,
    }

    # 1. 去重（如果需要，先去重再处理）
    if "deduplicate" in actions:
        original_count = len(articles)
        articles = dedup_articles(articles)
        stats["deduplicated"] = original_count - len(articles)
        print(f"[DEDUP] Removed {stats['deduplicated']} duplicates")

    # 2. 解析 + 验证
    for i, article in enumerate(articles):
        url = article.get("url", "")
        if not url:
            continue

        print(f"[BATCH] Processing {i+1}/{len(articles)}: {article.get('title', url[:50])}")

        result = {"input": article}

        try:
            if "parse" in actions:
                parsed = parser.parse(url, mode=mode)
                result["parsed"] = parsed
                stats["parsed"] += 1

                if "verify" in actions:
                    # 从解析结果中提取信息进行验证
                    text = parsed.get("content", "")
                    title = parsed.get("title", "")
                    structured = parsed.get("structured", {})

                    verification = verifier.verify(
                        url=url,
                        text=text,
                        title=title,
                        check="quality",
                    )

                    # 如果有 DOI，额外验证学术引用
                    dois = structured.get("dois", [])
                    if dois:
                        for doi in dois[:3]:  # 最多验证 3 个 DOI
                            citation = verifier.verify_citation(doi)
                            verification.setdefault("citations", []).append(citation)

                    result["verification"] = verification
                    stats["verified"] += 1

        except Exception as e:
            result["error"] = str(e)
            stats["errors"] += 1
            print(f"[ERROR] Failed to process: {e}")

        results.append(result)

    # 3. 招聘信息去重（如果是招聘模式）
    if mode == "recruitment" and "deduplicate" in actions:
        all_jobs = []
        for r in results:
            parsed = r.get("parsed", {})
            structured = parsed.get("structured", {})
            if structured.get("type") == "recruitment":
                for job in structured.get("jobs", []):
                    all_jobs.append({
                        "job_title": job,
                        "company": parsed.get("author", "unknown"),
                        "source_url": r.get("input", {}).get("url", ""),
                    })

        deduped_jobs = dedup_recruitment(all_jobs)
        stats["unique_jobs"] = len(deduped_jobs)

    return {
        "stats": stats,
        "results": results,
    }


def main():
    argparser = argparse.ArgumentParser(description="批量处理公众号文章")
    argparser.add_argument("--input", "-i", required=True, help="输入 JSON 文件路径")
    argparser.add_argument("--actions", "-a", default="parse,verify,deduplicate",
                           help="要执行的操作，逗号分隔")
    argparser.add_argument("--mode", "-m", default="full",
                           choices=["full", "recruitment", "academic", "policy"],
                           help="解析模式")
    argparser.add_argument("--output", "-o", default="", help="输出文件路径")

    args = argparser.parse_args()

    # 读取输入
    with open(args.input, "r", encoding="utf-8") as f:
        articles = json.load(f)

    if not isinstance(articles, list):
        articles = [articles]

    actions = [a.strip() for a in args.actions.split(",")]

    # 执行批量处理
    result = batch_process(articles, actions, mode=args.mode)

    output = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"\n[OUTPUT] Report saved to {args.output}")
    else:
        print(output)

    # 打印统计
    stats = result["stats"]
    print(f"\n📊 Statistics:")
    print(f"   Total input: {stats['total_input']}")
    print(f"   Parsed: {stats['parsed']}")
    print(f"   Verified: {stats['verified']}")
    print(f"   Deduplicated: {stats['deduplicated']}")
    print(f"   Errors: {stats['errors']}")


if __name__ == "__main__":
    main()

import json
import os
from typing import Any, Dict, List

import requests


def fallback_process(items: List[Dict[str, Any]], categories: List[str]) -> List[Dict[str, Any]]:
    """Fallback classifier when GEMINI_API_KEY is not configured."""
    default_cat = categories[-1] if categories else "其他"
    keyword_map = [
        ("福利优惠", ["free credits", "free tokens", "free tier", "promo", "discount", "quota reset", "免费额度", "送token", "限时免费", "优惠"]),
        ("AI 前沿", ["ai", "llm", "gpt", "gemini", "claude", "openai", "deepmind", "agent", "model", "deepseek"]),
        ("学术科研", ["arxiv", "paper", "research", "benchmark", "nature", "science", "study", "论文"]),
        ("财经市场", ["market", "stock", "fed", "gdp", "earnings", "ipo", "crypto", "bitcoin", "semiconductor", "capex"]),
        ("科技产品", ["apple", "google", "microsoft", "github", "launch", "release", "app", "chip", "hardware"]),
        ("国际热点", ["summit", "policy", "government", "election", "eu", "un", "global", "trade"]),
    ]

    results = []
    for item in items:
        if item.get("title_zh") and item.get("summary_zh") and item.get("category"):
            results.append(item)
            continue

        blob = f"{item.get('original_title', '')} {item.get('original_text', '')}".lower()
        chosen = default_cat
        for cat_name, keywords in keyword_map:
            if cat_name in categories and any(k in blob for k in keywords):
                chosen = cat_name
                break

        enriched = dict(item)
        enriched["title_zh"] = item.get("original_title") or item.get("original_text", "")[:80]
        enriched["summary_zh"] = item.get("original_text", "")[:220]
        enriched["category"] = chosen
        enriched["importance"] = 3
        enriched["tags"] = [item.get("source_type", "news")]
        results.append(enriched)
    return results


def process_with_gemini(
    items: List[Dict[str, Any]],
    categories: List[str],
    model: str = "gemini-2.5-flash",
) -> List[Dict[str, Any]]:
    if not items:
        return []

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[INFO] GEMINI_API_KEY not set; using local keyword fallback.")
        return fallback_process(items, categories)

    # Separate already-processed demo items vs raw items
    ready = [x for x in items if x.get("title_zh") and x.get("summary_zh") and x.get("category")]
    raw_items = [x for x in items if x not in ready]
    if not raw_items:
        return ready

    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    processed: List[Dict[str, Any]] = list(ready)

    batch_size = 10
    for i in range(0, len(raw_items), batch_size):
        batch = raw_items[i : i + batch_size]
        payload_items = [
            {
                "id": it["id"],
                "author": it.get("author", ""),
                "title": it.get("original_title", ""),
                "text": it.get("original_text", ""),
            }
            for it in batch
        ]

        prompt = (
            "你是一位专业的科技与国际新闻编辑，负责帮用户筛选推特/RSS资讯，方便用户阅读并作为后续微信公众号写作素材。\n"
            f"请处理以下 JSON 数组中的资讯，严格输出一个 JSON 数组（不要输出任何额外说明或 Markdown 代码块）。\n"
            f"可选分类（category 必须严格等于以下之一）：{json.dumps(categories, ensure_ascii=False)}\n\n"
            "每条输出对象必须包含以下字段：\n"
            '- "id": 原样返回输入的 id\n'
            '- "keep": 布尔值，如果是纯广告、无意义水帖或极低价值内容则设为 false，否则为 true\n'
            '- "title_zh": 简洁有力的中文新闻标题（25字以内）\n'
            '- "summary_zh": 2~3句清晰、客观的中文核心摘要（提炼事实与影响，适合做公众号素材）\n'
            '- "category": 严格从可选分类中选一个最匹配的\n'
            '- "importance": 1到5的整数（5=重大突发/行业重磅，4=值得关注，3=常规资讯，1-2=次要）\n'
            '- "tags": 2到4个简短中文或英文关键词数组\n\n'
            f"输入数据：\n{json.dumps(payload_items, ensure_ascii=False)}"
        )

        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }

        try:
            resp = requests.post(
                endpoint,
                params={"key": api_key},
                json=body,
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()
            text_out = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed_list = json.loads(text_out)
            by_id = {entry["id"]: entry for entry in parsed_list if isinstance(entry, dict) and "id" in entry}

            for orig in batch:
                ai = by_id.get(orig["id"])
                if not ai:
                    processed.extend(fallback_process([orig], categories))
                    continue
                if ai.get("keep") is False:
                    continue

                cat = ai.get("category")
                if cat not in categories:
                    cat = categories[-1] if categories else "其他"

                enriched = dict(orig)
                enriched["title_zh"] = str(ai.get("title_zh") or orig.get("original_title", ""))[:120]
                enriched["summary_zh"] = str(ai.get("summary_zh") or orig.get("original_text", ""))[:400]
                enriched["category"] = cat
                try:
                    enriched["importance"] = max(1, min(5, int(ai.get("importance", 3))))
                except Exception:
                    enriched["importance"] = 3
                tags = ai.get("tags", [])
                enriched["tags"] = [str(t)[:20] for t in tags[:4]] if isinstance(tags, list) else []
                processed.append(enriched)
            print(f"[INFO] Gemini processed batch {i // batch_size + 1} ({len(batch)} items)")
        except Exception as exc:
            print(f"[WARN] Gemini API failed on batch {i // batch_size + 1}: {exc}. Falling back locally.")
            processed.extend(fallback_process(batch, categories))

    return processed

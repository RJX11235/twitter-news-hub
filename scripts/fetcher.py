import hashlib
import html
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List

import requests

try:
    import feedparser
except ImportError:
    feedparser = None

USER_AGENT = "Mozilla/5.0 (compatible; TwitterNewsHub/1.0; +https://github.com)"


def clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def make_id(url: str, title: str) -> str:
    key = (url or title).strip().lower()
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def parse_entry_time(entry: Any) -> datetime:
    for field in ("published", "updated", "created"):
        val = entry.get(field)
        if val:
            try:
                dt = parsedate_to_datetime(val)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
            except Exception:
                pass
            try:
                dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
            except Exception:
                pass
    for field in ("published_parsed", "updated_parsed"):
        st = entry.get(field)
        if st:
            try:
                return datetime(*st[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return datetime.now(timezone.utc)


def fetch_rss_feed(feed_cfg: Dict[str, Any], cutoff: datetime) -> List[Dict[str, Any]]:
    url = feed_cfg["url"]
    name = feed_cfg.get("name", url)
    source_type = feed_cfg.get("source_type", "rss")
    items: List[Dict[str, Any]] = []

    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
        resp.raise_for_status()
        if feedparser is not None:
            parsed_entries = feedparser.parse(resp.content).entries
        else:
            root = ET.fromstring(resp.content)
            parsed_entries = []
            for item_el in root.findall(".//item"):
                parsed_entries.append(
                    {
                        "title": item_el.findtext("title") or "",
                        "link": item_el.findtext("link") or "",
                        "summary": item_el.findtext("description") or "",
                        "published": item_el.findtext("pubDate") or "",
                        "author": item_el.findtext("author") or "",
                    }
                )
    except Exception as exc:
        print(f"[WARN] Failed to fetch RSS '{name}' ({url}): {exc}")
        return items

    for entry in parsed_entries:
        published_dt = parse_entry_time(entry)
        if published_dt < cutoff:
            continue

        link = entry.get("link", "").strip()
        raw_title = clean_html(entry.get("title", ""))
        raw_summary = clean_html(entry.get("summary", "") or entry.get("description", ""))
        if not raw_title and not raw_summary:
            continue

        author = clean_html(entry.get("author", "")) or name
        items.append(
            {
                "id": make_id(link, raw_title or raw_summary[:80]),
                "source_name": name,
                "source_type": source_type,
                "author": author,
                "original_title": raw_title[:240],
                "original_text": (raw_summary or raw_title)[:1200],
                "url": link,
                "published_at": published_dt.isoformat(),
            }
        )
    print(f"[INFO] Fetched {len(items)} recent items from RSS '{name}'")
    return items


def fetch_twitter_api(api_cfg: Dict[str, Any], cutoff: datetime) -> List[Dict[str, Any]]:
    api_key = os.getenv("TWITTER_API_KEY", "").strip()
    if not api_key:
        print("[WARN] twitter_api is enabled in config.json, but TWITTER_API_KEY is not set.")
        return []

    base_url = api_cfg.get("base_url", "https://api.twitterapi.io/twitter/user/last_tweets")
    usernames = api_cfg.get("usernames", [])
    items: List[Dict[str, Any]] = []

    for username in usernames:
        try:
            resp = requests.get(
                base_url,
                params={"userName": username},
                headers={"X-API-Key": api_key, "User-Agent": USER_AGENT},
                timeout=20,
            )
            resp.raise_for_status()
            data = resp.json()
            tweets = data.get("tweets") or data.get("data", {}).get("tweets") or []
        except Exception as exc:
            print(f"[WARN] Failed to fetch tweets for @{username}: {exc}")
            continue

        for tw in tweets:
            text = clean_html(tw.get("text", ""))
            if not text:
                continue
            tweet_id = str(tw.get("id", ""))
            link = tw.get("url") or (f"https://x.com/{username}/status/{tweet_id}" if tweet_id else f"https://x.com/{username}")

            created_str = tw.get("createdAt", "")
            try:
                published_dt = parsedate_to_datetime(created_str).astimezone(timezone.utc)
            except Exception:
                published_dt = datetime.now(timezone.utc)

            if published_dt < cutoff:
                continue

            items.append(
                {
                    "id": make_id(link, text[:80]),
                    "source_name": f"X @{username}",
                    "source_type": "twitter_api",
                    "author": f"@{username}",
                    "original_title": text[:140],
                    "original_text": text[:1200],
                    "url": link,
                    "published_at": published_dt.isoformat(),
                }
            )
        print(f"[INFO] Processed @{username} via Twitter API")
    return items


def fetch_all_sources(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    window_hours = int(config.get("fetch_window_hours", 48))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)

    sources = config.get("sources", {})
    collected: List[Dict[str, Any]] = []

    for feed_cfg in sources.get("rss_feeds", []):
        if feed_cfg.get("enabled", False):
            collected.extend(fetch_rss_feed(feed_cfg, cutoff))

    api_cfg = sources.get("twitter_api", {})
    if api_cfg.get("enabled", False):
        collected.extend(fetch_twitter_api(api_cfg, cutoff))

    # Deduplicate by id
    seen = set()
    unique_items = []
    for item in collected:
        if item["id"] not in seen:
            seen.add(item["id"])
            unique_items.append(item)
    return unique_items


def get_demo_items() -> List[Dict[str, Any]]:
    now = datetime.now(timezone.utc)
    samples = [
        {
            "id": "demo-ai-001",
            "source_name": "X @OpenAI",
            "source_type": "twitter_rss",
            "author": "@OpenAI",
            "original_title": "Introducing next-generation reasoning tools for developers",
            "original_text": "We are rolling out faster reasoning models with lower latency and improved tool-use reliability across API and developer workflows.",
            "url": "https://x.com/OpenAI",
            "published_at": (now - timedelta(hours=1)).isoformat(),
            "title_zh": "OpenAI 推出新一代开发者推理工具，延迟进一步降低",
            "summary_zh": "OpenAI 宣布面向 API 和开发者工作流上线更快的推理模型版本，重点提升了复杂工具调用的稳定性与响应速度，适合自动化 Agent 场景。",
            "category": "AI 前沿",
            "importance": 5,
            "tags": ["OpenAI", "推理模型", "Agent"],
        },
        {
            "id": "demo-tech-002",
            "source_name": "X @GoogleDeepMind",
            "source_type": "twitter_rss",
            "author": "@GoogleDeepMind",
            "original_title": "Gemini Flash updates for high-throughput multimodal processing",
            "original_text": "New efficiency improvements enable developers to process long documents, audio, and video streams at a fraction of previous latency.",
            "url": "https://x.com/GoogleDeepMind",
            "published_at": (now - timedelta(hours=2)).isoformat(),
            "title_zh": "Google DeepMind 更新 Gemini Flash，大幅提升多模态吞吐效率",
            "summary_zh": "新版 Gemini Flash 针对长文档、音频和视频流处理进行了底层优化，在显著降低推理延迟的同时保持高性价比，适用于实时信息聚合与摘要任务。",
            "category": "AI 前沿",
            "importance": 5,
            "tags": ["Gemini", "多模态", "DeepMind"],
        },
        {
            "id": "demo-prod-003",
            "source_name": "X @github",
            "source_type": "twitter_rss",
            "author": "@github",
            "original_title": "GitHub Actions adds faster ARM runners for open-source workflows",
            "original_text": "Public repositories can now run scheduled CI and automation tasks on upgraded ARM runners with improved startup speeds.",
            "url": "https://x.com/github",
            "published_at": (now - timedelta(hours=4)).isoformat(),
            "title_zh": "GitHub Actions 为开源项目升级 ARM 运行器，启动速度更快",
            "summary_zh": "GitHub 宣布公开仓库的自动化工作流可使用新一代 ARM 运行器，定时任务与 CI 构建的冷启动耗时明显缩短。",
            "category": "科技产品",
            "importance": 4,
            "tags": ["GitHub", "开发工具", "自动化"],
        },
        {
            "id": "demo-fin-004",
            "source_name": "X @WSJmarkets",
            "source_type": "twitter_rss",
            "author": "@WSJmarkets",
            "original_title": "Semiconductor index rallies as cloud AI capex guidance rises",
            "original_text": "Major hyperscalers signaled higher capital expenditure for data center infrastructure heading into next year, lifting chipmakers.",
            "url": "https://x.com/WSJmarkets",
            "published_at": (now - timedelta(hours=6)).isoformat(),
            "title_zh": "云厂商上调 AI 算力资本开支指引，半导体板块走强",
            "summary_zh": "多家头部云服务商释放明年继续加码数据中心与 AI 基础设施投入的信号，带动芯片产业链与半导体指数集体上涨。",
            "category": "财经市场",
            "importance": 4,
            "tags": ["半导体", "AI算力", "美股"],
        },
        {
            "id": "demo-sci-005",
            "source_name": "X @arxiv_cs_ai",
            "source_type": "twitter_rss",
            "author": "@arxiv_cs_ai",
            "original_title": "Multi-Agent Coordination Benchmarks for Long-Horizon Research Tasks",
            "original_text": "A new benchmark evaluates how collaborative LLM agents divide literature review, hypothesis testing, and code verification.",
            "url": "https://arxiv.org",
            "published_at": (now - timedelta(hours=8)).isoformat(),
            "title_zh": "新基准发布：评测多 Agent 在长周期科研任务中的协同表现",
            "summary_zh": "最新论文提出面向长周期科研场景的多智能体协同评测基准，系统评估大语言模型在文献综述、假设验证与代码核验中的分工效率。",
            "category": "学术科研",
            "importance": 4,
            "tags": ["多Agent", "论文", "科研基准"],
        },
        {
            "id": "demo-world-006",
            "source_name": "X @Reuters",
            "source_type": "twitter_rss",
            "author": "@Reuters",
            "original_title": "Global AI governance summit outlines new cross-border safety standards",
            "original_text": "Delegates from over 30 countries agreed on voluntary transparency benchmarks for frontier AI model evaluations.",
            "url": "https://x.com/Reuters",
            "published_at": (now - timedelta(hours=10)).isoformat(),
            "title_zh": "全球 AI 治理峰会公布跨境安全评估透明标准",
            "summary_zh": "来自 30 多个国家的代表就前沿 AI 模型的自愿性安全评测与透明度框架达成共识，推动跨国监管协调。",
            "category": "国际热点",
            "importance": 3,
            "tags": ["AI治理", "国际政策"],
        },
    ]
    return samples

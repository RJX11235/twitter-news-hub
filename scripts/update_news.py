import argparse
import html
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from fetcher import fetch_all_sources, get_demo_items  # noqa: E402
from gemini_processor import process_with_gemini  # noqa: E402
from notify_email import send_email_digest  # noqa: E402

CONFIG_PATH = ROOT_DIR / "config.json"
DATA_PATH = ROOT_DIR / "docs" / "data" / "news.json"
RSS_PATH = ROOT_DIR / "docs" / "rss.xml"


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def load_config() -> Dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def load_existing_news() -> List[Dict[str, Any]]:
    if not DATA_PATH.exists():
        return []
    try:
        payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        return payload.get("items", [])
    except Exception:
        return []


def generate_rss(items: List[Dict[str, Any]], config: Dict[str, Any]) -> str:
    site_title = html.escape(config.get("site_title", "我的推特新闻情报站"))
    site_desc = html.escape(config.get("site_description", ""))
    site_url = html.escape(config.get("site_url", "https://example.com"))
    now_rfc = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")

    entries = []
    for it in items[:50]:
        title = html.escape(f"[{it.get('category', '其他')}] {it.get('title_zh', '')}")
        link = html.escape(it.get("url", site_url))
        desc = html.escape(it.get("summary_zh", ""))
        guid = html.escape(it.get("id", link))
        try:
            dt = datetime.fromisoformat(it["published_at"].replace("Z", "+00:00"))
            pub_date = dt.astimezone(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            pub_date = now_rfc

        entries.append(
            f"""    <item>
      <title>{title}</title>
      <link>{link}</link>
      <guid isPermaLink="false">{guid}</guid>
      <pubDate>{pub_date}</pubDate>
      <description>{desc}</description>
    </item>"""
        )

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{site_title}</title>
    <link>{site_url}</link>
    <description>{site_desc}</description>
    <lastBuildDate>{now_rfc}</lastBuildDate>
{chr(10).join(entries)}
  </channel>
</rss>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch, classify, and publish Twitter/RSS news.")
    parser.add_argument("--demo", action="store_true", help="Populate demo categorized news items.")
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")
    config = load_config()
    categories = config.get("categories", ["AI 前沿", "科技产品", "财经市场", "国际热点", "学术科研", "其他"])
    max_items = int(config.get("max_items_stored", 300))

    existing_items = load_existing_news()
    existing_ids = {it["id"] for it in existing_items}

    if args.demo:
        fetched = get_demo_items()
        print(f"[INFO] Loaded {len(fetched)} demo items.")
    else:
        fetched = fetch_all_sources(config)

    new_raw = [it for it in fetched if it["id"] not in existing_ids]
    max_per_run = int(config.get("gemini", {}).get("max_items_per_run", 25))
    new_raw = new_raw[:max_per_run]

    if new_raw:
        model = config.get("gemini", {}).get("model", "gemini-2.5-flash")
        processed_new = process_with_gemini(new_raw, categories, model=model)
    else:
        processed_new = []
        print("[INFO] No new items found since last run.")

    merged = processed_new + existing_items
    merged.sort(key=lambda x: x.get("published_at", ""), reverse=True)
    merged = merged[:max_items]

    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_payload = {
        "site_title": config.get("site_title", "我的推特新闻情报站"),
        "site_description": config.get("site_description", ""),
        "categories": categories,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_items": len(merged),
        "items": merged,
    }
    DATA_PATH.write_text(json.dumps(output_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    RSS_PATH.write_text(generate_rss(merged, config), encoding="utf-8")

    print(f"[SUCCESS] Saved {len(merged)} items to {DATA_PATH} (+{len(processed_new)} new) and updated {RSS_PATH}")

    if processed_new and not args.demo:
        send_email_digest(processed_new, config)


if __name__ == "__main__":
    main()

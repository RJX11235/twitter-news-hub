import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from fetcher import fetch_all_sources  # noqa: E402
from notify_email import send_email_digest  # noqa: E402
from update_news import (  # noqa: E402
    DATA_PATH,
    RSS_PATH,
    generate_rss,
    load_config,
    load_dotenv,
    load_existing_news,
)

TMP_DIR = ROOT_DIR / "tmp"
PENDING_PATH = TMP_DIR / "pending_news.json"


def cmd_export(limit: int) -> None:
    load_dotenv(ROOT_DIR / ".env")
    config = load_config()
    existing = load_existing_news()
    existing_ids = {it["id"] for it in existing}

    fetched = fetch_all_sources(config)
    unseen = [it for it in fetched if it["id"] not in existing_ids]
    unseen.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    # Round-robin across sources so high-volume feeds (e.g. arXiv) don't crowd out other platforms
    by_source: Dict[str, List[Dict[str, Any]]] = {}
    for it in unseen:
        by_source.setdefault(it.get("source_name", "other"), []).append(it)

    pending: List[Dict[str, Any]] = []
    source_keys = list(by_source.keys())
    while len(pending) < limit and source_keys:
        next_keys = []
        for key in source_keys:
            if len(pending) >= limit:
                break
            bucket = by_source[key]
            if bucket:
                pending.append(bucket.pop(0))
                if bucket:
                    next_keys.append(key)
        source_keys = next_keys

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "categories": config.get("categories", []),
        "count": len(pending),
        "items": pending,
    }
    PENDING_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[EXPORT] Wrote {len(pending)} new raw items to {PENDING_PATH}")


def cmd_import(input_file: str, clear_demo: bool = False) -> None:
    load_dotenv(ROOT_DIR / ".env")
    config = load_config()
    categories = config.get("categories", ["AI 前沿", "科技产品", "财经市场", "国际热点", "学术科研", "其他"])
    default_cat = categories[-1] if categories else "其他"
    max_items = int(config.get("max_items_stored", 300))

    in_path = Path(input_file)
    if not in_path.is_absolute():
        in_path = ROOT_DIR / in_path
    if not in_path.exists():
        raise FileNotFoundError(f"Processed JSON file not found: {in_path}")

    raw_data = json.loads(in_path.read_text(encoding="utf-8"))
    incoming: List[Dict[str, Any]] = raw_data.get("items", raw_data) if isinstance(raw_data, dict) else raw_data

    # Also load pending_news.json if present so Agent only needs to supply id + translated fields
    pending_by_id: Dict[str, Dict[str, Any]] = {}
    if PENDING_PATH.exists():
        try:
            pending_payload = json.loads(PENDING_PATH.read_text(encoding="utf-8"))
            for it in pending_payload.get("items", []):
                pending_by_id[it["id"]] = it
        except Exception:
            pass

    existing = load_existing_news()
    if clear_demo:
        existing = [it for it in existing if not str(it.get("id", "")).startswith("demo-")]
    existing_ids = {it["id"] for it in existing}

    validated_new: List[Dict[str, Any]] = []
    for entry in incoming:
        if not isinstance(entry, dict):
            continue
        if entry.get("keep") is False:
            continue

        item_id = str(entry.get("id", "")).strip()
        base = dict(pending_by_id.get(item_id, {}))
        merged_item = {**base, **entry}

        if not merged_item.get("id") or not merged_item.get("title_zh"):
            continue
        if merged_item["id"] in existing_ids:
            continue

        cat = merged_item.get("category", default_cat)
        if cat not in categories:
            cat = default_cat
        merged_item["category"] = cat

        try:
            merged_item["importance"] = max(1, min(5, int(merged_item.get("importance", 3))))
        except Exception:
            merged_item["importance"] = 3

        tags = merged_item.get("tags", [])
        merged_item["tags"] = [str(t)[:24] for t in tags[:4]] if isinstance(tags, list) else []
        merged_item["pinned"] = bool(merged_item.get("pinned", False)) or (cat == "福利优惠")
        merged_item.setdefault("published_at", datetime.now(timezone.utc).isoformat())
        merged_item.setdefault("source_name", merged_item.get("author", "Web"))
        merged_item.setdefault("author", merged_item.get("source_name", "Web"))
        merged_item.setdefault("url", config.get("site_url", ""))
        merged_item.pop("keep", None)

        validated_new.append(merged_item)
        existing_ids.add(merged_item["id"])

    merged = validated_new + existing
    merged.sort(key=lambda x: x.get("published_at", ""), reverse=True)
    merged = merged[:max_items]

    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_payload = {
        "site_title": config.get("site_title", "我的全网新闻情报站"),
        "site_description": config.get("site_description", ""),
        "categories": categories,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_items": len(merged),
        "items": merged,
    }
    DATA_PATH.write_text(json.dumps(output_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    RSS_PATH.write_text(generate_rss(merged, config), encoding="utf-8")

    print(f"[IMPORT] Added {len(validated_new)} items. Total stored: {len(merged)}. Updated {DATA_PATH} and {RSS_PATH}")

    if validated_new:
        send_email_digest(validated_new, config)


def main() -> None:
    parser = argparse.ArgumentParser(description="Bridge CLI for Antigravity / Codex / WorkBuddy agents.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export", help="Fetch raw news and export unseen items to tmp/pending_news.json")
    p_exp.add_argument("--limit", type=int, default=20, help="Max new items to export")

    p_imp = sub.add_parser("import", help="Merge agent-processed JSON into docs/data/news.json and docs/rss.xml")
    p_imp.add_argument("input_file", help="Path to processed JSON file")
    p_imp.add_argument("--clear-demo", action="store_true", help="Remove demo-* placeholder items")

    args = parser.parse_args()
    if args.command == "export":
        cmd_export(args.limit)
    elif args.command == "import":
        cmd_import(args.input_file, clear_demo=args.clear_demo)


if __name__ == "__main__":
    main()

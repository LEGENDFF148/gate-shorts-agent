"""Weekly YouTube Analytics feedback loop (uses yt-analytics.readonly scope).

Reads the last 14 days of Shorts performance, matches video IDs against
data/history.json, scores each GATE CSE subject, updates data/weights.json
so src/generator.py automatically posts more of what performs best, and
texts a concise weekly growth report to Telegram.
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
sys.path.insert(0, str(ROOT))

from src.notifier import send_telegram


def _load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    load_dotenv(ROOT / ".env")
    client_id = os.getenv("YT_CLIENT_ID", "").strip()
    client_secret = os.getenv("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YT_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        print("[Analytics] Missing YouTube OAuth secrets — skipping.")
        return 0

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
    )
    yt_analytics = build("youtubeAnalytics", "v2", credentials=creds)

    end_date = datetime.now(timezone.utc).date()
    start_date = end_date - timedelta(days=14)

    resp = (
        yt_analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=start_date.isoformat(),
            endDate=end_date.isoformat(),
            metrics="views,likes,comments,shares,estimatedMinutesWatched",
            dimensions="video",
            sort="-views",
            maxResults=50,
        )
        .execute()
    )

    rows = resp.get("rows", [])
    if not rows:
        send_telegram("📊 Weekly GATE Shorts Analytics: No video data yet for the last 14 days.")
        return 0

    history = _load_json(DATA_DIR / "history.json", {"posted": []})
    vid_meta: dict[str, dict] = {}
    for item in history.get("posted", []):
        yt_url = item.get("yt_url") or ""
        if "/shorts/" in yt_url:
            vid_id = yt_url.rstrip("/").split("/")[-1]
            vid_meta[vid_id] = item

    subj_scores: dict[str, list[float]] = defaultdict(list)
    total_views = 0
    total_likes = 0
    top_title = "N/A"
    top_views = 0

    for row in rows:
        vid_id, views, likes, comments, shares, mins = row
        total_views += int(views)
        total_likes += int(likes)
        score = float(views) + float(likes) * 8.0 + float(comments) * 15.0 + float(shares) * 20.0
        meta = vid_meta.get(vid_id)
        if meta and meta.get("subject"):
            subj_scores[meta["subject"]].append(score)
        if int(views) > top_views:
            top_views = int(views)
            top_title = meta.get("title", vid_id) if meta else vid_id

    multipliers: dict[str, float] = {}
    if subj_scores:
        avgs = {s: sum(v) / len(v) for s, v in subj_scores.items()}
        overall = max(1.0, sum(avgs.values()) / len(avgs))
        for s, a in avgs.items():
            multipliers[s] = round(max(0.6, min(2.4, a / overall)), 2)

    weights = {
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "window_days": 14,
        "total_views": total_views,
        "total_likes": total_likes,
        "subject_multipliers": multipliers,
    }
    _save_json(DATA_DIR / "weights.json", weights)

    top_subjs = sorted(multipliers.items(), key=lambda kv: -kv[1])[:3]
    top_str = "\n".join(f"• {s}: {m}x weight" for s, m in top_subjs) or "• Gathering more data..."

    send_telegram(
        "📊 Weekly GATE Shorts Report (Last 14 Days)\n"
        f"Views: {total_views:,} | Likes: {total_likes:,}\n"
        f"Top Short: {top_title} ({top_views:,} views)\n\n"
        f"Auto-boosted Subjects:\n{top_str}"
    )
    print("[Analytics] Updated data/weights.json and notified Telegram.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Main orchestrator for GATE CSE Shorts & Reels Auto-Agent."""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.generator import generate_content, record_history
from src.notifier import send_telegram
from src.renderer import render_video
from src.tts import synthesize_scenes
from src.uploader_ig import upload_to_instagram
from src.uploader_yt import upload_to_youtube


def main() -> int:
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="GATE CSE Shorts & Reels automated agent")
    parser.add_argument("--slot", choices=["morning", "afternoon", "evening"], default="morning")
    parser.add_argument("--dry-run", action="store_true", help="Render video locally without uploading")
    parser.add_argument("--demo", action="store_true", help="Use built-in demo script (no Gemini key needed)")
    args = parser.parse_args()

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    work_dir = ROOT / "output" / f"{ts}_{args.slot}"
    work_dir.mkdir(parents=True, exist_ok=True)
    video_path = work_dir / "reel.mp4"

    try:
        print(f"[1/4] Generating {args.slot} script ({'demo' if args.demo else 'Gemini 2-pass'})...")
        plan = generate_content(args.slot, demo=args.demo)
        (work_dir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"      Title: {plan['title']}")

        print("[2/4] Synthesizing Hinglish voiceover + word timings (edge-tts)...")
        tts_data = synthesize_scenes(plan["scenes"], work_dir)
        print(f"      Duration: {tts_data['duration']:.1f}s")

        print("[3/4] Rendering 1080x1920 vertical video with avatar & motion graphics...")
        render_video(plan, tts_data, video_path)
        print(f"      Saved: {video_path}")

        if args.dry_run:
            print("[4/4] Dry-run complete. Skipping upload and history update.")
            return 0

        # Auto-include CC-BY 4.0 attribution if Kevin MacLeod music is bundled
        music_dir = ROOT / "assets" / "music"
        if music_dir.exists() and any("kevinmacleod" in p.name.lower() for p in music_dir.glob("*.mp3")):
            credit = "\n\nMusic: Kevin MacLeod (incompetech.com) — Licensed under CC BY 4.0."
            if "incompetech.com" not in plan.get("caption", ""):
                plan["caption"] = (plan.get("caption", "") + credit)[:2100]

        print("[4/4] Publishing to YouTube Shorts & Instagram Reels...")
        yt_url = None
        ig_url = None
        errors = []

        try:
            yt_url = upload_to_youtube(
                video_path,
                plan["title"],
                plan["caption"],
                plan["tags"],
                first_comment=plan.get("pinned_comment"),
            )
        except Exception as exc:
            errors.append(f"YouTube: {exc}")
            print(f"[YT ERROR] {exc}")

        try:
            ig_url = upload_to_instagram(video_path, plan["caption"])
        except Exception as exc:
            errors.append(f"Instagram: {exc}")
            print(f"[IG ERROR] {exc}")

        if yt_url or ig_url:
            record_history(plan, yt_url=yt_url, ig_url=ig_url)

        summary_lines = [
            f"GATE CSE Agent ({args.slot.title()} Slot) ✅" if not errors else f"GATE CSE Agent ({args.slot.title()} Slot) ⚠️",
            f"Title: {plan['title']}",
            f"Subject: {plan['subject']} ({plan['mode']})",
            f"YouTube: {yt_url or 'Skipped/Failed'}",
            f"Instagram: {ig_url or 'Skipped/Failed'}",
        ]
        if errors:
            summary_lines.append("Errors:\n" + "\n".join(errors))
        send_telegram("\n".join(summary_lines))
        return 0 if not errors else 1

    except Exception as exc:
        tb = traceback.format_exc()[-1200:]
        print(tb)
        send_telegram(f"GATE CSE Agent FAILED ({args.slot}) ❌\n{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

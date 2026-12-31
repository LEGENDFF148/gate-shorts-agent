"""Telegram bot notifier for instant mobile updates on success or failure."""
from __future__ import annotations

import os
import requests


def send_telegram(message: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not (token and chat_id):
        print(f"[Telegram] Skipped (missing token/chat_id). Message:\n{message}")
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": False,
            },
            timeout=15,
        )
        if not resp.ok:
            print(f"[Telegram] Failed ({resp.status_code}): {resp.text}")
    except Exception as exc:
        print(f"[Telegram] Error sending alert: {exc}")

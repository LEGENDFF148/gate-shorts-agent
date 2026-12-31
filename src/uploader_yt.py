"""YouTube Shorts uploader + optional first-comment poster using YouTube Data API v3."""
from __future__ import annotations

import os
from pathlib import Path


def _build_youtube():
    client_id = os.getenv("YT_CLIENT_ID", "").strip()
    client_secret = os.getenv("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YT_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        return None

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
    )
    return build("youtube", "v3", credentials=creds)


def post_first_comment(video_id: str, text: str) -> None:
    """Best-effort follow-up comment with formula + bonus question."""
    text = (text or "").strip()
    if not text:
        return
    try:
        youtube = _build_youtube()
        if youtube is None:
            return
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {"snippet": {"textOriginal": text[:900]}},
                }
            },
        ).execute()
        print(f"[YT] Posted first comment on {video_id}")
    except Exception as exc:
        # Soft-fail if OAuth token doesn't have youtube.force-ssl scope
        print(f"[YT] Skipping first comment (optional): {exc}")


def upload_to_youtube(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    first_comment: str | None = None,
) -> str | None:
    youtube = _build_youtube()
    if youtube is None:
        print("[YT] Skipping upload (missing YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN).")
        return None

    from googleapiclient.http import MediaFileUpload

    if "#shorts" not in title.lower() and len(title) <= 90:
        title = f"{title} #Shorts"

    privacy = os.getenv("YT_PRIVACY_STATUS", "public").strip() or "public"
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": "27",  # Education
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()

    video_id = response["id"]
    url = f"https://www.youtube.com/shorts/{video_id}"
    print(f"[YT] Uploaded: {url}")

    if first_comment:
        post_first_comment(video_id, first_comment)

    return url

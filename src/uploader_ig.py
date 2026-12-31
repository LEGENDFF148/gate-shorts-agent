"""Instagram Reels uploader using Meta Graph API + temporary GitHub Release hosting."""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _upload_temp_release(video_path: Path, repo: str, gh_token: str) -> tuple[int, str]:
    """Create a temporary GitHub release asset to give Meta a public HTTPS video URL."""
    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
    }
    tag = f"tmp-reel-{int(datetime.now(timezone.utc).timestamp())}"
    rel_resp = requests.post(
        f"https://api.github.com/repos/{repo}/releases",
        headers=headers,
        json={"tag_name": tag, "name": tag, "draft": False, "prerelease": True},
        timeout=30,
    )
    rel_resp.raise_for_status()
    rel_data = rel_resp.json()
    release_id = rel_data["id"]
    upload_url = rel_data["upload_url"].split("{")[0]

    with open(video_path, "rb") as f:
        asset_resp = requests.post(
            f"{upload_url}?name={video_path.name}",
            headers={
                "Authorization": f"Bearer {gh_token}",
                "Content-Type": "video/mp4",
            },
            data=f,
            timeout=120,
        )
    asset_resp.raise_for_status()
    public_url = asset_resp.json()["browser_download_url"]
    return release_id, public_url


def _delete_temp_release(release_id: int, repo: str, gh_token: str) -> None:
    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
    }
    try:
        requests.delete(
            f"https://api.github.com/repos/{repo}/releases/{release_id}",
            headers=headers,
            timeout=20,
        )
    except Exception as exc:
        print(f"[IG] Warning: could not delete temp release {release_id}: {exc}")


def upload_to_instagram(video_path: Path, caption: str) -> str | None:
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    ig_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()

    if not (ig_user_id and ig_token):
        print("[IG] Skipping upload (missing IG_USER_ID / IG_ACCESS_TOKEN).")
        return None
    if not (repo and gh_token):
        print("[IG] Skipping upload (missing GITHUB_REPOSITORY / GITHUB_TOKEN for temp video hosting).")
        return None

    release_id = None
    try:
        release_id, video_url = _upload_temp_release(video_path, repo, gh_token)
        print(f"[IG] Staged video URL: {video_url}")

        # 1. Create Reel container
        create_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption[:2100],
                "share_to_feed": "true",
                "access_token": ig_token,
            },
            timeout=30,
        )
        create_resp.raise_for_status()
        creation_id = create_resp.json()["id"]

        # 2. Poll processing status
        for _ in range(30):
            time.sleep(5)
            st_resp = requests.get(
                f"{GRAPH_BASE}/{creation_id}",
                params={"fields": "status_code,status", "access_token": ig_token},
                timeout=20,
            )
            st_resp.raise_for_status()
            code = st_resp.json().get("status_code")
            if code == "FINISHED":
                break
            if code == "ERROR":
                raise RuntimeError(f"IG processing error: {st_resp.json()}")
        else:
            raise TimeoutError("Timed out waiting for Instagram Reel processing.")

        # 3. Publish Reel
        pub_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": ig_token},
            timeout=30,
        )
        pub_resp.raise_for_status()
        media_id = pub_resp.json()["id"]

        # Fetch permalink
        perm_resp = requests.get(
            f"{GRAPH_BASE}/{media_id}",
            params={"fields": "permalink", "access_token": ig_token},
            timeout=20,
        )
        url = perm_resp.json().get("permalink", f"https://www.instagram.com/reel/{media_id}/")
        print(f"[IG] Published: {url}")
        return url
    finally:
        if release_id is not None:
            _delete_temp_release(release_id, repo, gh_token)

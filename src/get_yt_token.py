"""One-time helper to generate YT_REFRESH_TOKEN for YouTube Data API v3.

Usage:
  1. Download OAuth2 Desktop client JSON from Google Cloud Console as client_secret.json
     in the project root.
  2. Run: python src/get_yt_token.py
  3. Copy the printed YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN into .env
     and GitHub Actions Secrets.
"""
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parent.parent
SECRET = ROOT / "client_secret.json"

if not SECRET.exists():
    raise FileNotFoundError(f"Place your Google OAuth Desktop JSON at {SECRET}")

flow = InstalledAppFlow.from_client_secrets_file(
    str(SECRET),
    scopes=[
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.readonly",
        "https://www.googleapis.com/auth/yt-analytics.readonly",
    ],
)
creds = flow.run_local_server(port=0)

print("\n=== Copy these into .env and GitHub Secrets ===")
print(f"YT_CLIENT_ID={creds.client_id}")
print(f"YT_CLIENT_SECRET={creds.client_secret}")
print(f"YT_REFRESH_TOKEN={creds.refresh_token}")

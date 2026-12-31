# GATE CSE Shorts & Reels Auto-Agent (AIR 63 Edition)

**\$0/month, zero-GPU, 100% automated pipeline** that turns **ONE photo of you** into 6 flashy themed expression stickers, generates verified Hinglish scripts, renders high-energy vertical Shorts/Reels (no static lip sync — your photos pop in & out dynamically with cuts, flashes, particles, and karaoke captions!), and auto-posts 2x/day via GitHub Actions:
- **8:00 AM IST** → Solved PYQ Walkthrough / Concept & Formula Card
- **7:00 PM IST** → Common Exam Trap / AIR 63 Strategy Tip
- **Telegram alert** sent to your phone after every run (with live links or errors).

---

## Step 1: Drop Your 1 Photo

1. Pick one clear, well-lit photo of yourself.
2. Save it inside `assets/` as **`me.jpg`** (or `me.png`, `me.jpeg`, `me.webp`).
3. That's it! When the agent runs (locally or on GitHub Actions), `src/generate_avatar_pack.py` automatically creates 6 neon-rimmed expression portraits in `assets/avatar/` (`smug`, `thinking`, `pointing`, `warning`, `talking`, `neutral`):
   - If `GEMINI_API_KEY` is set and supports image editing (`gemini-2.5-flash-image`), Gemini edits your photo into matching expressions & rim lighting.
   - If Gemini image editing isn't available on your free quota or you run `--demo` without a key, it automatically falls back to stylized neon-rimmed sticker cutouts created directly from your real photo so nothing ever breaks.

*(Optional: drop one royalty-free lo-fi `.mp3` inside `assets/music/` — it mixes softly at 9% volume under the voiceover.)*

---

## Step 2: Quick Local Preview (Optional, 1 Command)

Open PowerShell in `C:\Users\khan\Desktop\gate-shorts-agent`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# (Optional: add GEMINI_API_KEY inside .env to get AI-edited expressions + live scripts)
python src/generate_avatar_pack.py --force
python src/main.py --slot morning --dry-run --demo
```

Open the rendered MP4 in `output\<timestamp>_morning\reel.mp4`!

---

## Step 3: Set Up Your Free Endpoints (One-Time)

### 1. Gemini API Key (`GEMINI_API_KEY`)
1. Go to [Google AI Studio](https://aistudio.google.com/apikey).
2. Click **Create API key** and copy it.
   - Used for: 2-pass Hinglish script + accuracy check (`gemini-2.5-flash`) and 6 themed expression edits (`gemini-2.5-flash-image`).

### 2. Telegram Bot Alerts (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`)
1. Open Telegram → message **`@BotFather`** → send `/newbot` → follow prompts → copy the **Bot Token**.
2. Open a chat with your new bot and send `"hi"`.
3. Open this URL in your browser (replace `<YOUR_TOKEN>`):
   ```
   https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates
   ```
4. Copy the number inside `"chat":{"id": 123456789}` as `TELEGRAM_CHAT_ID`.

### 3. YouTube Shorts (`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`)
1. Go to [Google Cloud Console](https://console.cloud.google.com/) → create a project → **APIs & Services → Library** → enable **YouTube Data API v3**.
2. Go to **OAuth consent screen** → choose **External** → fill app name/email → under **Test users**, add your own YouTube Gmail address.
3. Go to **Credentials → Create Credentials → OAuth client ID** → Application type: **Desktop app** → click **Download JSON**.
4. Save that downloaded file as `client_secret.json` in `C:\Users\khan\Desktop\gate-shorts-agent`.
5. Run:
   ```powershell
   python src/get_yt_token.py
   ```
6. Log in and approve in the browser popup. Copy the 3 printed values (`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`).

### 4. Instagram Reels (`IG_USER_ID`, `IG_ACCESS_TOKEN`)
1. Make sure your Instagram account is a **Creator or Business** account linked to a **Facebook Page**.
2. Go to [Meta for Developers](https://developers.facebook.com/) → **My Apps → Create App** → choose **Business** → add **Instagram Graph API**.
3. Open **Tools → Graph API Explorer**, select your app, and generate a **User Access Token** with these permissions:
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
4. Run this query in Graph API Explorer:
   ```
   me/accounts?fields=name,instagram_business_account
   ```
   Copy `instagram_business_account.id` as `IG_USER_ID`.
5. Exchange the short-lived token for a **long-lived token** (60 days) under **Access Token Debugger → Extend Access Token** (and save it as `IG_ACCESS_TOKEN`).
   - *Note:* Meta requires a public HTTPS URL to fetch your Reel. In GitHub Actions, `src/uploader_ig.py` automatically uploads the MP4 to a **temporary GitHub Release**, publishes the Reel, and immediately deletes the release. Keep the repo **public** so Meta can download the temporary release URL (never commit `.env` or `client_secret.json` — both are in `.gitignore`).

---

## Step 4: Turn On 2x/Day Autopilot (GitHub Actions, \$0/month)

1. Create a **public** GitHub repo (e.g. `gate-shorts-agent`).
2. Push this folder (including your `assets/me.jpg` photo!) to GitHub:
   ```powershell
   git init
   git add .
   git commit -m "init: GATE CSE auto-shorts agent"
   git branch -M main
   git remote add origin https://github.com/<YOUR_USER>/gate-shorts-agent.git
   git push -u origin main
   ```
3. Go to **GitHub Repo → Settings → Secrets and variables → Actions → New repository secret** and add:
   - `GEMINI_API_KEY`
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `YT_CLIENT_ID`
   - `YT_CLIENT_SECRET`
   - `YT_REFRESH_TOKEN`
   - `IG_USER_ID`
   - `IG_ACCESS_TOKEN`
   - Optional overrides: `CREATOR_NAME`, `CREATOR_TAG`, `CHANNEL_HANDLE`, `TTS_VOICE` (try `hi-IN-MadhurNeural` or `en-IN-PrabhatNeural`), `GEMINI_IMAGE_MODEL`
4. Go to **Actions → GATE CSE Daily Shorts & Reels → Run workflow**:
   - First test with `slot=morning`, `dry_run=true` → download the MP4 artifact to verify the look.
   - Then run once with `dry_run=false` to test live YouTube, Instagram, and Telegram!
5. Done! It now runs **automatically every day at 8:00 AM IST & 7:00 PM IST**, even when your PC is turned off, and texts you on Telegram every time a post goes live.

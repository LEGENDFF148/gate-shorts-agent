"""Studio-Quality Faceless Pro 1080x1920 (9:16) Renderer for GATE CSE Shorts & Reels.

Fixes the critical Pillow RGBA bug (ImageDraw.Draw(frame, "RGBA")) so ALL glass cards,
highlight pills, glowing rings, grid lines, and particles blend cleanly!

Visual upgrades:
- Dual radial studio spotlight backdrop + cinematic dark edge vignette
- Layered glassmorphism hero card with soft drop shadow & top specular sheen
- Crystal-clear glowing highlight pill (text never hidden!)
- Numbered MCQ option cards with green CHECK highlight on answer reveals
- Richer labeled CS mini-diagrams (TAG|INDEX|OFFSET, HEAP, FIFO HEAD->, HOST->RTR->DST, TABLE, TERMINAL)
- Crisp Latin-safe viral captions with thick stroke & glowing active-word pill (auto-scales to fit!)
- Upgrade audio/video: 48kHz stereo 192k AAC, H.264 CRF 20, +faststart
"""
from __future__ import annotations

import math
import os
import random
import shutil
import subprocess
import textwrap
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
MUSIC_DIR = ROOT / "assets" / "music"

W, H = 1080, 1920
FPS = 30

THEMES: dict[str, dict] = {
    "hook": {
        "top": (18, 10, 38),
        "bot": (38, 12, 52),
        "accent": (250, 204, 21),      # Electric gold
        "accent2": (236, 72, 153),     # Hot magenta
        "card": (14, 12, 28, 205),
    },
    "question": {
        "top": (10, 14, 38),
        "bot": (22, 18, 66),
        "accent": (167, 139, 250),     # Vivid violet
        "accent2": (56, 189, 248),     # Cyan
        "card": (12, 16, 40, 208),
    },
    "concept": {
        "top": (6, 18, 36),
        "bot": (10, 34, 62),
        "accent": (56, 189, 248),      # Electric cyan
        "accent2": (52, 211, 153),     # Mint
        "card": (8, 22, 44, 208),
    },
    "deep_dive": {
        "top": (8, 20, 42),
        "bot": (12, 38, 68),
        "accent": (96, 165, 250),      # Royal sky blue
        "accent2": (52, 211, 153),     # Emerald
        "card": (10, 24, 48, 212),
    },
    "trap_check": {
        "top": (32, 10, 14),
        "bot": (54, 14, 14),
        "accent": (251, 146, 60),      # Blaze orange
        "accent2": (248, 113, 113),    # Coral red
        "card": (26, 10, 16, 210),
    },
    "trap": {
        "top": (32, 10, 14),
        "bot": (54, 14, 14),
        "accent": (251, 146, 60),      # Blaze orange
        "accent2": (248, 113, 113),    # Coral red
        "card": (26, 10, 16, 210),
    },
    "warning": {
        "top": (32, 10, 14),
        "bot": (54, 14, 14),
        "accent": (251, 146, 60),
        "accent2": (248, 113, 113),
        "card": (26, 10, 16, 210),
    },
    "answer": {
        "top": (6, 24, 20),
        "bot": (8, 42, 34),
        "accent": (52, 211, 153),      # Emerald green
        "accent2": (250, 204, 21),     # Gold
        "card": (8, 28, 24, 210),
    },
    "cta": {
        "top": (14, 10, 36),
        "bot": (34, 12, 56),
        "accent": (236, 72, 153),      # Neon magenta
        "accent2": (56, 189, 248),     # Cyan
        "card": (14, 12, 36, 208),
    },
}

TEXT_MAIN = (248, 250, 252)
TEXT_MUTED = (188, 202, 222)


def _get_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        FONT_DIR / ("Inter-Bold.ttf" if bold else "Inter-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _load_caption_font(size: int) -> ImageFont.FreeTypeFont:
    """Latin-safe bold font for crisp Roman Hinglish captions."""
    return _load_font(size, bold=True)


def _make_theme_bg(theme: dict) -> Image.Image:
    """Studio backdrop with dual radial glow spotlights and soft dark vignette."""
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    x = np.linspace(-1, 1, W, dtype=np.float32)[None, :]
    top = np.array(theme["top"], dtype=np.float32)
    bot = np.array(theme["bot"], dtype=np.float32)
    acc = np.array(theme["accent"], dtype=np.float32)
    acc2 = np.array(theme["accent2"], dtype=np.float32)

    rgb = top[None, None, :] * (1 - y[:, :, None]) + bot[None, None, :] * y[:, :, None]

    # Radial glow spotlights
    spot_hero = np.exp(-((x * 1.15) ** 2 + ((y - 0.34) * 2.1) ** 2) * 1.8)
    spot_br = np.exp(-(((x - 0.65) * 1.2) ** 2 + ((y - 0.85) * 2.4) ** 2) * 2.4)
    rgb = rgb + spot_hero[:, :, None] * acc[None, None, :] * 0.14
    rgb = rgb + spot_br[:, :, None] * acc2[None, None, :] * 0.14

    # Edge vignette
    dist2 = (x * 0.92) ** 2 + ((y - 0.48) * 1.10) ** 2
    vig = np.clip(1.0 - dist2 * 0.36, 0.44, 1.0)
    rgb = np.clip(rgb * vig[:, :, None], 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB").convert("RGBA")


def _make_particles(count: int = 34) -> list[dict]:
    rng = random.Random(63)
    return [
        {
            "x": rng.uniform(0, W),
            "y": rng.uniform(0, H),
            "r": rng.uniform(2.5, 8.5),
            "speed": rng.uniform(32, 105),
            "alpha": rng.randint(28, 92),
        }
        for _ in range(count)
    ]


def _ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * ((x - 1) ** 3) + c1 * ((x - 1) ** 2)


def _wrap_text(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        lines.extend(textwrap.wrap(raw, width=width) or [raw])
    return lines


def _current_caption_chunk(words: list[dict], t: float, window: int = 3) -> tuple[list[str], int]:
    if not words:
        return [], -1
    active = 0
    for i, w in enumerate(words):
        if w["start"] <= t <= w["end"]:
            active = i
            break
        if w["start"] > t:
            active = max(0, i - 1)
            break
        active = i
    start_idx = (active // window) * window
    chunk = words[start_idx : start_idx + window]
    return [c["word"] for c in chunk], active - start_idx


def _find_music() -> Path | None:
    if not MUSIC_DIR.exists():
        return None
    tracks = []
    for ext in ("*.mp3", "*.wav", "*.m4a"):
        tracks.extend(MUSIC_DIR.glob(ext))
    if not tracks:
        return None
    return random.choice(tracks)


def _generate_ambient_bed(duration: float, out_wav: Path) -> Path:
    sr = 48000
    total = max(1, int(duration * sr))
    t = np.linspace(0, duration, total, endpoint=False, dtype=np.float32)
    chords = [
        (220.0, 261.63, 329.63, 392.0),
        (174.61, 220.0, 261.63, 329.63),
        (196.0, 246.94, 293.66, 392.0),
        (164.81, 196.0, 246.94, 329.63),
    ]
    buf = np.zeros(total, dtype=np.float32)
    chord_len = int(4.0 * sr)
    for start in range(0, total, chord_len):
        end = min(total, start + chord_len)
        n = end - start
        idx = (start // chord_len) % len(chords)
        seg_t = t[start:end]
        env = np.maximum(0.0, np.sin(np.pi * np.linspace(0, 1, n, dtype=np.float32))) ** 0.45
        sig = sum(np.sin(2 * np.pi * f * seg_t) * 0.22 for f in chords[idx])
        buf[start:end] = sig * env * (0.72 + 0.28 * np.sin(2 * np.pi * 1.6 * seg_t))
    sub = np.sin(2 * np.pi * 65.4 * t) * (np.maximum(0.0, np.sin(2 * np.pi * 1.6 * t)) ** 6) * 0.22
    buf = np.clip(np.nan_to_num((buf + sub) * 0.55, nan=0.0), -0.9, 0.9)
    pcm = (buf * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def _generate_sfx_track(duration: float, timings: list[dict], scenes: list[dict], out_wav: Path) -> Path:
    sr = 48000
    total = max(1, int(duration * sr))
    buf = np.zeros(total, dtype=np.float32)
    for st in timings:
        idx = st["index"]
        pos = int(st["start"] * sr)
        if pos >= total:
            continue
        if idx == 0:
            n = min(int(0.36 * sr), total - pos)
            t = np.linspace(0, n / sr, n, endpoint=False)
            freq = np.linspace(210, 52, n)
            buf[pos : pos + n] += np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 8.5) * 0.48
        else:
            n = min(int(0.20 * sr), total - pos)
            t = np.linspace(0, n / sr, n, endpoint=False)
            noise = np.random.default_rng(idx + 63).uniform(-1, 1, n)
            env = np.maximum(0.0, np.sin(np.pi * np.linspace(0, 1, n))) ** 1.6
            pop = np.sin(2 * np.pi * np.linspace(580, 190, n) * t) * np.exp(-t * 17)
            buf[pos : pos + n] += (noise * env * 0.12 + pop * 0.30)

        if idx < len(scenes) and scenes[idx]["kind"] == "question":
            q_dur = max(1.0, st["duration"])
            tick_t = st["start"] + 0.6
            tick_i = 0
            while tick_t < st["end"] - 0.3:
                tp = int(tick_t * sr)
                tn = min(int(0.055 * sr), total - tp)
                if tn > 0:
                    tt = np.linspace(0, tn / sr, tn, endpoint=False)
                    tf = 1150 if tick_i % 2 == 0 else 880
                    buf[tp : tp + tn] += np.sin(2 * np.pi * tf * tt) * np.exp(-tt * 65) * 0.24
                tick_t += 0.85
                tick_i += 1
            dp = int((st["start"] + q_dur - 0.22) * sr)
            dn = min(int(0.2 * sr), total - dp)
            if 0 <= dp < total and dn > 0:
                dt = np.linspace(0, dn / sr, dn, endpoint=False)
                buf[dp : dp + dn] += np.sin(2 * np.pi * 1320 * dt) * np.exp(-dt * 12) * 0.25

    buf = np.clip(np.nan_to_num(buf, nan=0.0), -0.9, 0.9)
    pcm = (buf * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def _draw_rounded_alpha(frame: Image.Image, xy, radius: int, fill=None, outline=None, width: int = 0) -> None:
    """True alpha-blended rounded rectangle (works properly on RGBA frames!)."""
    ov = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    od.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)
    frame.alpha_composite(ov)


def _draw_subject_diagram(
    d: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    accent: tuple[int, int, int],
    accent2: tuple[int, int, int],
    t: float,
    kind: str,
    subject: str,
    font: ImageFont.FreeTypeFont,
) -> None:
    """Subject-matched animated CS mini-diagram with crisp RGBA transparency & labels."""
    d.rounded_rectangle((x0, y0, x1, y1), radius=26, fill=(8, 12, 24, 185), outline=accent + (130,), width=2)
    cy = (y0 + y1) // 2
    cx = (x0 + x1) // 2
    subj = (subject or "").lower()

    if kind in ("hook", "cta"):
        for di, col in enumerate(((248, 113, 113), (250, 204, 21), (52, 211, 153))):
            d.ellipse((x0 + 28 + di * 28, y0 + 20, x0 + 46 + di * 28, y0 + 38), fill=col + (245,))
        d.text((x1 - 150, y0 + 16), "LIVE.PY", font=font, fill=accent2 + (170,))
        pts = []
        steps = 48
        span_w = (x1 - x0) - 80
        for i in range(steps):
            px = x0 + 40 + int(span_w * (i / (steps - 1)))
            py = cy + 16 + int(math.sin(t * 5.2 + i * 0.42) * 32 * math.sin(math.pi * i / (steps - 1)))
            pts.append((px, py))
        if len(pts) > 1:
            d.line(pts, fill=accent + (95,), width=14)
            d.line(pts, fill=accent + (245,), width=5)
        return

    if any(k in subj for k in ("coa", "architecture", "digital", "logic", "cache")):
        parts = [("TAG", 0.42, accent), ("INDEX", 0.31, accent2), ("OFFSET", 0.27, (250, 204, 21))]
        active_idx = int(t * 1.4) % 3
        total_w = x1 - x0 - 64
        bx = x0 + 32
        by0, by1 = cy - 38, cy + 38
        for i, (label, frac, col) in enumerate(parts):
            bw = int(total_w * frac) - 8
            is_act = i == active_idx
            fill_a = 195 if is_act else 42
            txt_c = (10, 14, 28, 255) if is_act else col + (255,)
            d.rounded_rectangle((bx, by0, bx + bw, by1), radius=14, fill=col + (fill_a,), outline=col + (245,), width=3)
            lb = d.textbbox((0, 0), label, font=font)
            d.text((bx + (bw - (lb[2] - lb[0])) // 2, by0 + 22), label, font=font, fill=txt_c)
            bx += bw + 12
        return

    if any(k in subj for k in ("data structure", "algorithm", "tree", "heap", "algo")):
        nodes = [
            (cx, y0 + 44, "1"),
            (cx - 170, cy + 8, "2"),
            (cx + 170, cy + 8, "3"),
            (cx - 260, y1 - 36, "4"),
            (cx - 80, y1 - 36, "5"),
            (cx + 80, y1 - 36, "6"),
            (cx + 260, y1 - 36, "7"),
        ]
        for a, b in ((0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)):
            d.line([(nodes[a][0], nodes[a][1]), (nodes[b][0], nodes[b][1])], fill=accent + (150,), width=4)
        active = int(t * 2.1) % len(nodes)
        for i, (nx, ny, lbl) in enumerate(nodes):
            col = accent2 if i == active else accent
            r = 26 if i == active else 21
            d.ellipse((nx - r, ny - r, nx + r, ny + r), fill=col + (210 if i == active else 45), outline=col + (255,), width=3)
            lb = d.textbbox((0, 0), lbl, font=font)
            d.text((nx - (lb[2] - lb[0]) // 2, ny - (lb[3] - lb[1]) // 2 - 2), lbl, font=font, fill=(10, 14, 28, 255) if i == active else TEXT_MAIN + (255,))
        return

    if any(k in subj for k in ("operating", "os", "scheduling", "paging", "deadlock")):
        labels = ["P1", "P2", "P3", "P4", "P5"]
        slot_w = 104
        gap = 18
        total_w = len(labels) * slot_w + (len(labels) - 1) * gap
        sx = cx - total_w // 2
        active = int(t * 1.8) % len(labels)
        for i, lbl in enumerate(labels):
            col = accent2 if i == active else accent
            bx = sx + i * (slot_w + gap)
            y_shift = -10 if i == active else 0
            d.rounded_rectangle(
                (bx, cy - 36 + y_shift, bx + slot_w, cy + 36 + y_shift),
                radius=14,
                fill=col + (185,) if i == active else col + (40,),
                outline=col + (245,),
                width=3,
            )
            lb = d.textbbox((0, 0), lbl, font=font)
            d.text((bx + (slot_w - (lb[2] - lb[0])) // 2, cy - 15 + y_shift), lbl, font=font, fill=(10, 14, 28, 255) if i == active else TEXT_MAIN + (255,))
        return

    if any(k in subj for k in ("network", "cn", "tcp", "ip", "routing")):
        pts = [(x0 + 115, cy), (cx, cy), (x1 - 115, cy)]
        d.line([pts[0], pts[2]], fill=accent + (140,), width=5)
        u = (t * 0.85) % 1.0
        px = pts[0][0] + (pts[2][0] - pts[0][0]) * u
        d.rounded_rectangle((px - 20, cy - 13, px + 20, cy + 13), radius=6, fill=accent2 + (255,))
        # Return ACK dot
        u2 = (1.0 - u)
        px2 = pts[0][0] + (pts[2][0] - pts[0][0]) * u2
        d.ellipse((px2 - 9, cy + 18, px2 + 9, cy + 36), fill=(250, 204, 21, 220))
        for lbl, (nx, ny) in zip(("HOST", "RTR", "DST"), pts):
            d.rounded_rectangle((nx - 54, cy - 34, nx + 54, cy + 34), radius=14, fill=(12, 18, 34, 255), outline=accent + (245,), width=3)
            lb = d.textbbox((0, 0), lbl, font=font)
            d.text((nx - (lb[2] - lb[0]) // 2, cy - 14), lbl, font=font, fill=TEXT_MAIN + (255,))
        return

    # DBMS / TOC / Compiler / Discrete Math mini matrix
    cols, rows = 4, 3
    cell_w = (x1 - x0 - 96) // cols
    cell_h = (y1 - y0 - 44) // rows
    active_r = int(t * 1.5) % rows
    headers = ("KEY", "VAL", "CHK", "OUT")
    for r in range(rows):
        for c in range(cols):
            rx0 = x0 + 48 + c * cell_w
            ry0 = y0 + 22 + r * cell_h
            col = accent2 if r == active_r else accent
            fill_a = 120 if r == 0 else (90 if r == active_r else 28)
            d.rounded_rectangle((rx0 + 4, ry0 + 3, rx0 + cell_w - 4, ry0 + cell_h - 3), radius=8, fill=col + (fill_a,), outline=col + (185,), width=2)
            if r == 0:
                lb = d.textbbox((0, 0), headers[c], font=font)
                d.text((rx0 + (cell_w - (lb[2] - lb[0])) // 2, ry0 + 7), headers[c], font=font, fill=(10, 14, 28, 255))


def _draw_audio_bars(
    d: ImageDraw.ImageDraw,
    center_x: int,
    base_y: int,
    amp: float,
    t: float,
    accent: tuple[int, int, int],
    accent2: tuple[int, int, int],
) -> None:
    num_bars = 28
    bar_w = 14
    gap = 12
    total_w = num_bars * bar_w + (num_bars - 1) * gap
    start_x = center_x - total_w // 2
    for i in range(num_bars):
        dist = abs(i - num_bars / 2) / (num_bars / 2)
        wave_v = 0.40 + 0.60 * abs(math.sin(t * 8.2 + i * 0.62))
        h = int(14 + (1.0 - dist * 0.55) * (20 + amp * 115) * wave_v)
        bx = start_x + i * (bar_w + gap)
        col = accent if i % 2 == 0 else accent2
        d.rounded_rectangle((bx, base_y - h, bx + bar_w, base_y), radius=7, fill=col + (225,))


def render_video(plan: dict, tts_data: dict, out_mp4: Path) -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    duration = tts_data["duration"]
    total_frames = max(1, int(math.ceil(duration * FPS)))
    env = tts_data["envelope"]
    timings = tts_data["scene_timings"]
    words = tts_data["words"]
    scenes = plan["scenes"]
    subject = plan.get("subject", "GATE CSE")
    series_label = plan.get("series_label", "")

    theme_bgs = {k: _make_theme_bg(v) for k, v in THEMES.items()}
    particles = _make_particles(34)

    f_tag = _load_font(27, bold=True)
    f_badge = _load_font(31, bold=True)
    f_hook = _load_font(74, bold=True)
    f_heading = _load_font(62, bold=True)
    f_body = _load_font(42, bold=False)
    f_bullet = _load_font(40, bold=True)
    f_bullet_sm = _load_font(33, bold=True)
    f_pill = _load_font(36, bold=True)
    f_diag = _load_font(25, bold=True)
    f_cta = _load_font(46, bold=True)
    f_cap_sizes = {
        1.0: (_load_caption_font(58), _load_caption_font(68), 28),
        0.86: (_load_caption_font(50), _load_caption_font(58), 24),
        0.74: (_load_caption_font(43), _load_caption_font(50), 20),
    }

    creator_tag = os.getenv("CREATOR_TAG", "AIR 63 • GATE CSE").strip() or "AIR 63 • GATE CSE"
    header_text = f"{creator_tag}  •  {series_label}" if series_label else creator_tag
    handle = os.getenv("CHANNEL_HANDLE", "@air_63_gate_cse").strip() or "@air_63_gate_cse"

    music = _find_music()
    if music is None:
        music = _generate_ambient_bed(duration, out_mp4.parent / "ambient_bed.wav")

    sfx_wav = _generate_sfx_track(duration, timings, scenes, out_mp4.parent / "sfx.wav")
    ffmpeg = _get_ffmpeg()

    cmd = [
        ffmpeg,
        "-y",
        "-loglevel", "error",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(tts_data["audio_path"]),
        "-i", str(sfx_wav),
        "-stream_loop", "-1",
        "-i", str(music),
        "-filter_complex",
        "[2:a]volume=0.58[sfx];[3:a]volume=0.08[bg];[1:a][sfx][bg]amix=inputs=3:duration=first:dropout_transition=2,aformat=sample_rates=48000:channel_layouts=stereo[aout]",
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level", "4.0",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    stderr_log = out_mp4.parent / "ffmpeg_stderr.log"
    err_fh = open(stderr_log, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_fh)
    assert proc.stdin is not None

    try:
        for frame_idx in range(total_frames):
            t = frame_idx / FPS
            amp = env[frame_idx] if frame_idx < len(env) else 0.0

            sc_idx = len(timings) - 1
            for st in timings:
                if st["start"] <= t <= st["end"]:
                    sc_idx = st["index"]
                    break
            scene = scenes[sc_idx]
            st = timings[sc_idx]
            local_t = max(0.0, t - st["start"])
            scene_dur = max(0.5, st["duration"])
            kind = scene["kind"]
            theme = THEMES.get(kind, THEMES["concept"])
            accent = theme["accent"]
            accent2 = theme["accent2"]

            is_poster_frame = frame_idx == 0
            enter = 1.0 if is_poster_frame else _ease_out_back(local_t / 0.34)

            shake_x = shake_y = 0
            if not is_poster_frame and kind in ("hook", "trap", "trap_check", "warning") and local_t < 0.24:
                decay = 1.0 - local_t / 0.24
                shake_x = int(math.sin(local_t * 95) * 16 * decay)
                shake_y = int(math.cos(local_t * 82) * 12 * decay)

            frame = theme_bgs.get(kind, theme_bgs["concept"]).copy()
            # Separate transparent overlay for true alpha blending of grid/particles/rings/glass
            bg_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(bg_ov, "RGBA")

            # Kinetic scrolling tech grid (soft translucent lines)
            grid_step = 88
            scroll_y = int((t * 52) % grid_step)
            for gx in range(0, W, grid_step):
                d.line([(gx, 0), (gx, H)], fill=accent + (18,), width=1)
            for gy in range(-grid_step, H + grid_step, grid_step):
                d.line([(0, gy - scroll_y), (W, gy - scroll_y)], fill=accent + (18,), width=1)

            # Floating glowing bokeh particles
            for pt in particles:
                py = (pt["y"] - t * pt["speed"]) % H
                px = pt["x"] + math.sin(t * 1.5 + pt["r"]) * 20
                rr = pt["r"] + amp * 3.0
                col = accent if int(pt["r"]) % 2 == 0 else accent2
                d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=col + (pt["alpha"],))

            # Subtle pulsing corner glow rings
            ring_a = int(42 + amp * 85)
            d.ellipse((W - 320, -180, W + 280, 420), outline=accent + (ring_a,), width=6)
            d.ellipse((-260, H - 520, 340, H + 80), outline=accent2 + (ring_a,), width=6)

            frame.alpha_composite(bg_ov)

            # Now draw opaque HUD elements via an alpha-composited overlay layer too
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov, "RGBA")

            # Top progress bar
            prog = min(1.0, t / max(0.1, duration))
            d.rectangle((0, 0, W, 14), fill=(255, 255, 255, 32))
            d.rectangle((0, 0, int(W * prog), 14), fill=accent + (255,))

            # Top branding + series episode pill
            hb_top = d.textbbox((0, 0), header_text, font=f_tag)
            pill_w = min(W - 120, hb_top[2] - hb_top[0] + 72)
            d.rounded_rectangle(
                (W // 2 - pill_w // 2, 60, W // 2 + pill_w // 2, 128),
                radius=34,
                fill=(10, 14, 28, 224),
                outline=accent + (235,),
                width=3,
            )
            d.text(((W - (hb_top[2] - hb_top[0])) // 2, 79), header_text, font=f_tag, fill=TEXT_MAIN + (255,))

            # Main layered glassmorphism card
            slide_y = int((1.0 - min(1.0, enter)) * 90)
            cl = 56 + shake_x
            cr = W - 56 + shake_x
            ct = 186 + slide_y + shake_y
            cb = 1142 + slide_y + shake_y

            # Soft outer glow / drop shadow
            d.rounded_rectangle((cl - 8, ct + 10, cr + 8, cb + 24), radius=50, fill=(0, 0, 0, 110))
            if amp > 0.22:
                d.rounded_rectangle(
                    (cl - 6, ct - 6, cr + 6, cb + 6),
                    radius=50,
                    outline=accent2 + (int(55 + amp * 135),),
                    width=4,
                )
            d.rounded_rectangle((cl, ct, cr, cb), radius=44, fill=theme["card"], outline=accent + (225,), width=4)
            frame.alpha_composite(ov)

            # Second overlay layer for inner translucent pills, MCQ rows, sheen & text
            ov2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov2, "RGBA")

            # Top specular glass sheen
            d.rounded_rectangle((cl + 36, ct + 14, cr - 36, ct + 26), radius=6, fill=(255, 255, 255, 28))

            # Scene badge pill
            badge = scene["badge"].upper()
            bb = d.textbbox((0, 0), badge, font=f_badge)
            bw = bb[2] - bb[0] + 64
            d.rounded_rectangle((cl + 48, ct + 46, cl + 48 + bw, ct + 110), radius=24, fill=accent + (255,))
            d.text((cl + 80, ct + 59), badge, font=f_badge, fill=(10, 14, 28, 255))

            # Subject tag + scene chapter dots (e.g. 1 • 2 • 3 • 4 • 5 • 6) top-right
            n_sc = len(scenes)
            dot_r = 9
            dot_gap = 10
            dots_w = n_sc * (dot_r * 2) + max(0, n_sc - 1) * dot_gap
            dx0 = cr - 48 - dots_w
            dy0 = ct + 78
            for di in range(n_sc):
                cx_d = dx0 + di * (dot_r * 2 + dot_gap) + dot_r
                is_done = di <= sc_idx
                d.ellipse(
                    (cx_d - dot_r, dy0 - dot_r, cx_d + dot_r, dy0 + dot_r),
                    fill=accent + (255,) if is_done else (255, 255, 255, 45),
                )
            subj_lbl = subject.upper()[:20]
            sb = d.textbbox((0, 0), subj_lbl, font=f_diag)
            # Clip subject label cleanly if badge + dots are wide
            subj_x = dx0 - 22 - (sb[2] - sb[0])
            if subj_x > cl + 48 + bw + 18:
                d.text((subj_x, ct + 63), subj_lbl, font=f_diag, fill=accent2 + (245,))

            # Subtle divider rule
            d.line([(cl + 48, ct + 130), (cr - 48, ct + 130)], fill=(255, 255, 255, 26), width=2)

            # Scene-specific typography
            cy = ct + 158
            if kind == "hook":
                for line in _wrap_text(scene["heading"], width=18):
                    d.text((cl + 50, cy + 4), line, font=f_hook, fill=(0, 0, 0, 150))
                    d.text((cl + 48, cy), line, font=f_hook, fill=TEXT_MAIN + (255,))
                    cy += 94
                if scene["body"]:
                    cy += 22
                    for line in _wrap_text(scene["body"], width=32):
                        d.text((cl + 48, cy), line, font=f_body, fill=TEXT_MUTED + (255,))
                        cy += 58
            elif kind == "cta":
                for line in _wrap_text(scene["heading"], width=21):
                    d.text((cl + 48, cy), line, font=f_heading, fill=TEXT_MAIN + (255,))
                    cy += 82
                if scene["body"]:
                    cy += 18
                    for line in _wrap_text(scene["body"], width=32):
                        d.text((cl + 48, cy), line, font=f_body, fill=TEXT_MUTED + (255,))
                        cy += 56
                cy += 38
                tile_w = (cr - cl - 136) // 3
                for ti, label in enumerate(("SAVE", "SHARE", "FOLLOW")):
                    tx = cl + 48 + ti * (tile_w + 20)
                    col = accent if ti % 2 == 0 else accent2
                    d.rounded_rectangle((tx, cy, tx + tile_w, cy + 92), radius=24, fill=col + (48,), outline=col + (245,), width=3)
                    lb = d.textbbox((0, 0), label, font=f_pill)
                    d.text((tx + (tile_w - (lb[2] - lb[0])) // 2, cy + 25), label, font=f_pill, fill=col + (255,))
                cy += 118
            else:
                for line in _wrap_text(scene["heading"], width=22):
                    d.text((cl + 48, cy), line, font=f_heading, fill=TEXT_MAIN + (255,))
                    cy += 78
                if scene["body"]:
                    cy += 14
                    for line in _wrap_text(scene["body"], width=34):
                        d.text((cl + 48, cy), line, font=f_body, fill=TEXT_MUTED + (255,))
                        cy += 54

                if scene["bullets"]:
                    cy += 26
                    for bi, bullet in enumerate(scene["bullets"]):
                        appear_t = 0.20 + bi * 0.22
                        if not is_poster_frame and local_t < appear_t:
                            continue
                        b_enter = 1.0 if is_poster_frame else _ease_out_back((local_t - appear_t) / 0.25)
                        bx = cl + 48 + int((1.0 - min(1.0, b_enter)) * 75)
                        bh = 86
                        is_ans_row = kind == "answer" and bi == 0
                        row_col = (52, 211, 153) if is_ans_row else accent
                        row_fill = (16, 62, 52, 225) if is_ans_row else (28, 36, 58, 195)
                        d.rounded_rectangle(
                            (bx, cy, cr - 48, cy + bh),
                            radius=22,
                            fill=row_fill,
                            outline=row_col + (225 if is_ans_row else 145,),
                            width=3 if is_ans_row else 2,
                        )
                        txt_x = bx + 28
                        if is_ans_row:
                            # Crisp vector checkmark badge (no font glyph box ever!)
                            d.ellipse((bx + 22, cy + 23, bx + 62, cy + 63), fill=(52, 211, 153, 255))
                            d.line([(bx + 32, cy + 44), (bx + 39, cy + 51), (bx + 53, cy + 35)], fill=(10, 18, 28, 255), width=5)
                            txt_x = bx + 78
                        use_f = f_bullet_sm if len(bullet) > 30 else f_bullet
                        max_tw = (cr - 48) - txt_x - 22
                        disp = bullet
                        while disp and d.textbbox((0, 0), disp, font=use_f)[2] > max_tw:
                            disp = disp[:-1]
                        d.text((txt_x, cy + (24 if use_f == f_bullet_sm else 20)), disp, font=use_f, fill=TEXT_MAIN + (255,))
                        cy += bh + 18

            # Subject-matched animated CS mini-diagram
            if cy < cb - 268:
                diag_top = max(cy + 24, cb - 294)
                diag_bot = cb - 134
                if diag_bot - diag_top >= 112:
                    _draw_subject_diagram(d, cl + 48, diag_top, cr - 48, diag_bot, accent, accent2, t, kind, subject, f_diag)

            # Crystal-clear glowing highlight pill (composited properly via ov2 — text 100% readable!)
            if scene["highlight"]:
                pill = scene["highlight"].upper()
                pb = d.textbbox((0, 0), pill, font=f_pill)
                pw = min(W - 180, pb[2] - pb[0] + 84)
                px = (W - pw) // 2 + shake_x
                py = cb - 108
                d.rounded_rectangle((px, py, px + pw, py + 72), radius=36, fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5, 220), outline=accent + (255,), width=3)
                d.text(((W - (pb[2] - pb[0])) // 2 + shake_x, py + 15), pill, font=f_pill, fill=accent + (255,))

            # Interactive countdown bar on question scenes
            if kind == "question":
                rem = max(0.0, 1.0 - (local_t / scene_dur))
                bl, br = cl + 48, cr - 48
                by = cb - 26
                d.rounded_rectangle((bl, by, br, by + 14), radius=7, fill=(255, 255, 255, 42))
                d.rounded_rectangle((bl, by, bl + max(10, int((br - bl) * rem)), by + 14), radius=7, fill=(250, 204, 21, 255))

            frame.alpha_composite(ov2)

            # Subtle continuous Ken Burns micro-zoom (skip on poster frame 0)
            if not is_poster_frame:
                kb_scale = 1.0 + 0.032 * min(1.0, local_t / scene_dur)
                if kb_scale > 1.004:
                    nw, nh = int(W * kb_scale), int(H * kb_scale)
                    zoomed = frame.resize((nw, nh), Image.Resampling.BILINEAR)
                    ox, oy = (nw - W) // 2, (nh - H) // 2
                    frame = zoomed.crop((ox, oy, ox + W, oy + H))

            # Draw captions, visualizer & watermark on their own alpha-composited layer
            ov3 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov3, "RGBA")

            # Borderless flashy viral floating captions (auto-fits width cleanly!)
            chunk_words, active_i = _current_caption_chunk(words, t, window=3)
            if chunk_words and not is_poster_frame:
                cap_y = 1280
                max_cap_w = W - 96
                scale_cap = 1.0
                for try_scale in (1.0, 0.86, 0.74):
                    f_base_try, f_pop_try, gap_try = f_cap_sizes[try_scale]
                    total_w = 0
                    metrics = []
                    for wi, cw in enumerate(chunk_words):
                        is_active = wi == active_i
                        f_use = f_pop_try if is_active else f_base_try
                        text_show = cw.upper() if is_active else cw
                        cbx = d.textbbox((0, 0), text_show, font=f_use)
                        w_px = cbx[2] - cbx[0]
                        metrics.append((text_show, w_px, f_use, is_active))
                        total_w += w_px + gap_try
                    total_w -= gap_try
                    scale_cap = try_scale
                    if total_w <= max_cap_w:
                        break

                cx = max(48, (W - total_w) // 2)
                pill_colors = [(192, 38, 211, 255), (250, 204, 21, 255), (14, 165, 233, 255), (249, 115, 22, 255)]
                active_pill = pill_colors[sc_idx % len(pill_colors)]
                for text_show, w_px, f_use, is_active in metrics:
                    if is_active:
                        pad_x, pad_y = int(16 * scale_cap), int(8 * scale_cap)
                        d.rounded_rectangle(
                            (cx - pad_x, cap_y - 10 - pad_y, cx + w_px + pad_x, cap_y + int(78 * scale_cap)),
                            radius=18,
                            fill=active_pill,
                        )
                        txt_color = (10, 14, 28, 255) if active_pill[0] == 250 else TEXT_MAIN + (255,)
                        d.text((cx, cap_y - 10), text_show, font=f_use, fill=txt_color, stroke_width=2, stroke_fill=(10, 14, 28, 255))
                    else:
                        d.text((cx + 3, cap_y + 7), text_show, font=f_use, fill=(0, 0, 0, 175))
                        d.text((cx, cap_y + 4), text_show, font=f_use, fill=TEXT_MAIN + (255,), stroke_width=4, stroke_fill=(8, 12, 24, 255))
                    cx += w_px + gap_try

            # Live animated audio visualizer bars at bottom
            _draw_audio_bars(d, W // 2, 1742, amp, t, accent, accent2)

            # Watermark handle
            hb = d.textbbox((0, 0), handle, font=f_cta if kind == "cta" else f_tag)
            hf = f_cta if kind == "cta" else f_tag
            d.text(((W - (hb[2] - hb[0])) // 2, 1815 if kind != "cta" else 1800), handle, font=hf, fill=(accent if kind == "cta" else TEXT_MUTED) + (255,))

            frame.alpha_composite(ov3)

            # Crisp scene-cut flash
            if sc_idx > 0 and local_t < 0.11:
                flash_a = int((1.0 - local_t / 0.11) * 115)
                flash = Image.new("RGBA", (W, H), accent + (flash_a,))
                frame = Image.alpha_composite(frame, flash)

            proc.stdin.write(frame.convert("RGB").tobytes())

        proc.stdin.close()
        rc = proc.wait()
        err_fh.close()
        stderr = stderr_log.read_text(encoding="utf-8", errors="replace") if stderr_log.exists() else ""
        if rc != 0:
            raise RuntimeError(f"FFmpeg failed (code {rc}):\n{stderr[-1200:]}")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if not err_fh.closed:
            err_fh.close()

    return out_mp4

"""Flashy CPU-only 1080x1920 (9:16) Shorts/Reels motion-graphics renderer.

NO static lip-sync avatar! Your Gemini-edited expression photos pop in & out
dynamically with tilted sticker entrances, flashes, kinetic particles, beat
pulses, staggered MCQ/bullet reveals, and bold karaoke Hinglish captions.
"""
from __future__ import annotations

import math
import os
import random
import shutil
import subprocess
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
AVATAR_DIR = ROOT / "assets" / "avatar"
FONT_DIR = ROOT / "assets" / "fonts"
MUSIC_DIR = ROOT / "assets" / "music"

W, H = 1080, 1920
FPS = 30

# Modern dark-tech palette
BG_TOP = (7, 11, 24)
BG_BOT = (18, 26, 54)
CARD_BG = (17, 25, 48, 232)
ACCENT_CYAN = (56, 189, 248)
ACCENT_GREEN = (52, 211, 153)
ACCENT_ORANGE = (251, 146, 60)
ACCENT_YELLOW = (250, 204, 21)
ACCENT_PURPLE = (167, 139, 250)
TEXT_MAIN = (248, 250, 252)
TEXT_MUTED = (148, 163, 184)

# Flashy entrance styles cycled across scenes so every cut feels fresh
STYLES = [
    {"side": "center", "tilt": -5.0, "size": 470, "stay_ratio": 0.62, "mode": "zoom_pop"},
    {"side": "right", "tilt": 6.0, "size": 360, "stay_ratio": 0.48, "mode": "slide_right"},
    {"side": "left", "tilt": -6.0, "size": 375, "stay_ratio": 0.56, "mode": "slide_left"},
    {"side": "center", "tilt": 3.5, "size": 460, "stay_ratio": 0.88, "mode": "drop_bounce"},
]


def _get_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        FONT_DIR / ("Inter-Bold.ttf" if bold else "Inter-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("C:/Windows/Fonts/NirmalaB.ttf" if bold else "C:/Windows/Fonts/Nirmala.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _load_caption_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Font with full Devanagari + Latin coverage for smooth Hinglish captions."""
    candidates = [
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
        Path("C:/Windows/Fonts/NirmalaB.ttf"),
        Path("C:/Windows/Fonts/mangalb.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return _load_font(size, bold=bold)


def _make_base_gradient() -> Image.Image:
    bg = Image.new("RGBA", (W, H), BG_TOP + (255,))
    draw = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        r = int(BG_TOP[0] * (1 - t) + BG_BOT[0] * t)
        g = int(BG_TOP[1] * (1 - t) + BG_BOT[1] * t)
        b = int(BG_TOP[2] * (1 - t) + BG_BOT[2] * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))
    return bg


def _make_particles(count: int = 26) -> list[dict]:
    rng = random.Random(63)
    return [
        {
            "x": rng.uniform(0, W),
            "y": rng.uniform(0, H),
            "r": rng.uniform(3, 9),
            "speed": rng.uniform(28, 85),
            "alpha": rng.randint(25, 85),
        }
        for _ in range(count)
    ]


def _load_avatars(max_size: int = 520) -> dict[str, Image.Image]:
    """Load named poses plus ANY extra photos the user drops into assets/avatar/."""
    poses = {}
    for p in sorted(AVATAR_DIR.glob("*.*")):
        if p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        if p.stem.lower() == "me":
            continue
        im = Image.open(p).convert("RGBA")
        im.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        poses[p.stem] = im
    if not poses:
        raise RuntimeError(f"No avatar images found in {AVATAR_DIR}. Add assets/avatar/me.jpg or PNG poses.")
    return poses


def _scene_gradient(accent: tuple[int, int, int]) -> Image.Image:
    """Build a vibrant scene-specific gradient so every cut feels fresh and flashy."""
    top = (max(6, accent[0] // 10), max(8, accent[1] // 10), max(16, accent[2] // 8))
    bot = (max(12, accent[0] // 5), max(14, accent[1] // 5), max(28, accent[2] // 4))
    bg = Image.new("RGBA", (W, H), top + (255,))
    draw = ImageDraw.Draw(bg)
    for y in range(0, H, 2):
        t = y / H
        r = int(top[0] * (1 - t) + bot[0] * t)
        g = int(top[1] * (1 - t) + bot[1] * t)
        b = int(top[2] * (1 - t) + bot[2] * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255), width=2)
    return bg


def _ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * ((x - 1) ** 3) + c1 * ((x - 1) ** 2)


def _ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _accent_for_kind(kind: str) -> tuple[int, int, int]:
    if kind == "answer":
        return ACCENT_GREEN
    if kind == "hook":
        return ACCENT_YELLOW
    if kind in ("trap", "warning"):
        return ACCENT_ORANGE
    if kind == "question":
        return ACCENT_PURPLE
    return ACCENT_CYAN


def _wrap_text(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        lines.extend(textwrap.wrap(raw, width=width) or [raw])
    return lines


def _current_caption_chunk(words: list[dict], t: float, window: int = 4) -> tuple[list[str], int]:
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
    for ext in ("*.mp3", "*.wav", "*.m4a"):
        files = list(MUSIC_DIR.glob(ext))
        if files:
            return files[0]
    return None


def _draw_dynamic_photo(
    frame: Image.Image,
    photo: Image.Image,
    style: dict,
    local_t: float,
    scene_dur: float,
    amp: float,
) -> None:
    """Pop the themed expression portrait in and out dynamically (no lip sync)."""
    enter_dur = 0.34
    exit_dur = 0.28
    stay_end = max(enter_dur + 0.4, scene_dur * style["stay_ratio"])
    # For hero outro scenes, stay nearly until the end
    if local_t > stay_end + exit_dur:
        return

    # Progress curves
    if local_t < enter_dur:
        p = _ease_out_back(local_t / enter_dur)
        alpha_mul = min(1.0, local_t / 0.14)
        out_p = 0.0
    elif local_t > stay_end:
        out_p = _ease_out((local_t - stay_end) / exit_dur)
        p = 1.0
        alpha_mul = max(0.0, 1.0 - out_p)
    else:
        p = 1.0
        out_p = 0.0
        alpha_mul = 1.0

    # Slight energetic float + subtle beat scale (NOT lip-sync)
    base_size = style["size"]
    mode = style["mode"]
    scale = 0.72 + 0.28 * p if mode in ("zoom_pop", "drop_bounce") else 0.9 + 0.1 * p
    scale *= 1.0 + amp * 0.025
    target = max(60, int(base_size * scale))

    resized = photo.resize((target, target), Image.Resampling.BILINEAR)
    tilt = style["tilt"] * (0.4 + 0.6 * p) + math.sin(local_t * 2.6) * 1.4
    rotated = resized.rotate(tilt, resample=Image.Resampling.BILINEAR, expand=True)

    # Anchor position by style
    float_y = int(math.sin(local_t * 3.1) * 8)
    base_y = H - rotated.height - 125 + float_y
    if style["side"] == "left":
        base_x = 46
        if local_t < enter_dur:
            base_x -= int((1.0 - p) * 340)
        base_x -= int(out_p * 360)
    elif style["side"] == "right":
        base_x = W - rotated.width - 46
        if local_t < enter_dur:
            base_x += int((1.0 - p) * 340)
        base_x += int(out_p * 360)
    else:
        base_x = (W - rotated.width) // 2
        if mode == "drop_bounce" and local_t < enter_dur:
            base_y -= int((1.0 - p) * 260)
        else:
            base_y += int((1.0 - p) * 140)
        base_y += int(out_p * 260)

    if alpha_mul < 0.99:
        r, g, b, a = rotated.split()
        a = a.point(lambda px: int(px * alpha_mul))
        rotated = Image.merge("RGBA", (r, g, b, a))

    frame.alpha_composite(rotated, (base_x, base_y))


def _generate_sfx_track(duration: float, timings: list[dict], out_wav: Path) -> Path:
    """Synthesize punchy whoosh/pop scene-cut SFX directly with numpy (no external files!)."""
    import wave

    sr = 24000
    total = max(1, int(duration * sr))
    buf = np.zeros(total, dtype=np.float32)

    for st in timings:
        idx = st["index"]
        start_s = st["start"]
        pos = int(start_s * sr)
        if pos >= total:
            continue
        if idx == 0:
            # Scroll-stop bass drop + crisp pop on hook
            n = min(int(0.32 * sr), total - pos)
            t = np.linspace(0, n / sr, n, endpoint=False)
            freq = np.linspace(190, 58, n)
            sig = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 9.5) * 0.45
            buf[pos : pos + n] += sig
        else:
            # Snappy swipe/pop whoosh on every scene cut
            n = min(int(0.18 * sr), total - pos)
            t = np.linspace(0, n / sr, n, endpoint=False)
            noise = np.random.default_rng(idx + 63).uniform(-1, 1, n)
            env = np.sin(np.pi * np.linspace(0, 1, n)) ** 1.6
            pop = np.sin(2 * np.pi * np.linspace(520, 210, n) * t) * np.exp(-t * 18)
            buf[pos : pos + n] += (noise * env * 0.10 + pop * 0.28)

    buf = np.clip(buf, -0.9, 0.9)
    pcm = (buf * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def render_video(plan: dict, tts_data: dict, out_mp4: Path) -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    duration = tts_data["duration"]
    total_frames = max(1, int(math.ceil(duration * FPS)))
    env = tts_data["envelope"]
    timings = tts_data["scene_timings"]
    words = tts_data["words"]
    scenes = plan["scenes"]

    base_bgs = {k: _scene_gradient(_accent_for_kind(k)) for k in ("hook", "question", "concept", "answer", "trap", "warning", "cta")}
    particles = _make_particles(26)
    avatars = _load_avatars(max_size=520)
    avatar_list = list(avatars.values())

    f_tag = _load_font(30, bold=True)
    f_badge = _load_font(34, bold=True)
    f_heading = _load_font(62, bold=True)
    f_body = _load_font(40, bold=False)
    f_bullet = _load_font(38, bold=True)
    f_pill = _load_font(34, bold=True)
    f_cap = _load_caption_font(56, bold=True)
    f_cap_pop = _load_caption_font(64, bold=True)

    creator_tag = os.getenv("CREATOR_TAG", "AIR 63 • GATE CSE").strip() or "AIR 63 • GATE CSE"
    handle = os.getenv("CHANNEL_HANDLE", "@gatecse_air63").strip() or "@gatecse_air63"
    music = _find_music()
    sfx_wav = _generate_sfx_track(duration, timings, out_mp4.parent / "sfx.wav")
    ffmpeg = _get_ffmpeg()

    cmd = [
        ffmpeg,
        "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgba",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(tts_data["audio_path"]),
        "-i", str(sfx_wav),
    ]

    if music:
        cmd += [
            "-stream_loop", "-1",
            "-i", str(music),
            "-filter_complex",
            "[2:a]volume=0.55[sfx];[3:a]volume=0.08[bg];[1:a][sfx][bg]amix=inputs=3:duration=first:dropout_transition=2[aout]",
            "-map", "0:v",
            "-map", "[aout]",
        ]
    else:
        cmd += [
            "-filter_complex",
            "[2:a]volume=0.55[sfx];[1:a][sfx]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v",
            "-map", "[aout]",
        ]

    cmd += [
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for frame_idx in range(total_frames):
            t = frame_idx / FPS
            amp = env[frame_idx] if frame_idx < len(env) else 0.0

            # Active scene lookup
            sc_idx = len(timings) - 1
            for st in timings:
                if st["start"] <= t <= st["end"]:
                    sc_idx = st["index"]
                    break
            scene = scenes[sc_idx]
            st = timings[sc_idx]
            local_t = max(0.0, t - st["start"])
            scene_dur = max(0.5, st["duration"])
            enter = _ease_out(local_t / 0.30)
            accent = _accent_for_kind(scene["kind"])
            style = STYLES[sc_idx % len(STYLES)]

            # Subtle impact camera shake on warning/hook cuts
            shake_x = shake_y = 0
            if scene["kind"] in ("hook", "trap", "warning") and local_t < 0.22:
                decay = 1.0 - local_t / 0.22
                shake_x = int(math.sin(local_t * 95) * 14 * decay)
                shake_y = int(math.cos(local_t * 80) * 10 * decay)

            frame = base_bgs.get(scene["kind"], base_bgs["concept"]).copy()
            d = ImageDraw.Draw(frame)

            # Moving kinetic grid lines (scrolls smoothly upward)
            grid_step = 96
            scroll_y = int((t * 42) % grid_step)
            for gx in range(0, W, grid_step):
                d.line([(gx, 0), (gx, H)], fill=accent + (18,), width=1)
            for gy in range(-grid_step, H + grid_step, grid_step):
                y_pos = gy - scroll_y
                d.line([(0, y_pos), (W, y_pos)], fill=accent + (18,), width=1)

            # Floating glowing particles
            for pt in particles:
                py = (pt["y"] - t * pt["speed"]) % H
                px = pt["x"] + math.sin(t * 1.4 + pt["r"]) * 18
                rr = pt["r"] + amp * 2.5
                d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=accent + (pt["alpha"],))

            # Subtle edge glow pulsing with music/voice energy
            glow_a = int(35 + amp * 75)
            d.ellipse((W - 360, -180, W + 260, 440), outline=accent + (glow_a,), width=8)
            d.ellipse((-260, H - 520, 380, H + 120), outline=accent + (glow_a,), width=8)

            # Top progress bar
            prog = min(1.0, t / max(0.1, duration))
            d.rectangle((0, 0, W, 16), fill=(30, 41, 59, 255))
            d.rectangle((0, 0, int(W * prog), 16), fill=accent + (255,))

            # Creator pill header
            d.rounded_rectangle(
                (W // 2 - 225, 68, W // 2 + 225, 136),
                radius=34,
                fill=(12, 18, 36, 235),
                outline=accent + (235,),
                width=3,
            )
            bbox = d.textbbox((0, 0), creator_tag, font=f_tag)
            d.text(((W - (bbox[2] - bbox[0])) // 2, 84), creator_tag, font=f_tag, fill=TEXT_MAIN)

            # Main motion-graphics content card (slides/slams in with shake)
            slide_y = int((1.0 - enter) * 85)
            card_top = 196 + slide_y + shake_y
            card_bot = 1090 + slide_y + shake_y
            card_left = 60 + shake_x
            card_right = W - 60 + shake_x
            d.rounded_rectangle(
                (card_left, card_top, card_right, card_bot),
                radius=44,
                fill=CARD_BG,
                outline=accent + (210,),
                width=4,
            )

            # Scene badge
            badge = scene["badge"].upper()
            bb = d.textbbox((0, 0), badge, font=f_badge)
            bw = bb[2] - bb[0] + 64
            d.rounded_rectangle((card_left + 50, card_top + 44, card_left + 50 + bw, card_top + 110), radius=24, fill=accent + (255,))
            d.text((card_left + 82, card_top + 58), badge, font=f_badge, fill=(10, 16, 30))

            # Heading
            cy = card_top + 148
            for line in _wrap_text(scene["heading"], width=23):
                d.text((card_left + 50, cy), line, font=f_heading, fill=TEXT_MAIN)
                cy += 78

            # Body
            if scene["body"]:
                cy += 16
                for line in _wrap_text(scene["body"], width=36):
                    d.text((card_left + 50, cy), line, font=f_body, fill=TEXT_MUTED)
                    cy += 54

            # Staggered bullets / MCQ options
            if scene["bullets"]:
                cy += 24
                for bi, bullet in enumerate(scene["bullets"]):
                    appear_t = 0.22 + bi * 0.24
                    if local_t < appear_t:
                        continue
                    b_enter = _ease_out_back((local_t - appear_t) / 0.26)
                    bx = card_left + 50 + int((1 - b_enter) * 60)
                    bh = 84
                    d.rounded_rectangle(
                        (bx, cy, card_right - 50, cy + bh),
                        radius=22,
                        fill=(28, 39, 64, 245),
                        outline=accent + (155,),
                        width=3,
                    )
                    b_lines = _wrap_text(bullet, width=34)
                    d.text((bx + 28, cy + 19), b_lines[0], font=f_bullet, fill=TEXT_MAIN)
                    cy += bh + 18

            # Highlight pill
            if scene["highlight"]:
                pill = scene["highlight"]
                pb = d.textbbox((0, 0), pill, font=f_pill)
                pw = min(W - 220, pb[2] - pb[0] + 76)
                px = (W - pw) // 2 + shake_x
                py = card_bot - 112
                d.rounded_rectangle((px, py, px + pw, py + 72), radius=36, fill=accent + (44,), outline=accent + (245,), width=3)
                d.text(((W - (pb[2] - pb[0])) // 2 + shake_x, py + 16), pill, font=f_pill, fill=accent)

            # Interactive countdown bar on question scenes (drives comments & watch time!)
            if scene["kind"] == "question":
                rem = max(0.0, 1.0 - (local_t / max(0.5, scene_dur)))
                bar_l, bar_r = card_left + 50, card_right - 50
                bar_y = card_bot - 28
                d.rounded_rectangle((bar_l, bar_y, bar_r, bar_y + 14), radius=7, fill=(40, 52, 82, 255))
                d.rounded_rectangle((bar_l, bar_y, bar_l + int((bar_r - bar_l) * rem), bar_y + 14), radius=7, fill=ACCENT_YELLOW + (255,))

            # Subtle pulsing border glow synced to voice energy so the card always feels alive
            if amp > 0.25:
                d.rounded_rectangle(
                    (card_left - 4, card_top - 4, card_right + 4, card_bot + 4),
                    radius=48,
                    outline=accent + (int(45 + amp * 120),),
                    width=3,
                )

            # Subtle continuous Ken Burns micro-zoom across the scene so frames never feel static
            if scene_dur > 0.5:
                kb_scale = 1.0 + 0.032 * min(1.0, local_t / scene_dur)
                if kb_scale > 1.004:
                    nw, nh = int(W * kb_scale), int(H * kb_scale)
                    zoomed = frame.resize((nw, nh), Image.Resampling.BILINEAR)
                    ox = (nw - W) // 2
                    oy = (nh - H) // 2
                    frame = zoomed.crop((ox, oy, ox + W, oy + H))
                    d = ImageDraw.Draw(frame)

            # Flashy dynamic expression photo (rotates named pose or any extra photo you added!)
            photo = avatars.get(scene["pose"]) or avatar_list[sc_idx % len(avatar_list)]
            _draw_dynamic_photo(frame, photo, style, local_t, scene_dur, amp)

            # Flashy viral Reels-style floating captions (no box border, thick stroke + glowing active-word pill)
            chunk_words, active_i = _current_caption_chunk(words, t, window=3)
            if chunk_words:
                cap_y = 1150
                total_w = 0
                metrics = []
                for wi, cw in enumerate(chunk_words):
                    is_active = wi == active_i
                    f_use = f_cap_pop if is_active else f_cap
                    text_show = cw.upper() if is_active else cw
                    cb = d.textbbox((0, 0), text_show, font=f_use)
                    w_px = cb[2] - cb[0]
                    metrics.append((text_show, w_px, f_use, is_active))
                    total_w += w_px + 28
                total_w -= 28
                cx = (W - total_w) // 2
                pill_colors = [(192, 38, 211, 255), (250, 204, 21, 255), (14, 165, 233, 255), (249, 115, 22, 255)]
                active_pill = pill_colors[sc_idx % len(pill_colors)]
                for text_show, w_px, f_use, is_active in metrics:
                    if is_active:
                        # Subtle punchy pop bounce + bold colored highlight pill
                        pad_x, pad_y = 14, 8
                        d.rounded_rectangle(
                            (cx - pad_x, cap_y - 10 - pad_y, cx + w_px + pad_x, cap_y + 74),
                            radius=18,
                            fill=active_pill,
                        )
                        txt_color = (10, 14, 28) if active_pill[0] == 250 else TEXT_MAIN
                        d.text((cx, cap_y - 10), text_show, font=f_use, fill=txt_color, stroke_width=3, stroke_fill=(10, 14, 28))
                    else:
                        d.text((cx, cap_y + 4), text_show, font=f_use, fill=TEXT_MAIN, stroke_width=5, stroke_fill=(8, 12, 24))
                    cx += w_px + 28

            # Watermark handle
            hb = d.textbbox((0, 0), handle, font=f_tag)
            d.text(((W - (hb[2] - hb[0])) // 2, H - 72), handle, font=f_tag, fill=TEXT_MUTED)

            # Crisp 3-frame scene-cut flash for high-energy Reels feel
            if sc_idx > 0 and local_t < 0.10:
                flash_a = int((1.0 - local_t / 0.10) * 110)
                flash = Image.new("RGBA", (W, H), accent + (flash_a,))
                frame = Image.alpha_composite(frame, flash)

            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg failed (code {rc}):\n{stderr[-1200:]}")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()

    return out_mp4

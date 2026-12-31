"""Turn ONE photo (assets/me.jpg|png|jpeg|webp) into 6 flashy themed expression portraits.

Uses Gemini image editing (gemini-2.5-flash-image) when GEMINI_API_KEY is available
and quota permits. If Gemini image editing is unavailable (e.g. no key or free-tier
limit), falls back cleanly to stylized neon-rimmed Pillow sticker variants created
directly from your real photo so the pipeline never breaks.

Usage:
  python src/generate_avatar_pack.py            # generates missing poses from assets/me.*
  python src/generate_avatar_pack.py --force    # regenerates all 6 poses
"""
from __future__ import annotations

import argparse
import io
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
AVATAR_DIR = ASSETS_DIR / "avatar"
STAMP_FILE = AVATAR_DIR / ".generated_from_me"

POSES: dict[str, dict] = {
    "smug": {
        "prompt": (
            "Edit this portrait of the same person into a punchy YouTube Shorts sticker portrait. "
            "Keep the exact same face and identity. Give them a confident, friendly topper grin and "
            "a subtle thumbs-up or crossed-arms vibe. Dramatic golden-yellow rim lighting against a "
            "clean dark navy studio background, sharp contrast, crisp modern creator thumbnail style. "
            "No text, no watermarks."
        ),
        "accent": (250, 204, 21),
        "crop": (0.0, 0.0, 1.0, 0.96),
        "tilt": -3.0,
        "contrast": 1.18,
        "color": 1.12,
        "tag": "AIR 63",
    },
    "thinking": {
        "prompt": (
            "Edit this portrait of the same person into an expressive quiz-hook YouTube Shorts portrait. "
            "Keep the exact same face and identity. Pose them with a curious, thinking expression "
            "(raised eyebrow, hand near chin). Electric violet-purple rim lighting on a clean dark slate "
            "background, high-contrast studio look. No text, no watermarks."
        ),
        "accent": (167, 139, 250),
        "crop": (0.04, 0.0, 0.96, 0.92),
        "tilt": 4.0,
        "contrast": 1.16,
        "color": 1.05,
        "tag": "HMM?",
    },
    "pointing": {
        "prompt": (
            "Edit this portrait of the same person into an energetic explainer YouTube Shorts portrait. "
            "Keep the exact same face and identity. Excited, clear teaching smile with one hand pointing "
            "upward as if revealing a secret formula. Bright emerald-cyan rim lighting on a clean dark "
            "navy background, vibrant creator thumbnail lighting. No text, no watermarks."
        ),
        "accent": (52, 211, 153),
        "crop": (0.02, 0.0, 0.98, 0.95),
        "tilt": -2.5,
        "contrast": 1.2,
        "color": 1.18,
        "tag": "KEY!",
    },
    "warning": {
        "prompt": (
            "Edit this portrait of the same person into a dramatic 'WAIT / STOP!' warning YouTube Shorts portrait. "
            "Keep the exact same face and identity. Surprised, intense alert expression warning students "
            "about an exam trap. Vivid orange-red rim lighting on a clean dark charcoal background, "
            "dramatic contrast. No text, no watermarks."
        ),
        "accent": (251, 146, 60),
        "crop": (0.06, 0.0, 0.94, 0.90),
        "tilt": 3.5,
        "contrast": 1.25,
        "color": 1.15,
        "tag": "TRAP!",
    },
    "talking": {
        "prompt": (
            "Edit this portrait of the same person into an engaging talking-head YouTube Shorts portrait. "
            "Keep the exact same face and identity. Warm energetic smile, slightly leaning forward as if "
            "sharing a quick tip with a friend. Crisp electric cyan rim lighting on a dark blue studio "
            "background, high-definition creator look. No text, no watermarks."
        ),
        "accent": (56, 189, 248),
        "crop": (0.0, 0.02, 1.0, 0.98),
        "tilt": -1.5,
        "contrast": 1.15,
        "color": 1.14,
        "tag": "TIP",
    },
    "neutral": {
        "prompt": (
            "Edit this portrait of the same person into a clean, sharp hero portrait for a tech/education "
            "YouTube Shorts channel. Keep the exact same face and identity. Calm confident smile, "
            "subtle cool blue studio rim lighting, clean dark navy background. No text, no watermarks."
        ),
        "accent": (96, 165, 250),
        "crop": (0.0, 0.0, 1.0, 1.0),
        "tilt": 0.0,
        "contrast": 1.12,
        "color": 1.08,
        "tag": "GATE",
    },
}


def find_source_photo() -> Path | None:
    """Locate assets/me.(jpg|jpeg|png|webp) or assets/avatar/me.* if dropped there."""
    for folder in (ASSETS_DIR, AVATAR_DIR):
        for ext in ("jpg", "jpeg", "png", "webp"):
            p = folder / f"me.{ext}"
            if p.exists():
                return p
    return None


def _stylize_with_pillow(src_img: Image.Image, cfg: dict, size: int = 720) -> Image.Image:
    """Zero-cost stylized sticker variant directly from your real photo."""
    img = ImageOps.exif_transpose(src_img).convert("RGB")
    w, h = img.size
    cx0, cy0, cx1, cy1 = cfg["crop"]
    box = (int(w * cx0), int(h * cy0), int(w * cx1), int(h * cy1))
    cropped = img.crop(box)

    # Fit cleanly into square portrait
    portrait = ImageOps.fit(cropped, (size - 80, size - 80), method=Image.Resampling.LANCZOS, centering=(0.5, 0.35))
    portrait = ImageEnhance.Contrast(portrait).enhance(cfg["contrast"])
    portrait = ImageEnhance.Color(portrait).enhance(cfg["color"])
    portrait = ImageEnhance.Sharpness(portrait).enhance(1.18)

    # Subtle tinted rim glow blend on edges
    accent = cfg["accent"]
    tint = Image.new("RGB", portrait.size, accent)
    portrait = Image.blend(portrait, tint, 0.08)

    # Rounded sticker mask
    mask = Image.new("L", portrait.size, 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, portrait.size[0], portrait.size[1]), radius=58, fill=255)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    # Outer neon glow shadow
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle((30, 30, size - 30, size - 30), radius=64, fill=accent + (115,))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(glow)

    # Crisp dark border + neon outline + portrait
    cd = ImageDraw.Draw(canvas)
    cd.rounded_rectangle((34, 34, size - 34, size - 34), radius=62, fill=(10, 16, 30, 255), outline=accent + (255,), width=10)
    canvas.paste(portrait, (40, 40), mask)
    return canvas


def _edit_with_gemini(client, model_name: str, src_img: Image.Image, prompt: str) -> Image.Image | None:
    """Ask Gemini image-editing model to restyle the user's photo with a new expression."""
    from google.genai import types

    response = client.models.generate_content(
        model=model_name,
        contents=[prompt, src_img],
        config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
    )
    for part in getattr(response, "candidates", [None])[0].content.parts:
        inline = getattr(part, "inline_data", None)
        if inline and getattr(inline, "data", None):
            return Image.open(io.BytesIO(inline.data)).convert("RGBA")
    return None


def _frame_gemini_portrait(img: Image.Image, accent: tuple[int, int, int], size: int = 720) -> Image.Image:
    """Frame a Gemini-edited portrait into a crisp neon-rimmed rounded sticker."""
    inner = ImageOps.fit(img.convert("RGB"), (size - 80, size - 80), method=Image.Resampling.LANCZOS, centering=(0.5, 0.3))
    mask = Image.new("L", inner.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, inner.size[0], inner.size[1]), radius=58, fill=255)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle((30, 30, size - 30, size - 30), radius=64, fill=accent + (120,))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(glow)

    ImageDraw.Draw(canvas).rounded_rectangle(
        (34, 34, size - 34, size - 34), radius=62, fill=(10, 16, 30, 255), outline=accent + (255,), width=10
    )
    canvas.paste(inner, (40, 40), mask)
    return canvas


def generate_pack(force: bool = False) -> bool:
    """Generate assets/avatar/*.png from assets/me.*. Returns True if generated/updated."""
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    src = find_source_photo()
    if src is None:
        print(f"[Avatar] No assets/me.(jpg|jpeg|png|webp) found. Keeping existing images in {AVATAR_DIR}.")
        return False

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    already_ai_edited = False
    if STAMP_FILE.exists():
        stamp_txt = STAMP_FILE.read_text(encoding="utf-8", errors="ignore")
        already_ai_edited = "gemini_edits=0" not in stamp_txt

    if not force and STAMP_FILE.exists() and (already_ai_edited or not api_key):
        print("[Avatar] Expression pack already generated from assets/me.* (use --force to regenerate).")
        return False

    if not force and STAMP_FILE.exists() and not already_ai_edited and api_key:
        print("[Avatar] Upgrading Pillow fallback stickers to real Gemini AI-edited expressions...")

    src_img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    img_model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip() or "gemini-2.5-flash-image"

    client = None
    if api_key:
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
        except Exception as exc:
            print(f"[Avatar] Could not initialize Gemini client ({exc}); using Pillow neon-sticker fallback.")

    used_gemini = 0
    for name, cfg in POSES.items():
        out_path = AVATAR_DIR / f"{name}.png"
        generated = None
        if client is not None:
            try:
                print(f"[Avatar] Editing '{name}' expression via {img_model}...")
                raw = _edit_with_gemini(client, img_model, src_img, cfg["prompt"])
                if raw is not None:
                    generated = _frame_gemini_portrait(raw, cfg["accent"])
                    used_gemini += 1
            except Exception as exc:
                print(f"[Avatar] Gemini edit failed for '{name}' ({exc}); using stylized real-photo fallback.")

        if generated is None:
            generated = _stylize_with_pillow(src_img, cfg)

        generated.save(out_path)
        print(f"[Avatar] Saved {out_path}")

    STAMP_FILE.write_text(f"source={src.name}\ngemini_edits={used_gemini}\n", encoding="utf-8")
    print(f"[Avatar] Done! Generated {len(POSES)} themed expression photos ({used_gemini} via Gemini AI).")
    return True


def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Create 6 themed expression photos from assets/me.*")
    parser.add_argument("--force", action="store_true", help="Regenerate all 6 poses even if already created")
    args = parser.parse_args()
    generate_pack(force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

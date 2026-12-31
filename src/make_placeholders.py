"""Generate crisp placeholder pose-pack avatar PNGs for immediate testing.

Replace the generated PNGs in assets/avatar/ with transparent-background photos
of your own face (same filenames) to make the avatar look like you!
"""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
AVATAR_DIR = ROOT / "assets" / "avatar"

POSES = {
    "neutral": {"bg": (56, 189, 248, 255), "mouth": "flat", "brows": "normal", "badge": "AIR 63"},
    "talking": {"bg": (34, 211, 238, 255), "mouth": "open", "brows": "up", "badge": "SPEAK"},
    "thinking": {"bg": (167, 139, 250, 255), "mouth": "side", "brows": "think", "badge": "HMM?"},
    "pointing": {"bg": (52, 211, 153, 255), "mouth": "smile", "brows": "up", "badge": "KEY"},
    "warning": {"bg": (251, 146, 60, 255), "mouth": "wow", "brows": "alert", "badge": "TRAP!"},
    "smug": {"bg": (250, 204, 21, 255), "mouth": "grin", "brows": "normal", "badge": "PRO"},
}


def draw_pose(name: str, cfg: dict) -> Image.Image:
    size = 640
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Outer glow ring
    d.ellipse((40, 40, size - 40, size - 40), fill=(15, 23, 42, 235), outline=cfg["bg"], width=16)

    # Shoulders / hoodie silhouette
    d.rounded_rectangle((140, 430, 500, 620), radius=90, fill=(30, 41, 59, 255), outline=cfg["bg"], width=6)

    # Head
    d.ellipse((205, 165, 435, 405), fill=(241, 205, 178, 255), outline=(15, 23, 42, 255), width=6)

    # Hair
    d.pieslice((198, 135, 442, 330), start=180, end=360, fill=(24, 24, 27, 255))

    # Eyes
    eye_y = 270
    d.ellipse((260, eye_y - 12, 286, eye_y + 14), fill=(15, 23, 42, 255))
    d.ellipse((354, eye_y - 12, 380, eye_y + 14), fill=(15, 23, 42, 255))
    d.ellipse((266, eye_y - 8, 274, eye_y), fill=(255, 255, 255, 255))
    d.ellipse((360, eye_y - 8, 368, eye_y), fill=(255, 255, 255, 255))

    # Eyebrows
    b = cfg["brows"]
    if b == "up":
        d.line((250, 236, 294, 232), fill=(24, 24, 27, 255), width=8)
        d.line((346, 232, 390, 236), fill=(24, 24, 27, 255), width=8)
    elif b == "think":
        d.line((250, 248, 294, 242), fill=(24, 24, 27, 255), width=8)
        d.line((346, 230, 390, 238), fill=(24, 24, 27, 255), width=8)
    elif b == "alert":
        d.line((250, 232, 294, 246), fill=(24, 24, 27, 255), width=8)
        d.line((346, 246, 390, 232), fill=(24, 24, 27, 255), width=8)
    else:
        d.line((250, 242, 294, 242), fill=(24, 24, 27, 255), width=8)
        d.line((346, 242, 390, 242), fill=(24, 24, 27, 255), width=8)

    # Mouth
    m = cfg["mouth"]
    if m == "open":
        d.ellipse((288, 326, 352, 368), fill=(127, 29, 29, 255), outline=(15, 23, 42, 255), width=4)
        d.pieslice((298, 344, 342, 366), start=180, end=360, fill=(248, 113, 113, 255))
    elif m == "smile":
        d.arc((278, 312, 362, 362), start=15, end=165, fill=(15, 23, 42, 255), width=8)
    elif m == "grin":
        d.pieslice((278, 322, 362, 370), start=0, end=180, fill=(255, 255, 255, 255), outline=(15, 23, 42, 255), width=5)
    elif m == "wow":
        d.ellipse((300, 328, 340, 368), fill=(127, 29, 29, 255), outline=(15, 23, 42, 255), width=5)
    elif m == "side":
        d.line((290, 344, 348, 336), fill=(15, 23, 42, 255), width=7)
    else:
        d.line((292, 342, 348, 342), fill=(15, 23, 42, 255), width=7)

    # Small label pill on hoodie
    d.rounded_rectangle((240, 495, 400, 545), radius=24, fill=cfg["bg"])
    return img


def main() -> None:
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    for name, cfg in POSES.items():
        out = AVATAR_DIR / f"{name}.png"
        if not out.exists():
            draw_pose(name, cfg).save(out)
            print(f"Created placeholder: {out}")
        else:
            print(f"Exists (skipping): {out}")


if __name__ == "__main__":
    main()

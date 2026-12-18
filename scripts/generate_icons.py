"""Generate real PNG PWA icons (192x192 and 512x512) with Pillow.

Run: .venv\\Scripts\\python.exe scripts\\generate_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "src" / "auratracer_companion" / "web" / "icons"

PAPER = (247, 243, 234, 255)
INK = (28, 26, 23, 255)
INK_SOFT = (92, 84, 72, 255)
VERMILION = (178, 58, 43, 255)
GOLD = (201, 150, 60, 255)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _draw_icon(size: int) -> Image.Image:
    scale = 4
    S = size * scale
    img = Image.new("RGBA", (S, S), PAPER)
    d = ImageDraw.Draw(img)

    # Paper border + broadsheet frame
    margin = int(S * 0.06)
    d.rounded_rectangle(
        [margin, margin, S - margin, S - margin],
        radius=int(S * 0.14),
        fill=(251, 248, 241, 255),
        outline=INK,
        width=max(2, int(S * 0.012)),
    )

    # Masthead rule lines (editorial broadsheet feel)
    line_x0 = int(S * 0.16)
    line_x1 = int(S * 0.84)
    for i, frac in enumerate((0.205, 0.235)):
        y = int(S * frac)
        d.line([line_x0, y, line_x1, y], fill=INK, width=max(2, int(S * 0.010)))

    # Vermilion seal block in the centre with 伴 character (or abstract mark)
    seal_box = [int(S * 0.22), int(S * 0.29), int(S * 0.78), int(S * 0.71)]
    d.rounded_rectangle(seal_box, radius=int(S * 0.07), fill=VERMILION)
    d.rounded_rectangle(
        [seal_box[0] + int(S * 0.035), seal_box[1] + int(S * 0.035),
         seal_box[2] - int(S * 0.035), seal_box[3] - int(S * 0.035)],
        radius=int(S * 0.045),
        outline=(255, 240, 225, 210),
        width=max(2, int(S * 0.008)),
    )
    font = _load_font(int(S * 0.30))
    glyph = "伴"
    bbox = d.textbbox((0, 0), glyph, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if tw <= 0 or tw > (seal_box[2] - seal_box[0]) * 0.8:
        # Abstract fallback: an open book / reading lines
        cx = S // 2
        cy = int(S * 0.5)
        d.line([cx - int(S * 0.10), cy - int(S * 0.09), cx, cy], fill=PAPER, width=int(S * 0.035))
        d.line([cx, cy, cx + int(S * 0.10), cy - int(S * 0.09)], fill=PAPER, width=int(S * 0.035))
        d.line([cx, cy, cx, cy + int(S * 0.09)], fill=PAPER, width=int(S * 0.035))
    else:
        tx = (seal_box[0] + seal_box[2]) // 2 - (bbox[0] + tw // 2)
        ty = (seal_box[1] + seal_box[3]) // 2 - (bbox[1] + th // 2)
        d.text((tx, ty), glyph, font=font, fill=(255, 246, 235, 255))

    # Bottom editorial columns (ink + gold highlight)
    y1 = int(S * 0.78)
    d.line([line_x0, y1, line_x1, y1], fill=INK, width=max(2, int(S * 0.010)))
    d.line([line_x0, int(S * 0.825), int(S * 0.55), int(S * 0.825)],
           fill=INK_SOFT, width=max(2, int(S * 0.009)))
    d.rounded_rectangle(
        [int(S * 0.60), int(S * 0.805), int(S * 0.84), int(S * 0.848)],
        radius=int(S * 0.015),
        fill=GOLD,
    )

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        icon = _draw_icon(size)
        path = OUT_DIR / f"icon-{size}.png"
        icon.save(path, format="PNG", optimize=True)
        print(f"wrote {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

from __future__ import annotations

from pathlib import Path
import sys
from PIL import Image, ImageDraw


if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

ASSETS_DIR = BASE_DIR / "assets"
LOGO_ICO_PATH = ASSETS_DIR / "logo.ico"
LOGO_PNG_PATH = ASSETS_DIR / "logo.png"
LOGO_SVG_PATH = ASSETS_DIR / "logo.svg"


LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" fill="none">
  <defs>
    <linearGradient id="bg" x1="20" y1="12" x2="236" y2="244" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2563EB"/>
      <stop offset="100%" stop-color="#1E3A8A"/>
    </linearGradient>
  </defs>
  <rect x="12" y="12" width="232" height="232" rx="56" fill="url(#bg)"/>
  <!-- Minimalist vertical signpost line -->
  <rect x="58" y="64" width="20" height="128" rx="10" fill="#FFFFFF" fill-opacity="0.92"/>
  <!-- Minimalist thick directional arrow (wayfinding sign) -->
  <path d="M98 118 H178 M142 78 L184 118 L142 158" stroke="#FFFFFF" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/>
  <!-- Subtle horizontal bar underneath representing audience text -->
  <rect x="96" y="172" width="76" height="16" rx="8" fill="#FFFFFF" fill-opacity="0.48"/>
</svg>
"""


def _draw_capsule(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, radius: float, fill: tuple[int, int, int, int]) -> None:
    dx = x1 - x0
    dy = y1 - y0
    steps = max(16, int((dx**2 + dy**2) ** 0.5 / 2))
    r = radius
    for i in range(steps + 1):
        t = i / steps
        cx = x0 + dx * t
        cy = y0 + dy * t
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)


def render_logo_image(size: int = 256) -> Image.Image:
    """Renders a crisp, minimalist wayfinding signpost + arrow logo at the requested square size."""
    ss = max(512, size * 4)
    img = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))

    # Diagonal-like gradient rounded squircle background
    pad = int(ss * 0.047)
    rad = int(ss * 0.22)

    grad = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    c_top = (37, 99, 235)   # #2563EB
    c_bot = (30, 58, 138)   # #1E3A8A
    span = max(1, ss - 2 * pad)
    for y in range(pad, ss - pad):
        t = (y - pad) / span
        r = int(c_top[0] + (c_bot[0] - c_top[0]) * t)
        g = int(c_top[1] + (c_bot[1] - c_top[1]) * t)
        b = int(c_top[2] + (c_bot[2] - c_top[2]) * t)
        gdraw.line([(pad, y), (ss - pad, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (ss, ss), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([pad, pad, ss - pad, ss - pad], radius=rad, fill=255)
    img.paste(grad, (0, 0), mask)

    draw = ImageDraw.Draw(img)

    # 1. Minimalist vertical post on the left
    post_x0 = int(ss * 0.225)
    post_x1 = int(ss * 0.302)
    post_y0 = int(ss * 0.25)
    post_y1 = int(ss * 0.75)
    draw.rounded_rectangle(
        [post_x0, post_y0, post_x1, post_y1],
        radius=(post_x1 - post_x0) // 2,
        fill=(255, 255, 255, 240),
    )

    # 2. Clean rounded-cap stroke arrow pointing right (modern minimalist wayfinding look)
    stroke_r = ss * 0.046
    arrow_y = ss * 0.455
    shaft_start_x = ss * 0.395
    tip_x = ss * 0.745
    wing_x = ss * 0.585
    wing_dy = ss * 0.155
    white = (255, 255, 255, 255)

    _draw_capsule(draw, shaft_start_x, arrow_y, tip_x, arrow_y, stroke_r, white)
    _draw_capsule(draw, wing_x, arrow_y - wing_dy, tip_x, arrow_y, stroke_r, white)
    _draw_capsule(draw, wing_x, arrow_y + wing_dy, tip_x, arrow_y, stroke_r, white)

    # 3. Subtle rounded bar underneath (minimalist nod to label/room text)
    bar_x0 = int(ss * 0.375)
    bar_x1 = int(ss * 0.69)
    bar_y0 = int(ss * 0.688)
    bar_y1 = int(ss * 0.75)
    draw.rounded_rectangle(
        [bar_x0, bar_y0, bar_x1, bar_y1],
        radius=(bar_y1 - bar_y0) // 2,
        fill=(255, 255, 255, 130),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def ensure_logo_assets(out_dir: Path | None = None) -> tuple[Path, Path, Path]:
    target = out_dir or ASSETS_DIR
    svg_path = target / "logo.svg"
    png_path = target / "logo.png"
    ico_path = target / "logo.ico"
    if out_dir is None and svg_path.exists() and png_path.exists() and ico_path.exists():
        return svg_path, png_path, ico_path

    target.mkdir(parents=True, exist_ok=True)

    svg_path.write_text(LOGO_SVG.strip() + "\n", encoding="utf-8")

    img_256 = render_logo_image(256)
    img_256.save(png_path, format="PNG")
    img_256.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
    )
    return svg_path, png_path, ico_path


if __name__ == "__main__":
    svg, png, ico = ensure_logo_assets()
    print(f"Generated: {svg}, {png}, {ico}")

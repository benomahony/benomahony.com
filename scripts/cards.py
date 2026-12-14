# /// script
# requires-python = ">=3.13"
# dependencies = ["pillow>=11"]
# ///
"""Render a social card for every blog post into assets/cards/<slug>.png.

Run before `zine` or `zine release`:

    uv run scripts/cards.py
"""

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from search.frontmatter import front_matter

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "blog"
OUT = ROOT / "assets" / "cards"
FONTS = Path(__file__).resolve().parent / "fonts"
LOGO = ROOT / "assets" / "favicon.svg"

WIDTH, HEIGHT = 1200, 630
MARGIN = 80
BACKGROUND = "#111318"
ACCENT = "#4f46e5"
ACCENT_SOFT = "#a5b4fc"
TEXT = "#f3f4f6"
MUTED = "#a6abb4"

TITLE_SIZES = (72, 64, 56)
TITLE_MAX_LINES = 3
TITLE_WIDTH = 920
LOGO_SCALE = 8


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS / f"Inter-{weight}.ttf"
    assert path.is_file(), f"Inter {weight} is not bundled at {path}"
    assert 0 < size <= HEIGHT, f"a {size}px font cannot fit on a {HEIGHT}px card"
    return ImageFont.truetype(path, size)


def wrap(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont) -> list[str]:
    assert text.strip(), f"a card title needs words to wrap, got {text!r}"
    lines: list[str] = []
    for word in text.split():
        candidate = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(candidate, font=face) <= TITLE_WIDTH:
            lines[-1] = candidate
        else:
            lines.append(word)
    assert " ".join(lines) == " ".join(text.split()), f"wrapping lost or reordered words: {lines}"
    return lines


def draw_logo(draw: ImageDraw.ImageDraw) -> None:
    """Redraw the pixel-art BO'M mark from the favicon at card scale."""
    svg = LOGO.read_text()
    glyphs = svg[svg.index('<g fill="#a5b4fc">') :]
    pixels = re.findall(r'<rect x="(\d+)" y="(\d+)"', glyphs)
    assert pixels, f"the favicon's mark has no pixels to draw: {LOGO}"
    assert all(int(x) >= 1 and int(y) >= 5 for x, y in pixels), (
        f"the mark starts at x=1, y=5 in the favicon: {pixels}"
    )
    for x, y in pixels:
        left = MARGIN + (int(x) - 1) * LOGO_SCALE
        top = 60 + (int(y) - 5) * LOGO_SCALE
        draw.rectangle((left, top, left + LOGO_SCALE - 1, top + LOGO_SCALE - 1), fill=ACCENT_SOFT)


def render(title: str) -> Image.Image:
    assert title.strip(), f"a card needs a title, got {title!r}"
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 9), fill=ACCENT)
    draw_logo(draw)

    for size in TITLE_SIZES:
        face = font("SemiBold", size)
        lines = wrap(draw, title, face)
        if len(lines) <= TITLE_MAX_LINES:
            break
    assert len(lines) <= TITLE_MAX_LINES, (
        f"{title!r} needs {len(lines)} lines even at {size}px, past {TITLE_MAX_LINES}"
    )
    line_height = round(size * 1.25)
    top = 315 - line_height * len(lines) // 2
    for i, line in enumerate(lines):
        draw.text((MARGIN, top + i * line_height), line, font=face, fill=TEXT)

    draw.text(
        (MARGIN, 552), "Ben O'Mahony", font=font("SemiBold", 26), fill=ACCENT_SOFT, anchor="lm"
    )
    draw.text(
        (WIDTH - MARGIN, 552), "benomahony.com", font=font("Regular", 26), fill=MUTED, anchor="rm"
    )
    return image


def main() -> None:
    assert POSTS.is_dir(), f"posts are read from {POSTS}, which is missing"
    OUT.mkdir(parents=True, exist_ok=True)
    rendered = 0
    for post in sorted(POSTS.glob("*.smd")):
        meta = front_matter(post.read_text())
        if meta.get("layout") != "post.shtml":
            continue
        render(meta["title"]).save(OUT / f"{post.stem}.png", optimize=True)
        print(f"assets/cards/{post.stem}.png")
        rendered += 1
    assert rendered > 0, f"no post in {POSTS} uses post.shtml, so no cards were made"


if __name__ == "__main__":
    main()

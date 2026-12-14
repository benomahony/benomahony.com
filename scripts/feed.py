# /// script
# requires-python = ">=3.13"
# dependencies = ["matplotlib>=3.10"]
# ///
"""Make the blog's RSS feed readable in feed readers and email.

Run after `zine release`:

    uv run scripts/feed.py

KaTeX and <video> only work in a browser. In every post with `.math = true`,
each formula becomes a PNG with its LaTeX as alt text, and every video becomes
a poster image linking to the post. A video's poster is a PNG of the same name
in assets/, so assets/queueing-cliff.png is the poster for queueing-cliff.mp4.
"""

import hashlib
import html
import io
import re
import struct
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlparse

from matplotlib import mathtext, rc_context
from matplotlib.font_manager import FontProperties
from search.frontmatter import has_math

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "blog"
ASSETS = ROOT / "assets"
PUBLIC = ROOT / "public"
DPI = 192
CSS_DPI = 96
POSTER_WIDTH = 600

CODE = re.compile(r"(<pre\b.*?</pre>|<code\b.*?</code>)", re.S)
DISPLAY = re.compile(r"\$\$(.+?)\$\$", re.S)
INLINE = re.compile(r"\$(.+?)\$")
VIDEO = re.compile(r'<video\b[^>]*>\s*<source src="([^"]+)"[^>]*>\s*</video>', re.S)
PNG = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class Image:
    url: str
    width: int
    height: int


Renderer = Callable[[str, bool], Image]
Poster = Callable[[str], Image]


def image_tag(image: Image, alt: str, style: str) -> str:
    assert image.width > 0 and image.height > 0, f"{image.url} has no size: {image}"
    assert alt.strip(), f"{image.url} needs alt text for readers without images"
    return (
        f'<img src="{image.url}" alt="{html.escape(alt)}" '
        f'width="{image.width}" height="{image.height}" style="{style}">'
    )


def formula(found: re.Match[str], render: Renderer, display: bool) -> str:
    tex = html.unescape(found[1]).strip()
    assert tex, f"empty formula at {found.span()} in {found.string[:80]!r}"
    assert "$" not in tex, f"formula {tex!r} swallowed a neighbouring $"
    style = "display:block;margin:1em auto" if display else "vertical-align:middle"
    return image_tag(render(tex, display), tex, style)


def replace_math(text: str, render: Renderer) -> str:
    assert text is not None, "description text must exist"
    assert callable(render), f"renderer must be callable, got {render!r}"
    parts = CODE.split(text)
    for index in range(0, len(parts), 2):
        prose = DISPLAY.sub(partial(formula, render=render, display=True), parts[index])
        parts[index] = INLINE.sub(partial(formula, render=render, display=False), prose)
    return "".join(parts)


def video_poster(found: re.Match[str], link: str, poster: Poster) -> str:
    assert link.startswith("http"), f"poster must link to the post, got {link!r}"
    assert found[1], f"video without a source in {found[0]!r}"
    image = image_tag(
        poster(found[1]), "Animation: watch it on the blog", "max-width:100%;height:auto"
    )
    return f'<a href="{link}">{image}</a>'


def replace_videos(text: str, link: str, poster: Poster) -> str:
    assert text is not None, "description text must exist"
    assert callable(poster), f"poster source must be callable, got {poster!r}"
    return VIDEO.sub(partial(video_poster, link=link, poster=poster), text)


def png_size(data: bytes) -> tuple[int, int]:
    assert data.startswith(PNG), f"expected a PNG, got bytes starting {data[:8]!r}"
    assert len(data) >= 24, f"PNG of {len(data)} bytes is too short to hold its size"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


@dataclass(frozen=True)
class FeedFolder:
    out: Path
    base: str

    def save(self, data: bytes, kind: str, name: str) -> str:
        assert self.base.endswith("/"), f"site URL must end in /, got {self.base!r}"
        assert kind in ("math", "posters"), f"feed images are math or posters, got {kind!r}"
        if name != PurePosixPath(name).name or name.startswith(".") or "\\" in name:
            raise ValueError(
                f"feed image {name!r} must be a bare file name inside {self.out / kind}"
            )
        folder = (self.out / kind).resolve()
        path = (folder / name).resolve()
        if path.parent != folder:
            raise ValueError(f"feed image {name!r} resolves to {path}, outside {folder}")
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return urljoin(self.base, f"feed/{kind}/{name}")


def render_math(tex: str, display: bool, folder: FeedFolder) -> Image:
    assert tex.strip(), "cannot render an empty formula"
    assert folder.out.name, f"output folder {folder.out} must be named"
    buffer = io.BytesIO()
    size = 16 if display else 12
    source = re.sub(r"\\frac\b", r"\\dfrac", tex) if display else tex
    with rc_context({"mathtext.fontset": "cm"}):
        mathtext.math_to_image(
            f"${source}$", buffer, prop=FontProperties(size=size), dpi=DPI, format="png"
        )
    data = buffer.getvalue()
    name = hashlib.sha256(f"{display}:{tex}".encode()).hexdigest()[:16]
    width, height = png_size(data)
    url = folder.save(data, "math", f"{name}.png")
    return Image(url, width * CSS_DPI // DPI, height * CSS_DPI // DPI)


def load_poster(src: str, assets: Path, folder: FeedFolder) -> Image:
    assert src.endswith(".mp4"), f"only MP4 videos are supported, got {src!r}"
    assert assets.is_dir(), f"assets folder {assets} does not exist"
    source = assets / PurePosixPath(urlparse(src).path).with_suffix(".png").name
    if not source.is_file():
        raise FileNotFoundError(f"video {src} needs a poster at {source} for the feed")
    data = source.read_bytes()
    width, height = png_size(data)
    url = folder.save(data, "posters", source.name)
    return Image(url, POSTER_WIDTH, height * POSTER_WIDTH // width)


def is_math_post(link: str, base: str, posts: Path) -> bool:
    assert base.endswith("/"), f"site URL must end in /, got {base!r}"
    assert posts.is_dir(), f"posts folder {posts} does not exist"
    url = urlparse(link)
    parts = PurePosixPath(url.path).parts
    if url.netloc != urlparse(base).netloc or parts[:2] != ("/", "blog") or len(parts) != 3:
        return False
    source = posts / f"{parts[2]}.smd"
    if not source.is_file():
        raise FileNotFoundError(f"feed item {link} has no source post at {source}")
    return has_math(source.read_text("utf-8"))


def process(feed: Path, posts: Path, assets: Path, out: Path) -> int:
    assert feed.is_file(), f"no feed at {feed}: run `zine release` first"
    assert posts.is_dir(), f"posts folder {posts} does not exist"
    tree = ET.parse(feed)
    channel = tree.getroot().find("channel")
    assert channel is not None, f"{feed} has no <channel>"
    base = channel.findtext("link", "").rstrip("/") + "/"
    folder = FeedFolder(out, base)
    render = partial(render_math, folder=folder)
    poster = partial(load_poster, assets=assets, folder=folder)
    changed = 0
    for item in channel.iter("item"):
        description, link = item.find("description"), item.findtext("link", "")
        assert description is not None, f"feed item {link} has no description"
        before = description.text or ""
        text = replace_math(before, render) if is_math_post(link, base, posts) else before
        description.text = replace_videos(text, link, poster)
        changed += description.text != before
    tree.write(feed, encoding="utf-8")
    return changed


if __name__ == "__main__":
    count = process(PUBLIC / "blog" / "index.xml", POSTS, ASSETS, PUBLIC / "feed")
    print(f"Rewrote {count} feed items for email and feed readers")

"""Test that the RSS feed reads properly outside a browser."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from feed import (
    CODE,
    DISPLAY,
    INLINE,
    FeedFolder,
    Image,
    process,
    render_math,
    replace_math,
    replace_videos,
)
from search.frontmatter import has_math

ROOT = Path(__file__).parent.parent
PNG = b"\x89PNG\r\n\x1a\n"


class RecordingRenderer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bool]] = []

    def __call__(self, tex: str, display: bool) -> Image:
        self.calls.append((tex, display))
        return Image(f"https://example.com/{len(self.calls)}.png", 20, 10)


def poster(src: str) -> Image:
    return Image(src.replace(".mp4", ".png"), 600, 338)


def test_display_and_inline_math_become_images():
    render = RecordingRenderer()
    out = replace_math("<p>$$L = \\lambda W$$</p><p>$L$ is jobs.</p>", render)
    assert render.calls == [("L = \\lambda W", True), ("L", False)], render.calls
    assert "$" not in out, f"LaTeX left in the feed: {out}"
    assert 'alt="L = \\lambda W"' in out, f"display formula lost its alt text: {out}"


def test_math_inside_code_is_left_alone():
    render = RecordingRenderer()
    text = "<p><code>echo $HOME $PATH</code></p><pre><code>$x$</code></pre>"
    assert replace_math(text, render) == text, "code is not maths"
    assert render.calls == [], f"rendered code as maths: {render.calls}"


def test_escaped_html_in_math_is_rendered_unescaped():
    render = RecordingRenderer()
    out = replace_math("<p>$\\rho &lt; 0.7$</p>", render)
    assert render.calls == [("\\rho < 0.7", False)], render.calls
    assert 'alt="\\rho &lt; 0.7"' in out, f"alt text must stay escaped HTML: {out}"


def test_video_becomes_poster_linking_to_post():
    text = '<p><video loop autoplay muted controls>\n<source src="https://example.com/a.mp4">\n</video></p>'
    out = replace_videos(text, "https://example.com/blog/post/", poster)
    assert "<video" not in out, f"email clients cannot play video: {out}"
    assert out.startswith(
        '<p><a href="https://example.com/blog/post/"><img src="https://example.com/a.png"'
    ), out


def test_render_math_writes_png_named_by_content(tmp_path: Path):
    first = render_math("\\frac{1}{6}", True, folder=FeedFolder(tmp_path, "https://example.com/"))
    again = render_math("\\frac{1}{6}", True, folder=FeedFolder(tmp_path, "https://example.com/"))
    name = first.url.removeprefix("https://example.com/feed/math/")
    assert first == again, "the same formula must reuse the same image"
    data = (tmp_path / "math" / name).read_bytes()
    assert data.startswith(PNG), f"{name} should be the PNG mathtext rendered, starts {data[:8]!r}"


def test_poster_names_cannot_escape_the_feed_folder(tmp_path: Path):
    escaped = tmp_path.parent / "index.html"
    with pytest.raises(ValueError, match="bare file name"):
        FeedFolder(tmp_path, "https://example.com/").save(b"", "posters", "../../index.html")
    assert not escaped.exists(), f"a poster name wrote {escaped}, outside the feed folder"


def test_display_fractions_are_full_size(tmp_path: Path):
    display = render_math("\\frac{1}{6}", True, folder=FeedFolder(tmp_path, "https://example.com/"))
    inline = render_math("\\frac{1}{6}", False, folder=FeedFolder(tmp_path, "https://example.com/"))
    ratio = display.height / inline.height
    assert ratio > 1.5, f"display fraction {display} should be set in display style, not {inline}"


def formulas() -> list[str]:
    found = set()
    for path in sorted((ROOT / "content" / "blog").glob("*.smd")):
        text = path.read_text("utf-8")
        if has_math(text):
            prose = "".join(CODE.split(text.split("---", 2)[2])[::2])
            found |= {tex.strip() for tex in DISPLAY.findall(prose)}
            found |= {tex.strip() for tex in INLINE.findall(DISPLAY.sub("", prose))}
    return sorted(found)


@pytest.mark.parametrize("tex", formulas())
def test_every_formula_in_a_math_post_renders(tex: str, tmp_path: Path):
    image = render_math(tex, True, folder=FeedFolder(tmp_path, "https://example.com/"))
    assert image.width > 0 and image.height > 0, f"{tex!r} rendered empty"


FEED = """<rss version="2.0"><channel><title>T</title><link>https://example.com</link>
<item><title>Maths</title><description>&lt;p&gt;$$W = \\frac{{L}}{{\\lambda}}$$ costs $5&lt;/p&gt;{video}</description>
<link>https://example.com/blog/maths/</link></item>
<item><title>Prices</title><description>&lt;p&gt;From $5 to $10&lt;/p&gt;</description>
<link>https://example.com/blog/prices/</link></item>
<item><title>Elsewhere</title><description>&lt;p&gt;$$x$$&lt;/p&gt;</description>
<link>https://other.example/blog/maths/</link></item>
</channel></rss>"""
VIDEO = "&lt;video&gt;&lt;source src=&quot;https://example.com/clip.mp4&quot;&gt;&lt;/video&gt;"


def site(tmp_path: Path, video: str) -> tuple[Path, Path, Path]:
    posts, assets = tmp_path / "posts", tmp_path / "assets"
    posts.mkdir()
    assets.mkdir()
    (posts / "maths.smd").write_text("---\n.custom = .{ .math = true },\n---\n")
    (posts / "prices.smd").write_text('---\n.title = "Prices",\n---\n')
    feed = tmp_path / "index.xml"
    feed.write_text(FEED.format(video=video))
    return feed, posts, assets


def png(tmp_path: Path) -> bytes:
    image = render_math("x", False, folder=FeedFolder(tmp_path / "png", "https://example.com/"))
    return (tmp_path / "png" / "math" / image.url.rsplit("/", 1)[1]).read_bytes()


def test_process_rewrites_math_posts_and_videos(tmp_path: Path):
    feed, posts, assets = site(tmp_path, VIDEO)
    (assets / "clip.png").write_bytes(png(tmp_path))
    assert process(feed, posts, assets, tmp_path / "out") == 1, "only the math post changes"
    maths, prices, elsewhere = [d.text for d in ET.parse(feed).iter("description")]
    assert "$$" not in maths, f"maths left in the math post: {maths}"
    assert "costs <img" not in maths and "costs $5" in maths, (
        f"$5 after display maths is a price: {maths}"
    )
    assert prices == "<p>From $5 to $10</p>", f"dollar signs in other posts are prices: {prices}"
    assert elsewhere == "<p>$$x$$</p>", f"posts on other sites are not ours to rewrite: {elsewhere}"
    link = '<a href="https://example.com/blog/maths/"><img src="https://example.com/feed/posters/clip.png"'
    assert link in maths, f"video should become a poster linking to the post: {maths}"


def test_video_without_poster_fails_loudly(tmp_path: Path):
    feed, posts, assets = site(tmp_path, VIDEO)
    with pytest.raises(FileNotFoundError) as raised:
        process(feed, posts, assets, tmp_path / "out")
    assert "clip.png" in str(raised.value), (
        f"the error should name the missing poster: {raised.value}"
    )

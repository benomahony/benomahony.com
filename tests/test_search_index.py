"""Test that every YouTube video the site links to is in the search index."""

import json
import re
from pathlib import Path

import pytest
from search.frontmatter import is_draft

ROOT = Path(__file__).parent.parent
INDEX = ROOT / "assets" / "search-index.json"
EXTERNAL = ROOT / "scripts" / "search" / "external-videos.json"
VIDEO = re.compile(
    r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
INDEXED = re.compile(r"watch\?v=([A-Za-z0-9_-]{11})")


def linked_videos() -> list[tuple[str, str]]:
    return sorted(
        {
            (video, str(path.relative_to(ROOT)))
            for folder in ("content", "layouts")
            for path in (ROOT / folder).rglob("*")
            if path.is_file()
            for video in VIDEO.findall(path.read_text("utf-8", errors="ignore"))
        }
    )


def indexed_pages() -> set[str]:
    items = json.loads(INDEX.read_text("utf-8"))["items"]
    return {item["url"].split("#")[0] for item in items}


def indexed_videos() -> set[str]:
    items = json.loads(INDEX.read_text("utf-8"))["items"]
    return {match for item in items for match in INDEXED.findall(item["url"])}


def external_videos() -> dict[str, str]:
    return json.loads(EXTERNAL.read_text("utf-8"))


def linked_own_videos() -> list[tuple[str, str]]:
    external = external_videos()
    return [(video, source) for video, source in linked_videos() if video not in external]


@pytest.mark.parametrize(("video", "source"), linked_own_videos(), ids=lambda v: v)
def test_linked_video_is_indexed(video: str, source: str):
    assert video in indexed_videos(), (
        f"{source} links to YouTube video {video}, which is not in the search index. "
        "Run `uv run scripts/search/index.py` to index it, or if it is someone else's "
        f"video, add it to {EXTERNAL.name}."
    )


@pytest.mark.parametrize("video", sorted(external_videos()))
def test_external_video_is_still_linked(video: str):
    linked = {video for video, _ in linked_videos()}
    assert video in linked, (
        f"{video} is declared external in {EXTERNAL.name} but nothing links to it any "
        "more. Remove it from the external list."
    )


def draft_posts() -> list[str]:
    return sorted(
        f"/blog/{path.stem}/"
        for path in (ROOT / "content" / "blog").glob("*.smd")
        if is_draft(path.read_text("utf-8"))
    )


@pytest.mark.parametrize("url", draft_posts())
def test_draft_post_is_not_indexed(url: str):
    assert url not in indexed_pages(), (
        f"{url} is a draft but the search index serves its text. "
        "Run `uv run scripts/search/index.py --offline` to rebuild it."
    )

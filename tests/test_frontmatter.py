import pytest
from search.frontmatter import front_matter, has_math, is_draft


def test_reads_top_level_and_nested_string_fields():
    meta = front_matter(
        '---\n.title = "Elsewhere",\n.layout = "external.shtml",\n'
        '.custom = .{\n    .external_url = "https://example.com",\n},\n---\n\nBody\n'
    )
    expected = {
        "title": "Elsewhere",
        "layout": "external.shtml",
        "external_url": "https://example.com",
    }
    assert meta == expected, f"nested string fields should read like top-level ones: {meta}"


def test_top_level_field_wins_over_nested_one():
    meta = front_matter(
        '---\n.layout = "blog.shtml",\n.alternatives = [.{\n    .layout = "blog.xml",\n}],\n---\n'
    )
    assert meta["layout"] == "blog.shtml", (
        f"the top-level .layout should win over a nested one: {meta}"
    )


def test_escaped_quotes_stay_in_the_value():
    title = front_matter('---\n.title = "A \\"quoted\\" word",\n---\n')["title"]
    assert title == 'A \\"quoted\\" word', f"escaped quotes should stay in the value: {title!r}"


def test_body_is_not_read_as_frontmatter():
    meta = front_matter('---\n.title = "T",\n---\n\n.layout = "post.shtml"\n')
    assert "layout" not in meta, f"a .layout line in the body is not frontmatter: {meta}"


def test_draft_flag():
    draft = '---\n.title = "T",\n.draft = true,\n---\n'
    published = '---\n.title = "T",\n.draft = false,\n---\n'
    body = '---\n.title = "T",\n---\n\n.draft = true,\n'
    assert is_draft(draft), f".draft = true should make a draft: {draft!r}"
    assert not is_draft(published), f".draft = false should publish: {published!r}"
    assert not is_draft(body), f"a .draft line in the body is not frontmatter: {body!r}"


def test_invalid_draft_value_fails_closed():
    with pytest.raises(ValueError) as raised:
        is_draft("---\n.draft = sometimes,\n---\n")
    assert "sometimes" in str(raised.value), f"the error should name the bad value: {raised.value}"


def test_math_flag_is_read_from_custom():
    on = '---\n.title = "T",\n.custom = .{\n    .math = true,\n},\n---\n'
    off = '---\n.title = "T",\n.custom = .{\n    .math = false,\n},\n---\n'
    body = '---\n.title = "T",\n---\n\n.math = true,\n'
    assert has_math(on), f".math = true in .custom should turn math on: {on!r}"
    assert not has_math(off), f".math = false should leave math off: {off!r}"
    assert not has_math(body), f"a .math line in the body is not frontmatter: {body!r}"


def test_invalid_math_value_fails_closed():
    with pytest.raises(ValueError) as raised:
        has_math("---\n.custom = .{ .math = yes },\n---\n")
    assert str(raised.value) == "invalid .math value: yes", (
        f"the error should name the field and value: {raised.value}"
    )

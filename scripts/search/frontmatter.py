"""Read the string fields of a SuperMD page's frontmatter."""

import re
from functools import partial

FIELD = re.compile(r'^\s*\.(\w+)\s*=\s*"((?:[^"\\]|\\.)*)"', re.M)


def front_matter(text: str) -> dict[str, str]:
    """Map each string field to its first value, so a top-level field wins over
    a same-named one nested later (such as an alternative's `.layout`)."""
    assert text.count("---") >= 2, f"a page opens with --- frontmatter ---, got {text[:40]!r}"
    fields: dict[str, str] = {}
    for name, value in FIELD.findall(text.split("---", 2)[1]):
        fields.setdefault(name, value)
    assert all(name.isidentifier() for name in fields), (
        f"field names are identifiers: {sorted(fields)}"
    )
    return fields


DRAFT = re.compile(r"^\.draft\s*=\s*(\S+?),?\s*$", re.M)
MATH = re.compile(r"\.math\s*=\s*([^,\s}]+)")


def flag(pattern: re.Pattern[str], name: str, text: str) -> bool:
    """Whether a boolean frontmatter field is true. Anything other than true or
    false is rejected, like the Markdown publisher's parser."""
    assert pattern.groups == 1, f"pattern for .{name} must capture exactly the value"
    assert text.count("---") >= 2, f"page has no frontmatter to read .{name} from"
    found = pattern.search(text.split("---", 2)[1])
    if not found:
        return False
    value = found[1]
    if value not in ("true", "false"):
        raise ValueError(f"invalid .{name} value: {value}")
    return value == "true"


# Whether the page's top-level `.draft` is true.
is_draft = partial(flag, DRAFT, "draft")
# Whether the page sets `.math`, which turns on KaTeX in the post layout.
has_math = partial(flag, MATH, "math")

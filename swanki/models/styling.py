"""
swanki/models/styling.py
[[swanki.models.styling]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/models/styling.py
Test file: tests/test_models_styling.py

Inline-formatting pass over existing card text: bold key phrases, italics per
the source document's typographic conventions. The text itself is immutable --
``verify_styled`` fails when anything but ``<strong>``/``<em>`` tags changed.
"""

import re

from pydantic import BaseModel, Field

_STYLE_TAG_RE = re.compile(r"</?(?:strong|b|em|i)>", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


class StyledCardText(BaseModel):
    """Front/back HTML with inline emphasis added and nothing else changed."""

    front_html: str = Field(
        description="The question HTML, identical to the input except for "
        "added <em> tags. Never bold the question."
    )
    back_html: str = Field(
        description="The answer HTML, identical to the input except for added "
        "<strong> (one or two key phrases that carry the answer) and <em> tags."
    )
    bold_phrases: list[str] = Field(
        default_factory=list,
        max_length=2,
        description="The phrases wrapped in <strong> in back_html (empty when "
        "the answer was already bold or bolding was disabled).",
    )


def _canonical(html: str) -> str:
    return _WS_RE.sub(" ", _STYLE_TAG_RE.sub("", html)).strip()


def normalize_style_tags(html: str) -> str:
    """Map ``<b>``/``<i>`` to ``<strong>``/``<em>`` so one tag set is in use."""
    html = re.sub(r"<(/?)b>", r"<\1strong>", html, flags=re.IGNORECASE)
    return re.sub(r"<(/?)i>", r"<\1em>", html, flags=re.IGNORECASE)


def verify_styled(original: str, styled: str) -> None:
    """Raise when ``styled`` differs from ``original`` beyond emphasis tags."""
    if _canonical(original) != _canonical(styled):
        raise ValueError(
            "styled text changed beyond <strong>/<em> tags:\n"
            f"  original: {_canonical(original)[:200]!r}\n"
            f"  styled:   {_canonical(styled)[:200]!r}"
        )

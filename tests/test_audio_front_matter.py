"""
tests/test_audio_front_matter.py
[[tests.test_audio_front_matter]]

Tests for dropping publication metadata from a reading's opening pages.
"""

import pytest

from swanki.audio.front_matter import (
    apply_front_matter_plan,
    opening_size,
    spoken_byline,
)
from swanki.models.document import FrontMatterPlan

PAGES = [
    [
        "RESEARCH ARTICLE",
        "# Title",
        "A. One 1,2 , B. Two3*",
        "Citation: One A",
        "# Abstract",
        "Cells are organised so that more",
    ],
    [
        "which permits unrestricted use.",
        "realistic models matter.",
        "# Introduction",
        "Body.",
    ],
]


def test_opening_ends_at_first_body_heading():
    blocks = [b for page in PAGES for b in page]
    assert opening_size(blocks) == 8


def test_plan_drops_blocks_per_page_and_rewrites_byline():
    plan = FrontMatterPlan(
        drop_blocks=[0, 3, 6], byline_block=2, author_names=["A. One", "B. Two"]
    )
    pages = apply_front_matter_plan(PAGES, plan, 8)
    assert pages[0] == (
        "# Title\n\nBy A. One, and B. Two.\n\n# Abstract\n\nCells are organised so that more"
    )
    # The sidebar tail is gone, so the abstract resumes at the top of page 2.
    assert pages[1].startswith("realistic models matter.")


def test_byline_listed_in_drop_blocks_is_still_spoken():
    plan = FrontMatterPlan(drop_blocks=[2], byline_block=2, author_names=["A. One"])
    assert "By A. One." in apply_front_matter_plan(PAGES, plan, 8)[0]


def test_plan_naming_a_body_block_raises():
    with pytest.raises(ValueError, match="outside"):
        apply_front_matter_plan(PAGES, FrontMatterPlan(drop_blocks=[9]), 8)


def test_spoken_byline_single_author():
    assert spoken_byline(["A. One"]) == "By A. One."

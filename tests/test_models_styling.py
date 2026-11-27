"""
tests/test_models_styling.py
[[tests.test_models_styling]]
https://github.com/Mjvolk3/Swanki/tree/main/tests/test_models_styling.py
Test file: N/A

Tests for the emphasis-only verification used by the card styling pass.
"""

import pytest

from swanki.models.styling import normalize_style_tags, verify_styled

ORIG = "Gal4 binds the GAL1 UAS; galactose relieves Gal80 repression in S. cerevisiae."


def test_tags_only_change_passes():
    styled = (
        "Gal4 binds the <em>GAL1</em> UAS; <strong>galactose relieves Gal80 "
        "repression</strong> in <em>S. cerevisiae</em>."
    )
    verify_styled(ORIG, styled)


def test_whitespace_differences_tolerated():
    verify_styled("a  b\n\nc", "a b c")


def test_text_change_rejected():
    with pytest.raises(ValueError, match="beyond"):
        verify_styled(ORIG, ORIG.replace("Gal80", "Gal-80"))
    with pytest.raises(ValueError, match="beyond"):
        verify_styled(ORIG, ORIG + " Extra.")


def test_normalize_maps_b_and_i():
    assert normalize_style_tags("<b>x</b> <i>y</i>") == "<strong>x</strong> <em>y</em>"

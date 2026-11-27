"""
tests/test_ocr_text_layer.py
[[tests.test_ocr_text_layer]]

Tests for re-inserting prose the layout OCR left out.
"""

from swanki.ocr.text_layer import (
    _grams,
    _words,
    backfill_page,
    is_prose,
    prose_sentences,
)

E = "(E) Each trajectory shows the count of one protein over the whole cell cycle."
F = "(F) Replication typically initiates around 5 min, but can initiate anywhere from 2 to 46 min."
BODY = "The model treats every protein as an individual particle on the lattice."


def test_is_prose_accepts_legend_and_rejects_figure_labels():
    assert is_prose(F)
    assert not is_prose(
        "Masses (1 cell) WCM Masses WCM Masses Wildtype cell Time YES Time Time"
    )
    assert not is_prose(
        "This is an open access article under the CC BY license for all readers."
    )
    assert not is_prose("Too short to count.")


def test_prose_sentences_undoes_hyphenation():
    text = "No replicate-based sta­ tistical comparisons were per-\nformed in this study at all."
    assert prose_sentences(text) == [
        "No replicate-based statistical comparisons were performed in this study at all."
    ]


def test_absent_sentence_is_inserted_after_its_predecessor():
    blocks = [BODY, f"![](images/a.jpg)\n\nFigure 5. Dynamics. {E}", "# Next section"]
    doc = _grams(_words("\n".join(blocks)))
    out, recovered = backfill_page(blocks, [BODY, E, F], doc)
    assert recovered == [F]
    assert out == [blocks[0], blocks[1], F, blocks[2]]


def test_sentence_already_in_document_is_not_duplicated():
    blocks = [BODY, E]
    doc = _grams(_words(f"{BODY} {E} {F}"))  # F is on another page
    out, recovered = backfill_page(blocks, [BODY, E, F], doc)
    assert recovered == [] and out == blocks

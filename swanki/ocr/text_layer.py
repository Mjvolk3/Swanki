"""
swanki/ocr/text_layer.py
[[swanki.ocr.text_layer]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/ocr/text_layer.py
Test file: tests/test_ocr_text_layer.py

Put back prose that layout OCR left out, using the PDF's own text layer.

MinerU sometimes loses a region outright: panels (F) to (I) of a Cell figure
legend were in no block at all, so no later stage could read them. A sentence
that the text layer has and the OCR markdown has no trace of is inserted after
the block holding the sentence that precedes it in the PDF.
"""

import json
import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

_WORD = re.compile(r"[a-z0-9]+")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")
_GRAM = 4
_MIN_WORDS = 8
# Absent: almost none of the sentence's word 4-grams occur anywhere in the OCR.
_ABSENT_MAX = 0.15
# Present in a block: most of them occur there.
_ANCHOR_MIN = 0.6
# A line repeated on this many pages is a running head or footer.
_RUNNING_LINE_PAGES = 3
# A reference-list entry, not prose: several "Surname, A." author initials.
_REFERENCE_ENTRY = re.compile(r"(?:[A-Z][\w'-]+,\s+(?:[A-Z]\.\s*){1,3},?\s*){3}")
# Publisher boilerplate that also sits in the text layer.
_BOILERPLATE = re.compile(r"https?:|www\.|@|©|\bdoi\b|\blicen[cs]e\b", re.IGNORECASE)
# Text drawn inside a figure is a run of labels ("Masses (1 cell) WCM Masses
# Time"): capitalised words throughout and hardly a function word. Prose has
# function words and is lower-case after its first word.
_FUNCTION_WORDS = frozenset(
    "the of and to in a is are for that with we by as on from this be was were "
    "which at or an can not each has have it its than but per all how".split()
)
_FUNCTION_WORD_MIN = 0.12
_CAPITALISED_MAX = 0.25
_MAX_WORDS = 70


def is_prose(sentence: str) -> bool:
    """True for a sentence of running text, false for figure labels and boilerplate."""
    words = _words(sentence)
    if not _MIN_WORDS <= len(words) <= _MAX_WORDS:
        return False
    if sum(w.isalpha() for w in words) < 0.75 * len(words):
        return False
    if _REFERENCE_ENTRY.search(sentence) or _BOILERPLATE.search(sentence):
        return False
    if sum(w in _FUNCTION_WORDS for w in words) < _FUNCTION_WORD_MIN * len(words):
        return False
    tokens = [t for t in re.findall(r"[A-Za-z][\w-]*", sentence)][1:]
    capitalised = sum(t[0].isupper() for t in tokens)
    return bool(tokens) and capitalised <= _CAPITALISED_MAX * len(tokens)


def _words(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).lower())


def _grams(words: list[str]) -> set[tuple[str, ...]]:
    return {tuple(words[i : i + _GRAM]) for i in range(len(words) - _GRAM + 1)}


def _coverage(
    sentence_grams: set[tuple[str, ...]], pool: set[tuple[str, ...]]
) -> float:
    return len(sentence_grams & pool) / len(sentence_grams)


def page_texts(pdf_path: Path, num_pages: int) -> list[str]:
    """Text layer of each page, without running heads and footers."""
    raw = [
        subprocess.run(
            ["pdftotext", "-f", str(n), "-l", str(n), str(pdf_path), "-"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for n in range(1, num_pages + 1)
    ]
    on_pages = Counter(
        line
        for page in raw
        for line in {ln.strip() for ln in page.splitlines()}
        if line
    )
    running = {line for line, n in on_pages.items() if n >= _RUNNING_LINE_PAGES}
    return [
        "\n".join(ln for ln in page.splitlines() if ln.strip() not in running)
        for page in raw
    ]


def prose_sentences(text: str) -> list[str]:
    """Sentences of a page's text layer that read as prose."""
    # Undo line-end hyphenation, including the soft hyphens some PDFs keep.
    text = re.sub(r"\u00ad\s*|-\n", "", text)
    text = re.sub(r"\s+", " ", text)
    return [s.strip() for s in _SENTENCE_SPLIT.split(text) if is_prose(s)]


def backfill_page(
    blocks: list[str], sentences: list[str], doc_grams: set[tuple[str, ...]]
) -> tuple[list[str], list[str]]:
    """Insert the sentences absent from the document after their predecessor.

    Args:
        blocks: The page's markdown blocks, in order.
        sentences: The page's text-layer sentences, in order.
        doc_grams: Word 4-grams of the whole document's OCR markdown.

    Returns:
        The blocks with recovered sentences inserted, and the recovered sentences.
    """
    block_grams = [_grams(_words(b)) for b in blocks]
    inserts: dict[int, list[str]] = {}
    anchor = len(blocks) - 1
    recovered: list[str] = []
    for sentence in sentences:
        grams = _grams(_words(sentence))
        if _coverage(grams, doc_grams) > _ABSENT_MAX:
            hits = [
                i
                for i, bg in enumerate(block_grams)
                if _coverage(grams, bg) >= _ANCHOR_MIN
            ]
            if hits:
                anchor = hits[0]
            continue
        inserts.setdefault(anchor, []).append(sentence)
        recovered.append(sentence)
    out: list[str] = []
    for i, block in enumerate(blocks):
        out.append(block)
        if i in inserts:
            out.append(" ".join(inserts[i]))
    if not blocks and recovered:
        out.append(" ".join(recovered))
    return out, recovered


def backfill_from_text_layer(
    pdf_path: Path, page_files: list[Path], log_path: Path
) -> int:
    """Rewrite per-page markdown with prose the OCR left out; log what was added.

    A scanned PDF has no text layer and is left untouched.

    Returns:
        Number of sentences recovered.
    """
    texts = page_texts(pdf_path, len(page_files))
    markdown = [f.read_text() for f in page_files]
    doc_grams = _grams(_words("\n".join(markdown)))
    log: dict[str, list[str]] = {}
    for page_file, md, text in zip(page_files, markdown, texts, strict=True):
        blocks = [b for b in md.split("\n\n") if b.strip()]
        new_blocks, recovered = backfill_page(blocks, prose_sentences(text), doc_grams)
        if recovered:
            page_file.write_text("\n\n".join(new_blocks))
            log[page_file.name] = recovered
    with open(log_path, "w") as f:
        json.dump(log, f, indent=2, ensure_ascii=False)
    return sum(len(v) for v in log.values())

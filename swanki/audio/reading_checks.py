"""
swanki/audio/reading_checks.py
[[swanki.audio.reading_checks]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/audio/reading_checks.py
Test file: tests/test_audio_reading_checks.py

Report-only checks on the text a reading is built from: sentences the PDF has
that the OCR markdown lost, and sentences that repeat more often than the PDF
repeats them. Either one signals bad OCR or bad earlier processing.
"""

import json
import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

_WORD = re.compile(r"[a-z0-9]+")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])|\n{2,}")
_MIN_WORDS = 8
_GRAM = 4
# A PDF sentence counts as present when this share of its word 4-grams is.
_PRESENT_MIN = 0.5


class RepeatedSentence(BaseModel):
    """One sentence that occurs more than once."""

    sentence: str
    count: int
    count_in_pdf: int | None = Field(
        default=None, description="Occurrences in the PDF text layer, if compared."
    )


class ReadingSourceChecks(BaseModel):
    """Result of the checks on a reading's source text and transcript."""

    pdf_sentences: int = 0
    missing_from_ocr: list[str] = Field(default_factory=list)
    missing_fraction: float = 0.0
    repeated_in_ocr: list[RepeatedSentence] = Field(default_factory=list)
    excess_repeats_in_ocr: int = Field(
        default=0,
        description="Sentences repeated more often than the PDF repeats them.",
    )
    repeated_in_transcript: list[RepeatedSentence] = Field(default_factory=list)


def _words(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).lower())


def _sentences(text: str) -> list[str]:
    """Prose sentences of at least ``_MIN_WORDS`` words, whitespace-normalised."""
    out = []
    for raw in _SENTENCE_SPLIT.split(text):
        sentence = re.sub(r"\s+", " ", raw).strip()
        words = _words(sentence)
        if len(words) >= _MIN_WORDS and sum(w.isalpha() for w in words) >= 0.8 * len(
            words
        ):
            out.append(sentence)
    return out


def repeated_sentences(text: str) -> list[RepeatedSentence]:
    """Sentences that occur more than once in ``text``, most frequent first."""
    counts = Counter(" ".join(_words(s)) for s in _sentences(text))
    first = {" ".join(_words(s)): s for s in reversed(_sentences(text))}
    return [
        RepeatedSentence(sentence=first[key], count=n)
        for key, n in counts.most_common()
        if n > 1
    ]


def pdf_text(pdf_path: Path) -> str:
    """Text layer of a PDF, with line-end hyphenation undone."""
    text = subprocess.run(
        ["pdftotext", str(pdf_path), "-"], capture_output=True, text=True, check=True
    ).stdout
    return re.sub(r"-\n", "", text)


def check_reading_source(
    markdown: str, pdf: str | None = None, transcript: str | None = None
) -> ReadingSourceChecks:
    """Compare OCR markdown with the PDF text layer and look for repeats.

    Args:
        markdown: OCR markdown of the whole document.
        pdf: Text layer of the source PDF; skipped when None or empty (a scan).
        transcript: Final reading transcript, checked for repeats when given.
    """
    checks = ReadingSourceChecks(repeated_in_ocr=repeated_sentences(markdown))
    if transcript is not None:
        checks.repeated_in_transcript = repeated_sentences(transcript)
    if not pdf or not pdf.strip():
        return checks

    md_words = _words(markdown)
    md_grams = {
        tuple(md_words[i : i + _GRAM]) for i in range(len(md_words) - _GRAM + 1)
    }
    pdf_sentences = _sentences(re.sub(r"\s+", " ", pdf))
    for sentence in pdf_sentences:
        words = _words(sentence)
        grams = {tuple(words[i : i + _GRAM]) for i in range(len(words) - _GRAM + 1)}
        if len(grams & md_grams) < _PRESENT_MIN * len(grams):
            checks.missing_from_ocr.append(sentence)
    checks.pdf_sentences = len(pdf_sentences)
    checks.missing_fraction = (
        len(checks.missing_from_ocr) / len(pdf_sentences) if pdf_sentences else 0.0
    )

    pdf_joined = " ".join(_words(pdf))
    for repeat in checks.repeated_in_ocr:
        repeat.count_in_pdf = pdf_joined.count(" ".join(_words(repeat.sentence)))
    # A sentence carrying math cannot be found in the text layer, so a PDF
    # count of zero says nothing about it; leave it out of the excess count.
    checks.excess_repeats_in_ocr = sum(
        1
        for r in checks.repeated_in_ocr
        if r.count > max(r.count_in_pdf or 0, 1)
        and (r.count_in_pdf or not re.search(r"[$\\]", r.sentence))
    )
    return checks


def write_reading_source_checks(checks: ReadingSourceChecks, path: Path) -> None:
    """Write the checks as JSON."""
    with open(path, "w") as f:
        json.dump(checks.model_dump(), f, indent=2, ensure_ascii=False)

"""
tests/test_audio_reading_checks.py
[[tests.test_audio_reading_checks]]

Tests for the report-only checks on a reading's source text.
"""

from swanki.audio.reading_checks import check_reading_source, repeated_sentences

A = "Whole cell models simulate every gene product over the full cell cycle."
B = "The lattice has a spacing of ten nanometres in each of three directions."
C = "Source data are provided with this paper as a separate source data file."


def test_repeated_sentences_counts_exact_repeats_only():
    repeats = repeated_sentences(f"{A} {B} {A} Short one. Short one.")
    assert [(r.sentence, r.count) for r in repeats] == [(A, 2)]


def test_missing_sentence_is_reported():
    checks = check_reading_source(markdown=A, pdf=f"{A} {B}")
    assert checks.pdf_sentences == 2
    assert checks.missing_from_ocr == [B]


def test_repeat_also_in_pdf_is_not_excess():
    checks = check_reading_source(markdown=f"{C} {A} {C}", pdf=f"{C} {A} {C}")
    assert checks.repeated_in_ocr[0].count_in_pdf == 2
    assert checks.excess_repeats_in_ocr == 0


def test_repeat_absent_from_pdf_is_excess():
    checks = check_reading_source(markdown=f"{A} {B} {A} {A}", pdf=f"{A} {B}")
    assert checks.excess_repeats_in_ocr == 1


def test_transcript_repeats_recorded_without_pdf():
    checks = check_reading_source(markdown=A, transcript=f"{B} {B}")
    assert checks.repeated_in_transcript[0].count == 2
    assert checks.pdf_sentences == 0

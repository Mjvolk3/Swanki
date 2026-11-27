---
id: vtz8zcrjdt7nlen27nyodz3
title: Reading Checks
desc: ''
updated: 1795823275003
created: 1795823275003
---

## 2026.11.27 - Source checks for a reading: repetition and missing text

A reading of `thornburgBringingGeneticallyMinimal2026` generated in April (Mathpix era) had 9 sentences repeated up to 6 times and 12.4% of the PDF's sentences missing, and nothing reported it. Exact sentence repetition is a cheap signal of bad OCR or bad earlier processing.

`check_reading_source` compares three texts: the PDF text layer, the OCR markdown the reading was generated from, and the transcript. It writes `reading-source-checks.json` with the PDF sentences missing from the OCR, sentences repeated in the OCR more often than in the PDF, and sentences repeated in the transcript. The pipeline logs a warning when there are excess repeats or more than 8% missing. It is report-only, so an overnight run is never stopped by it.

Known limits, seen on `elsemmanWholecellModelingYeast2022`: the missing fraction counts the reference list when the PDF still contains it, and sentences with "fi"/"fl" ligatures in the text layer fail to match, so the figure overstates the loss on such PDFs. The transcript repetition list did catch a real fault there (a figure legend inlined mid-sentence and then read again).

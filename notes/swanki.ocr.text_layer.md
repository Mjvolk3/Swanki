---
id: v1gmxw304sj21rzjcpqjgu3
title: Text Layer
desc: ''
updated: 1795823275003
created: 1795823275003
---

## 2026.11.27 - Backfill prose the layout OCR left out

MinerU sometimes loses a region outright. On `thornburgBringingGeneticallyMinimal2026` panels (F) to (H) of the Figure 5 legend were in no block at all, so no later stage could read them, and the listener flagged the passage as cut off. `backfill_from_text_layer` reads each page with `pdftotext`, keeps sentences that read as prose (`is_prose`: 8 to 70 words, mostly alphabetic, enough function words, few capitalised words, no reference entry or publisher boilerplate), and inserts any sentence whose word 4-grams are almost absent from the whole OCR markdown (coverage at most 0.15) after the block holding the sentence that precedes it in the PDF (coverage at least 0.6).

Lines that recur on three or more pages are treated as running heads and removed first. The prose filter exists because the text layer also holds text drawn inside figures and licence lines, which the first trial pulled into the reading. What was added is logged per page in `ocr-backfill.json`. Controlled by `ocr.text_layer_backfill` (default true); a scanned PDF has no text layer and is left untouched.

Measured with a text-layer versus markdown sentence comparison: `sunPredictingDynamicCellular2024` went from 8.2% of PDF sentences missing to 1.8% with this and the caption-tail change in [[swanki.ocr.mineru]].

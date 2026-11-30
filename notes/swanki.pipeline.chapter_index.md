---
id: 1n02ce8fc2qh2pv5efje22p
title: Chapter Index
desc: Build, persist, and load chapter-index.yaml — numbered equations, figures, and theorems extracted from a chapter's cleaned markdown for cross-chapter reference resolution
updated: 1777607710601
created: 1777607710601
---

## 2026.04.26 - Initial implementation

Foundation extractor that pairs with solution-manual mode's reference resolver. Walks per-page cleaned markdown and emits a strongly-typed `ChapterIndex` containing:

- `NumberedEquation` — pulled by two patterns: trailing-paren form (`$$...$$ (1.2)`) and in-block tag form (`\tag{1.2}` inside a `$$...$$` block). Equations without an ID are not indexed (cross-references are by ID only).
- `NumberedFigure` — direct dotted-form regex on `![alt](url)\n+ Fig N.M:` blocks. Does NOT reuse `swanki.utils.content.extract_figure_captions` because that helper's `\d+[a-z]?` pattern only matches single-segment numbers, not the dotted `1.4` form Schaum's and Bishop use.
- `NumberedTheorem` — anchored regex matching `Theorem|Lemma|Proposition|Definition|Corollary` + dotted ID.

Persisted to `<output_dir>/chapter-index.yaml` for downstream solution-manual runs to consume via `solution_manual.chapter_indexes` config (cross-chapter resolution from prior runs).

In v1 the chapter-index emission only runs in `mode=full`. `mode=solution_manual` builds an in-memory index from the current run's content but does not persist it (the override path treats the entire input as problem-set content with no separate "chapter content" to index).

## 2026.11.25 - Number display equations from the PDF text layer

`build_chapter_index` found zero equations on every MinerU run: MinerU keeps
each display equation but drops its `(N.M)` label, and the index only knew the
Mathpix forms (`$$..$$ (N.M)` and `\tag{N.M}`). On Bishop CH02 that left all 42
equation numbers cited by the exercises unresolved.

`layout_equations(middle_json, pdf_path)` recovers the labels. MinerU's
`*_middle.json` has a bounding box for every `interline_equation` block, and
`pdftotext -bbox` gives every `(N.M)` word with its position. A word is a label
when it sits to the right of the block's right edge and inside its vertical
extent; the same `(N.M)` cited in prose fails one of the two. MinerU merges
stacked equations into one block, so a block can carry several labels and each
maps to the whole block. `build_chapter_index` takes the two paths as optional
arguments and adds whatever the markdown did not already number.

Checked on the 2026-05-24 CH02 OCR: 130 of 130 equations numbered, all 42
cited ones resolved. Tests in `tests/test_chapter_index_layout.py`.

## 2026.11.30 - layout_equations reads the MinerU 4 middle JSON

The middle JSON changed shape: `pages[].blocks[]` instead of `pdf_info[].para_blocks[]`, display equations typed `equation` with the LaTeX in `content`, and boxes given as fractions of the page instead of page units. `layout_equations` scales each box by the page size `pdftotext -bbox` reports, so labels and boxes are both in points.

MinerU 4 reads most `(N.M)` labels into the LaTeX itself as `\tag{N.M}`, which the markdown pass already understands, and it stretches the equation box over the label. The old test, label left edge at or beyond the box's right edge, therefore matched nothing: 0 of 130 on Bishop CH02. A label now counts when it starts in the last quarter of the box's width or beyond it, inside the vertical extent. A citation in running prose sits further left.

On CH02 the markdown pass numbers 129 equations from `\tag` alone. The layout pass adds 2.21, which MinerU merged with 2.22 into one block under a single tag. Result: the same 130 ids as the 2.7.6 index.

---
id: mris3k8bcjrgd14ndreo3pb
title: Figures
desc: ''
updated: 1796056917745
created: 1796056917745
---

## 2026.11.30 - Regroup MinerU 4 figure panels into one figure

MinerU 4's layout model detects each panel of a figure as its own `image` or `chart` block, captioned with the panel letter, and hangs the legend on the last panel. Text drawn inside a figure comes out as short body blocks between the panels. MinerU 2.7.6 gave one image per figure. On `elsemmanWholecellModelingYeast2022` (11 pages) that is 36 images where there were 5; on `thornburgBringingGeneticallyMinimal2026` (39 pages) 61 where there were 12. Every image gets a vision summary and two image cards downstream, and a panel captioned "a" has no legend to summarise against. MinerU has no option to turn the split off.

`group_figure_panels` takes one page's content_list blocks and replaces each run of panels with a single `figure` block; `crop_figure` renders that block's box from the source PDF page with `pdftoppm` at 200 dpi. After regrouping both papers are back to 5 and 12 images.

How a run is built (`_figure_span`):

- It starts at a panel and walks forward over panels, short non-heading text (at most 200 characters), equations and page furniture.
- A panel whose caption starts with `Fig.`/`Figure`/`Scheme N`, or is 80 characters or longer, carries the legend and closes the figure, so two figures on one page stay apart.
- A paragraph, heading, table or list ends the run.
- Short text is taken as drawn in the figure only if its centre lies in the union box of the panels and it is level with at least one panel. A line in the gap between two stacked images is level with neither, so it stays body text and splits them. This is the conservative direction: the cost of a wrong split is two crops, the cost of a wrong merge is a dropped sentence. The text-layer backfill ([[swanki.ocr.text_layer]]) runs afterwards and would restore a dropped prose sentence.
- A run with one panel is left as MinerU's own image.

The merged block keeps every caption longer than three characters (a shorter one is a panel letter) and every footnote. MinerU 4 often files the body of a legend, "(A-C) Costs are averaged ...", as the footnote of the panel that has the legend's title.

`is_page_logo` marks a small image lying wholly in the top or bottom band of the page. MinerU 4 sometimes types the CellPress and "Cell Article" marks in the running head as `image` rather than `header`; without this they joined the first figure on the page and stretched its crop across the head. [[swanki.ocr.mineru]] drops the logo image and keeps any caption text MinerU attached to it.

The crop is padded 25/1000 of the page above and left, where panel letters sit just outside the panel box, and 8/1000 below and right.

Switch: `ocr.merge_figure_panels` (default true). Tests in `tests/test_ocr_figures.py`.

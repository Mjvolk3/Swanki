---
id: o1f769lrjxat16zqdhifsnl
title: Front Matter
desc: ''
updated: 1795823275003
created: 1795823275003
---

## 2026.11.27 - Drop publication metadata from the opening of a reading

The reading of `wuSpatiallyResolvedReaction2026` (PLOS) spoke the journal sidebar, affiliations and licence text, and read author superscripts as numbers ("1,3,4" as "one thousand three four"). The regex `filter_metadata` cannot cover the variety of journal layouts, so the opening is now filtered by a structured LLM call instead.

`strip_front_matter_pages` numbers the blocks that precede the first Introduction/Background/Results heading (40 blocks when there is none), and `front_matter_agent` returns a `FrontMatterPlan`: which whole blocks to drop, which block holds the author list, and the author names. Only whole blocks are removed and only the author line is rewritten (to "By A, B, and C."), so the abstract and body reach the reading word for word. A plan that names a block outside the opening raises.

It runs page by page before `join_pages`. A sidebar that continues at the top of page 2 sits between two halves of the abstract, and dropping it there lets the page join glue the abstract back into one sentence. Cards and the other audio tracks keep the unfiltered text.

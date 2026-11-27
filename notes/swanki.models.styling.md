---
id: p9x4ks7wm2jr6tq1zb5hv0ea
title: Styling
desc: ''
updated: 1791320400000
created: 1791320400000
---

## 2026.10.06 - Emphasis-only pass over delivered cards

`StyledCardText` is the output of `card_styling_agent`
([[swanki.llm.agents]]): the question and answer HTML with `<strong>` on one
or two key phrases of the answer and `<em>` per the source's nomenclature.
For Feldmann that standard is yeast genetics convention: italic uppercase gene
names (*GAL4*), italic lowercase alleles (*gal4*), roman proteins (Gal4p),
italic species (*S. cerevisiae*). MinerU markdown carries no italics at all,
so the convention has to be stated in the prompt rather than read from the
OCR text.

`verify_styled(original, styled)` strips `<strong>/<b>/<em>/<i>`, collapses
whitespace, and requires equality. Any other change -- a respelled word, a
dropped LaTeX delimiter, an added sentence -- raises, and the caller re-asks
the model with the error. The text is therefore immutable by construction;
only emphasis can enter.

Bolding is skipped when the answer already contains `<strong>` (82 of the 403
Feldmann cards shipped with bold from the generation prompt); italics still
apply. `<b>`/`<i>` from the model are normalised to `<strong>`/`<em>` so the
collection uses one tag set.

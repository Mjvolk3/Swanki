---
id: 9ppd5b3j3bvaxu5wzmr2ae6
title: Concept Diagrams
desc: ''
updated: 1794889307809
created: 1794889307809
---

## 2026.11.16 - Concept diagrams as a configurable pipeline stage

The post-hoc prototype ([[scripts.swanki_card_enrich]]) patched diagrams onto
live Anki notes, so a regenerate wiped them. This moves the classifier +
renderer into the pipeline: `generate_outputs` runs it after the correctness
and image-leak gates (only final card text is classified) and before any
markdown / .apkg is written, so the diagram ships in `cards-plain.md`,
`cards-with-audio.md`, the apkg, and the Zotero bundle.

- Config group `concept_diagrams` (`swanki/conf/concept_diagrams/`): OFF by
  default; `concept_diagrams=on` enables it. Keys: `model`, `max_workers`,
  `selectivity`, `min_nodes`, `max_fraction`, `skip_cards_with_image`,
  `focus`.
- One `concept_diagram_agent` call per eligible card (no cloze, no existing
  figure) returns a `CardDiagramDecision`; the v2 lint in
  [[swanki.diagrams.concept_graph]] runs inside the pydantic validators, so a
  malformed graph is retried by pydantic-ai rather than rendered.
- The PNG lands in `<output>/concept-diagrams/concept_<card_id>.png` (48
  chars, under Anki's 120-char media limit) and is referenced by the new
  `PlainCard.diagram_path`, emitted by `to_md` after the answer text.
  It is deliberately not `back.image_path`: that field means a source figure
  and drives the spoken image summary in [[swanki.audio.card]].
- Entity registry: after the first pass, the majority kind per normalised
  label wins; cards that typed a shared label differently are re-asked once
  with the required kinds named.
- Fail-open: a classifier or render failure is logged `failed` in
  `concept-diagram-assessment.json` and the card ships without a diagram.

**Selectivity is enforced on the graph, not only in the prompt.** Trial on the
44 existing montanolopezPhysiologicalLimitationsOpportunities2022 cards (32
eligible): `balanced` gave 26 diagrams, `strict` 24. A review made of
"why/how" cards really is mostly causal chains, so the prompt dial barely
moves. `min_nodes` (default 4) drops the sentence-redrawn 3-node chains and
`max_fraction` is a hard cap that keeps the graphs with the most structure
(`structure_rank`: cycle rank, then distinct edge kinds, then size).

Not done: the 374 live Feldmann / Kuchel / Alcamo diagrams are still first
grammar on the server; re-emitting them is the `--regrammar` step of
[[plan.concept-graph-design-language-v2.2026.10.21]].

---
id: k3v8qz2m1xw7p0a4r9t6cnd
title: Concept Graph
desc: ''
updated: 1791320400000
created: 1791320400000
---

## 2026.10.06 - Typed concept graphs for card answers (Feldmann prototype)

Many Feldmann answers are regulatory networks, pathways, or dependency chains
that read faster as a vertical graph than as prose. The LLM does **not** write
Mermaid. It emits `CardDiagramDecision` -> `ConceptGraph` -> nodes typed by a
7-item `NodeKind` vocabulary (gene / tf / protein / metabolite / process /
condition / structure) and edges by a 5-item `EdgeKind` vocabulary (promotes /
inhibits / converts / binds / indirect). Shape, colour, and arrowhead are then
assigned deterministically in [[swanki.diagrams.mermaid]], so a transcription
factor is a circle on every card and inhibition is always a cross-head.

Validation is where the "fail fast" lives: duplicate ids, dangling edge
endpoints, self-loops, orphan nodes, and a node in two groups all raise inside
the model validator, so pydantic-ai retries rather than rendering garbage.
`applicable=true` without a graph is rejected; `applicable=false` drops any
graph the model emitted anyway.

Applicability rule given to the model: three or more entities with directed
relationships, and the graph must encode only what the card states. Measured
on the first CH05 dry run: 6 of 9 figure-less cards were judged applicable,
higher than the "about a third" the prompt asks for. Review the ledger before
trusting the rate on other books.

Consumed by `scripts/swanki_card_enrich.py` ([[scripts.swanki_card_enrich]]).
Agent registered in [[swanki.llm.agents]] as `concept_diagram_agent`.

## 2026.11.16 - v2 grammar and lint in the validators

Applied the approved design language ([[design.concept-graph-language]]).
Node kinds are now gene / tf / protein / complex / metabolite / process /
stimulus; edge kinds activates / inhibits / catalyzes / converts / binds /
indirect. The lint rules live in the model validators: 3-8 nodes, 2-10 edges,
connected; node label <= 4 words with no symbols; verb label required on
activates / inhibits / indirect and forbidden on catalyzes / binds; converts
joins metabolite / complex only; catalyzes source is protein / complex / tf;
activates never joins two metabolites; a process has an in-edge, a stimulus
has out-edges only; no duplicate normalised labels. `kinds_by_label` feeds
the document entity registry in [[swanki.pipeline.concept_diagrams]].

Old ledger graphs (first grammar) no longer validate, so `--rerender` and
`--math-pass` in [[scripts.swanki_card_enrich]] cannot load them until the
`--regrammar` re-emit is written.

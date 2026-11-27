---
id: 9m3tqx7kc2vp5hw8rn1ld0fa
title: Concept Graph Design Language v2 Rollout
desc: 'Apply the design language in design.concept-graph-language to code, re-emit all live diagrams, land on the Anki server'
updated: 1792626000000
created: 1792626000000
---

## Goal

Apply the design language in [[design.concept-graph-language]] to the card
concept diagrams and take it **all the way to the live headless Anki
collection on gilahyper** (updateNoteFields / storeMediaFile / sync), for the
three enriched books: Feldmann CH01-05, Kuchel CH01-05, Alcamo CH01-05.
The user approved the language on 2026-10-21 ("great this looks good") and
asked that this be done "here again" from Claude Code, not as a pipeline
stage, and that **a key be present on every card that carries a graph**.

Pipeline integration (making enrichment survive a chapter regenerate) is
**out of scope** for this rollout; note it as a follow-up.

## State at hand-off (2026-10-21)

- Live decks `AAA::feldmann…`, `AAA::alcamo…`, `AAA::kuchel…` carry 374
  diagrams generated under the FIRST grammar (kinds `gene/tf/protein/enzyme/
  metabolite/process/condition/structure`; edges `promotes/inhibits/converts/
  binds/indirect`), plus bold/italics on all 1,247 notes. Media names are
  `concept_<uuid>.png` (short; Anki truncates at 120 chars).
- Per-note ledgers with original fields, typed graph, mermaid, png path:
  `<Swanki_Data>/<book key>/card_enrichment/AAA__<deck>/<noteId>.json`.
- Code (uncommitted on main): `scripts/swanki_card_enrich.py`,
  `swanki/diagrams/concept_graph.py`, `swanki/diagrams/mermaid.py`,
  `swanki/models/styling.py`, agents in `swanki/llm/agents.py`, tests
  `tests/test_concept_graph.py`, `tests/test_models_styling.py`.
  Notes: [[scripts.swanki_card_enrich]], [[swanki.diagrams.mermaid]],
  [[swanki.diagrams.concept_graph]], [[swanki.models.styling]].
- OpenAI credits were present on 2026-10-21 (smoke test passed); the account
  ran dry once on 2026-10-06, so check before the full run.
- Environment: `conda activate swanki`; `mmdc` lives at
  `~/.nvm/versions/node/v18.20.8/bin` (add to PATH); AnkiConnect at
  `http://127.0.0.1:8765`; `trash` is NOT installed on gilahyper, use
  `/scratch/projects/torchcell-scratch/deprecated/<date>/` with `mv`.

## The target grammar (from the design-language note)

Node kinds (7) + compartment subgraph:

| kind        | Mermaid                              | fill / stroke         |
|-------------|--------------------------------------|-----------------------|
| gene        | `[ ]` rect, label wrapped `<i>…</i>` | `#FFF2CC` / `#BCA04C` |
| tf          | `(( ))` circle                       | `#FFE6CC` / `#BD8800` |
| protein     | `( )` rounded                        | `#E1D5E7` / `#846592` |
| complex     | `[[ ]]` framed                       | `#CAB8D4` / `#6E5479` |
| metabolite  | `([ ])` stadium                      | `#DAE8FC` / `#5F7DA8` |
| process     | `{{ }}` hexagon                      | `#F8CECC` / `#A24A46` |
| stimulus    | `> ]` flag                           | `#F5F5F5` / `#5A5A5A` |
| compartment | `subgraph`                           | `#F5EEDD` / `#E0D6BE` |

Edge kinds (6): `activates -->` (verb required), `inhibits --x` (verb
required), `catalyzes --o` (no label; source ∈ protein/complex/tf), `converts
-->` (label = enzyme name or cosubstrate pair or none; endpoints ∈
metabolite/complex), `binds ---` (no label), `indirect -.->` (verb required).
No `==>`. Layout `flowchart TD`.

Lint (in the pydantic validators): 3–8 nodes, 2–10 edges, connected, no
orphans; label ≤ 4 words with no symbols (symbols go in `math`); edge-label
rules above; no duplicate normalised labels; `stimulus` has no in-edge;
`process` has ≥ 1 in-edge; `activates` never joins two metabolites.
Chapter entity registry: same normalised label → same kind across the
chapter (hard error on conflict, re-ask the model with the registry).

## Key on cards (user requirement)

Keep the legend strip **inside the PNG** (already how `render_concept_graph`
works): a fixed-order row of the node kinds used, then the edge kinds used,
rendered at 14 px under a thin rule. Update it to the new glyphs and label the
cross head "inhibits (⊣)" so the Mermaid substitution for the standard bar is
taught on every card. Do not add a per-card text legend to the Back field;
the learned footer key is the design (split-attention finding).

## Steps

1. **Grammar in code.** `swanki/diagrams/concept_graph.py`: NodeKind =
   gene, tf, protein, complex, metabolite, process, stimulus; EdgeKind =
   activates, inhibits, catalyzes, converts, binds, indirect; ConceptEdge
   keeps `label` + `math`; add the lint validators above. Keep a
   `LEGACY_NODE_KINDS = {"enzyme": "protein", "structure": "complex",
   "condition": "stimulus"}` and `LEGACY_EDGE_KINDS = {"promotes":
   "activates"}` map with a `ConceptGraph.from_legacy(dict)` helper so old
   ledger graphs can be loaded as context.
2. **Emitter.** `swanki/diagrams/mermaid.py`: NODE_STYLE / EDGE_ARROW per the
   tables; gene labels wrapped in `<i>` (htmlLabels is on; KaTeX labels use
   `\textit{}`); legend per the section above; drop `converts ==>`.
   Update `tests/test_concept_graph.py` to the new grammar.
3. **Prompts.** In `scripts/swanki_card_enrich.py` `diagram_system()` and the
   field descriptions: enzymes ride the arrow as `converts` labels unless the
   enzyme is itself regulated (then a protein node + `catalyzes`); one
   proposition per edge; symbols in `math`; stimulus top, phenotype bottom;
   3–8 nodes; the book profiles' `diagram_focus` stay.
4. **Re-emit mode** `--regrammar` in the script: for every ledger entry with
   a png, call `concept_diagram_agent` with the card text + the legacy graph
   (translated via `from_legacy`) as context: "re-express under the new
   grammar; keep the content, fix the typing; shrink to ≤ 8 nodes". Enforce
   the chapter entity registry across the deck. Render to the SAME
   `rec["png"]` path, `storeMediaFile` under the SAME `media_name` (Back
   field unchanged, so no `updateNoteFields` needed), update the ledger
   (`graph`, `mermaid`, `grammar: "v2"`), one `sync` per book. `--dry-run`
   renders to `<stem>_v2.png` and writes nothing. Reuse the fail-fast
   per-diagram error handling from `_rerender`.
5. **Dry run** `--regrammar --dry-run --limit 10` on
   `AAA::kuchelSchaumOutlineBiochemistry2011_CH05` and on
   `AAA::feldmannYeastMolecularCell2012_CH05`; view the PNGs with Read;
   check the lint pass rate and the registry conflicts; fix prompts until the
   10 look like the exemplars in the design note.
6. **Full runs**, sequential, in the background with a log (nohup bash
   script; the harness permission gate rejected heredoc+chmod launches, so
   Write the script then `nohup bash <script> > log 2>&1 &`): Feldmann,
   Kuchel, Alcamo. Monitor with `tail -f | grep` on `=== | re-emitted= |
   Traceback`. ~374 LLM calls, ≈ 1.0 M input tokens.
7. **Verify on the server** with AnkiConnect: every `<img src>` in a
   `concept-diagram` note resolves to a media name in
   `getMediaFilesNames("*concept*.png")` (must be 0 missing); no note has
   both a book figure and a diagram; per-deck counts unchanged; spot-check
   three PNGs per book visually; then report and ask the user to sync the
   phone/Mac.
8. **Notes.** Add a dated section to [[scripts.swanki_card_enrich]] and
   [[swanki.diagrams.mermaid]] recording the v2 grammar switch; update
   [[design.concept-graph-language]] with "applied 2026-xx-xx". Do not commit
   unless the user asks (they have asked explicitly each time so far).

## Gotchas carried over

- Media basenames must stay < 120 chars (`concept_<uuid>.png` is 48).
- `tex_sanitize` maps `<`/`>` to `\lt`/`\gt` and Unicode Greek / super-
  subscript runs; keep using it for every `math` field.
- `pkill -f` patterns match the invoking shell; use `^python -u scripts/…`
  anchors.
- AnkiConnect `updateNoteFields` needs all three fields incl. `Feedback`;
  the regrammar pass should not need it at all (same media name).
- One `sync` per run at the end; if it fails with the AnkiWeb
  "email needs (re)confirming" error, the local writes are still in place;
  do not regenerate.
- `--math-pass` (LLM, moves symbols into `math`) exists but was never run;
  the regrammar pass supersedes it.

---
id: w2c8vt5nq7mk3fx9hd1lb4ry
title: Swanki Card Enrich
desc: ''
updated: 1791320400000
created: 1791320400000
---

## 2026.10.06 - Post-hoc card enrichment: bold / italic / concept diagrams

Prototype requested for Feldmann CH01-05: classify every answer for whether a
vertical concept graph would help, add one where it does (only on cards with
no existing image), and bold 1-2 key phrases plus italics per the book's
formatting -- then sync to the headless Anki.

Pipeline per note: `notesInfo` -> split each field into prose / `<img>` /
`[sound:]` -> `card_styling_agent` (verified emphasis-only, see
[[swanki.models.styling]]) -> for figure-less notes `concept_diagram_agent`
([[swanki.diagrams.concept_graph]]) -> `render_concept_graph`
([[swanki.diagrams.mermaid]]) -> rebuild fields -> `storeMediaFile` +
`updateNoteFields` (Feedback preserved verbatim) + `addTags styled
concept-diagram` -> **one** `sync` at the end. This is the surgical-edit
contract from [[swanki.audio.card_replace]]: patch live, never re-import, so
GUIDs and scheduling survive.

Media name is `concept_<card uuid>.png`, the uuid taken from the card's
existing front mp3 name, so it is collision-proof in the flat
`collection.media` namespace and stable across reruns.

**2026.10.07 -- broken images: Anki truncates media names at 120 chars.**
The first scheme was `<content_key>_<uuid>_concept.png`, 123-127 chars for
most chapters. `storeMediaFile` accepted it and silently stored a truncated
name, so the `<img src>` pointed at nothing and the user saw a broken-image
icon on the Mac; 166 of 374 diagrams were affected (Feldmann CH01's short
content key happened to fit, which is why spot checks passed). `--rename-media`
re-stored every PNG under the short name, rewrote the live Back field,
deleted the truncated entries, and synced. Rule for any future media we mint:
keep basenames well under 120 characters.

Ledger: `<ledger-dir>/<deck>/<noteId>.json` holds original fields, new
fields, the typed graph, the Mermaid source, decision + reason, bold phrases,
token usage. `--revert` restores originals from it. Default ledger dir is
under the book's `Swanki_Data` folder (`card_enrichment/`). A rerun skips
notes whose ledger says `applied`; `--force` reprocesses.

### Book profiles (same day, extended to Alcamo + Kuchel)

Typographic conventions differ per book, and MinerU strips every italic, so
the script carries a `BookProfile` per citation key (`PROFILES`): source
title, italics rules, and what kinds of graphs to expect. The profile is
picked from the deck prefix; the ledger defaults to
`<Swanki_Data>/<book key>/card_enrichment/`.

- **Feldmann** -- yeast genetics: italic uppercase genes, lowercase alleles,
  roman proteins, italic species.
- **Alcamo** (microbiology) -- genus/species italic at every mention incl. a
  genus alone; taxa above genus and informal plurals roman; bacterial genes
  `lacZ`-style italic.
- **Kuchel** (biochemistry) -- italics are nomenclature prefixes only:
  locants (*N*-, *O*-, *S*-), stereodescriptors (*cis*/*trans*, *R*/*S*,
  *D*/*L*), *sn*-, *tert*-. Kinetic symbols are already LaTeX on the cards
  and are left alone. Diagram focus: substrate ==> product with the enzyme as
  edge label, allosteric / feedback edges, folding hierarchy, and the new
  `enzyme` node kind.

Guard added after the Alcamo dry run italicised whole phrases in two
questions for emphasis: the shared template now says italics are nomenclature
only, and `_long_italics` rejects any *new* `<em>` span longer than three
words (binomials and Latin phrases are 1-3 words; prose is longer), re-asking
the model with the offending spans named.

### Two repair modes (same day)

- `--rerender` -- no LLM. Re-renders every stored graph with the current
  emitter and pushes (`storeMediaFile` under the same media name, one
  `sync`) only those whose Mermaid source changed. Used to roll the KaTeX
  safety net across all 374 diagrams after the fact. Media names are stable
  so the note fields never change; Anki picks the new bytes up by checksum.
- `--math-pass` -- LLM. Selects diagrams whose labels smell of symbols (or
  whose card has LaTeX the graph ignored), feeds the model the previous graph
  and asks it to move every symbol into `math`, then re-renders in place.
  First attempt hit `429 credit_balance_exhausted` on the OpenAI account, so
  it is written but unrun; the rerender covered the literal-underscore class
  in the meantime.

Known divergence, deliberate for the prototype: the live notes are now ahead
of the chapter `cards-with-audio.md`, the apkg, and the Zotero bundle. A full
chapter regen would drop the diagrams and styling unless this becomes a
pipeline stage. If the prototype proves useful, the next step is to move
styling into card generation and add diagrams as a stage before apkg export.

## 2026.11.16 - Shares the pipeline's v2 prompt

`diagram_system` now formats `SYSTEM_PROMPT` from
[[swanki.pipeline.concept_diagrams]] with the book profile's `diagram_focus`,
so post-hoc and in-pipeline diagrams use one grammar. New decks should get
diagrams from the pipeline stage; this script remains for styling and for the
pending re-emit of the three books' live first-grammar diagrams.

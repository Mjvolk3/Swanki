---
id: d7n2fw9hq4xs1lb3yc0e8ukm
title: Mermaid
desc: ''
updated: 1791320400000
created: 1791320400000
---

## 2026.10.06 - Emitter + renderer with a fixed visual grammar

Turns a [[swanki.diagrams.concept_graph]] into `flowchart TD` Mermaid and
renders it through `mmdc` (mermaid-cli 11.12 from the nvm node 18 install,
which bundles KaTeX). Style follows the torchcell conventions in
`torchcell/notes/torchcell.models.equivariant_cell_graph_transformer.mermaid.colors.md`:
`theme: base`, Arial, semantic `classDef` names, draw.io pastel fills with
darkened borders, `-->` for real flow and `-.->` for implicit relations,
one KaTeX block per label with `\textsf{}` words and triple-backslash row
breaks.

Grammar (also in the module docstring):

| kind       | shape         | fill / stroke                                                                                            |
|------------|---------------|----------------------------------------------------------------------------------------------------------|
| gene       | rectangle     | `#FFF2CC` / `#BCA04C`                                                                                    |
| tf         | circle        | `#FFE6CC` / `#BD8800`                                                                                    |
| protein    | rounded box   | `#E1D5E7` / `#846592`                                                                                    |
| enzyme     | trapezoid     | `#CAB8D4` / `#6E5479` (purple secondary; added for the biochemistry books, where catalysis is the point) |
| metabolite | hexagon       | `#DAE8FC` / `#5F7DA8`                                                                                    |
| process    | stadium       | `#F8CECC` / `#A24A46`                                                                                    |
| condition  | parallelogram | `#F5F5F5` / `#5A5A5A`                                                                                    |
| structure  | subroutine    | `#D5E8D4` / `#729E5A`                                                                                    |

Edges: promotes `-->`, inhibits `--x`, converts `==>`, binds `---`,
indirect `-.->`.

Decisions worth keeping:

- **Legend inside the image.** The user asked that the interaction language be
  defined in the added image. A separate `flowchart LR` legend covering only
  the kinds used is rendered and stacked under the diagram with Pillow.
  Legend swatches are chained with invisible `~~~` links; without them
  unconnected nodes stack vertically even under `LR`.
- **`edgeLabelBackground: #ffffff`.** Mermaid's base theme paints edge labels
  lavender, which clashed with the palette on the first render.
- **Math stays serif.** mermaid emits MathML in Chromium, so `\textsf{}` is
  ignored and KaTeX labels render in the browser's math font. Accepted: it
  matches torchcell's math figures.
- **KaTeX safety net (same day).** The user flagged a Kuchel diagram with
  `K_R` / `K_T` as literal underscores on edge labels: "selective usage of
  latex ... creates extra cognitive load on the learner". Two fixes:
  `ConceptEdge.math` exists now, and `node_label` / `edge_label` auto-wrap
  any plain label matching `_MATH_SMELL` (`_ ^ \ $ < > = ⁻ ⁺` or a Greek
  letter) into one KaTeX block, words in `\textsf{}`, symbols verbatim.
  `tex_sanitize` maps `<`/`>` to `\lt`/`\gt` (mermaid HTML-escapes them
  before KaTeX sees them, producing `&lt;` parse errors) and Unicode Greek to
  LaTeX commands (KaTeX rejects raw `β`). Bare single-letter variables
  ("free ligand X") do not smell and still need the model to move them into
  `math`; that is the `--math-pass` in [[scripts.swanki_card_enrich]].
- `render_concept_graph` creates `dest.parent`; the first dry run died on
  `canvas.save` because only the temp dir existed.
- Puppeteer runs with `--no-sandbox` via a per-call config file so it works
  under SLURM/containers too.

## 2026.11.16 - v2 emitter and a two-row key

`NODE_STYLE` / `EDGE_ARROW` follow the v2 tables: metabolite is a stadium,
process a hexagon, stimulus a flag, complex a framed box; `catalyzes` is
`--o`; `converts` is a plain `-->` (no thick arrow); gene labels are italic.
The key names the cross head "inhibits (⊣)".

The key is now two flowcharts (node row, edge row) stacked under the rule.
In a single flowchart the edge swatches inherited the node row's ranks: lines
bent and the label sat on the arrowhead, hiding the inhibition cross. Edge
swatches are also drawn three ranks long so the head stands clear.

`render_mermaid_png` puts mmdc's own directory on `PATH`: mmdc is an
`env node` script and the nvm bin dir is absent under SLURM, where the stage
would otherwise have failed open on every card.

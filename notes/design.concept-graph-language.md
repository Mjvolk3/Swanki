---
id: 5g8kq2mz7xw1vn3pr0ta9cdy
title: Concept Graph Design Language
desc: 'Fixed visual grammar for the per-card concept diagrams (Feldmann yeast, Schaum biochemistry)'
updated: 1792620000000
created: 1792620000000
---

## 2026.10.21 - Why a design language, and what the research says

After reviewing the 374 live diagrams the user found them "a bit inconsistent":
the same relation drawn different ways, nodes typed by feel. An audit of the
ledger graphs confirmed where the slack is. Across Feldmann (214 graphs) and
Kuchel (124):

| symptom                                           | Feldmann     | Kuchel |
|---------------------------------------------------|--------------|--------|
| `process` used as catch-all node kind             | 38% of nodes | 39%    |
| `promotes` used as catch-all edge kind            | 58% of edges | 62%    |
| distinct free-text verbs on `promotes` edges      | 30+          | 30+    |
| catalysis drawn as `promotes` + label "catalyzes" | 7            | 2      |
| inhibition words on a non-inhibit edge            | 4            | 2      |
| same label typed two ways across cards            | 1            | 0      |

So the problem is not that the model contradicts itself card to card. It is
that the glyph set means too little: a plain arrow can be "activates", "leads
to", "is converted to", "catalyzes", or "then", and the reader must parse the
label every time. A design language fixes meaning to glyphs so decoding
becomes automatic.

Three web research passes (formal notations; textbook and journal figure
conventions; learning science and notation design) converged on the same
rules. Sources are listed at the end; the load-bearing ones are SBGN
(Activity Flow and Process Description specs), Kohn MIM, KEGG/Reactome
legends, the Cell Signaling Technology legend, Nature Reviews' figure guide,
Wong's *Points of View* columns, Moody's *Physics of Notations*, and the
Nesbit & Adesope / Schroeder concept-map meta-analyses.

### Principles (each with its evidence)

1. **Shape encodes entity class; arrowhead encodes relation; colour only
   reinforces.** SBGN: "the color of objects do not carry any meaning in
   SBGN ... size is also meaningless". Nature Reviews lists "Relying solely on
   colour for definition" as a mistake. Redundant colour+shape measurably
   improves accuracy (CatPAW 2026).
2. **Line thickness is not a channel.** SBGN's 2009 rationale: "Rescaling a
   diagram can make line thicknesses and styles impossible to discern." Our
   old grammar used the thick `==>` arrow for "converts"; on a phone it is
   indistinguishable from `-->`. Dropped.
3. **Every influence edge is a labeled verb, so node-edge-node reads as a
   proposition.** Novak & Cañas: "it is the linking words that specify this
   relationship"; labeled links are one of three mechanisms behind the
   concept-map advantage (Nesbit & Adesope 2006). Dansereau's knowledge maps
   get their effect from "a common set of labeled links".
4. **Small closed vocabulary.** Ware: six hues and five or six shapes are
   reliably discriminable; Moody's graphic economy cites 7±2 symbol types.
   Each pair of kinds must differ on two visual variables (shape + fill).
5. **Direction is causality.** Top is upstream (stimulus, substrate,
   regulator), bottom is downstream (product, phenotype). SBGN quick tips:
   "plasma membrane on the top ... nucleus on the bottom, with the main flow
   of information going downward". Feedback is the only upward edge and
   leaves the spine on one side. Cycles only for real cycles.
6. **Enzymes ride the arrow, not the graph.** Every biochemistry text writes
   the enzyme beside the substrate→product arrow and cosubstrates on a side
   arrow (MSU *Cells & Molecules*, CompoundChem). An enzyme becomes a node
   only when it is itself regulated, and then it attaches by a catalysis
   circle-head (SBGN, MIM, Reactome, WikiPathways all use the open circle).
7. **One idea, 3–8 nodes.** Cell Press: "Highlight one process or make one
   point clear". Krieglstein 2022: node count did not hurt learning, poor
   organisation did. Split a long mechanism over two cards.
8. **Fixed footer key, never a per-diagram legend.** A legend that must be
   consulted is a split-attention cost (Ayres & Sweller). A key that is
   identical on every card becomes invisible after the first few; ours shows
   only the kinds used, in a fixed order.
9. **Nomenclature in labels follows the book.** Yeast: italic *GAL4* gene,
   italic *gal4Δ* allele, roman Gal4 or Gal4p protein, roman Gal⁻ phenotype
   (SGD / Trends in Genetics guide; Feldmann appendix B). Biochemistry:
   symbols and equations in KaTeX, never as plain text.
10. **Same entity, same kind, every card of a chapter.** Moody's cognitive
    integration; enforced by an entity registry at generation time.

### Glyph sheet

![](./assets/images/design.concept-graph-language.md.glyph-sheet.png)

Shapes are the closest Mermaid 11 can get to SBGN. Fills keep the torchcell
draw.io pastel palette (house style; light fills with darkened borders) but
never pair red with green, since shape already carries the class.

| kind         | meaning                                                      | Mermaid shape                 | fill / stroke         | standard borrowed                                            |
|--------------|--------------------------------------------------------------|-------------------------------|-----------------------|--------------------------------------------------------------|
| `gene`       | gene, locus, promoter, UAS, operator, mRNA                   | `[ ]` rectangle, label italic | `#FFF2CC` / `#BCA04C` | CellDesigner gene = rectangle; SBGN nucleic-acid feature     |
| `tf`         | sequence-specific transcription factor                       | `(( ))` circle                | `#FFE6CC` / `#BD8800` | house choice (CST colours TFs distinctly; no standard shape) |
| `protein`    | protein, enzyme, receptor, polymerase                        | `( )` rounded rect            | `#E1D5E7` / `#846592` | SBGN macromolecule, Reactome protein, MIM                    |
| `complex`    | multi-subunit assembly, nucleosome, ribosome, cell structure | `[[ ]]` framed rect           | `#CAB8D4` / `#6E5479` | SBGN complex (cut-corner box approximated)                   |
| `metabolite` | small molecule, substrate, product, cofactor, ion            | `([ ])` stadium               | `#DAE8FC` / `#5F7DA8` | SBGN PD v2.1 simple chemical is literally "stadium"          |
| `process`    | phenotype, outcome, process, state                           | `{{ }}` hexagon               | `#F8CECC` / `#A24A46` | SBGN phenotype "elongated hexagon"                           |
| `stimulus`   | environmental condition, perturbation, signal, mutation      | `> ]` flag                    | `#F5F5F5` / `#5A5A5A` | SBGN perturbing agent (concave hexagon approximated)         |
| compartment  | nucleus, membrane, mitochondrion                             | `subgraph`                    | `#F5EEDD` / `#E0D6BE` | SBGN compartment; Nature "membrane and nucleus as landmarks" |

Changes from the first grammar: `structure` and `enzyme` are gone (structures
are complexes; enzymes are proteins identified by their catalysis arc);
`metabolite` and `process` swap shapes to match SBGN (stadium = chemical,
hexagon = phenotype); `condition` is renamed `stimulus`.

| kind        | meaning                                                    | Mermaid                                          | head         | standard borrowed                                                                    |
|-------------|------------------------------------------------------------|--------------------------------------------------|--------------|--------------------------------------------------------------------------------------|
| `activates` | activates, induces, recruits, is required for, leads to    | `-->` + verb                                     | filled arrow | SBGN AF positive influence; Alon →                                                   |
| `inhibits`  | represses, blocks, sequesters, degrades, feedback-inhibits | `--x` + verb                                     | cross        | SBGN / KEGG / Reactome / CST bar ⊣ (Mermaid has no bar; issue #3576 open since 2022) |
| `catalyzes` | enzyme node onto the product of its reaction               | `--o`                                            | circle       | SBGN PD, MIM, Reactome, WikiPathways catalysis circle                                |
| `converts`  | substrate → product, step A → step B                       | `-->` + enzyme name or cosubstrate pair as label | filled arrow | SBGN production; KEGG reaction; textbook spine                                       |
| `binds`     | physical association, "bound at", "part of"                | `---`                                            | none         | KEGG binding/association; MIM                                                        |
| `indirect`  | multi-step, inferred, mechanism unstated                   | `-.->` + verb                                    | dotted arrow | KEGG indirect `..>`; CST tentative; BioTapestry inferred                             |

`activates` and `converts` share a head on purpose: SBGN AF collapses
production and stimulation into "positive influence", and KEGG disambiguates
by endpoint type. The lint rule does the same: `converts` endpoints must be
metabolites (or complexes for assembly steps); `activates` must not join two
metabolites.

Label rules: `activates`, `inhibits`, `indirect` require a 1–3 word verb.
`converts` carries the enzyme name or the cosubstrate pair ("ATP → ADP"), or
nothing. `catalyzes` and `binds` carry no label. Node labels are ≤ 4 words;
symbols go in `math` (KaTeX), never in the label.

### Two exemplars

Feldmann, the GAL switch (Activity-Flow style). Stimulus and inducer at the
top, transcription at the bottom, repression as cross-heads, the TF bound at
its UAS by a plain line.

![](./assets/images/design.concept-graph-language.md.example-feldmann-gal-switch.png)

Kuchel, PFK-1 regulation (Process-Description-lite). The conversion carries
its cosubstrate pair; PFK-1 is a node only because it is the regulated
entity, attached by the catalysis circle; allosteric effectors act on the
enzyme with cross and arrow heads; the rest of glycolysis is one dotted edge.

![](./assets/images/design.concept-graph-language.md.example-kuchel-pfk1.png)

### Lint rules (mechanical, enforced in the pydantic model)

1. 3 ≤ nodes ≤ 8; 2 ≤ edges ≤ 10; graph connected; no orphan node.
2. Every `activates` / `inhibits` / `indirect` edge has a verb label of ≤ 3
   words; `catalyzes` and `binds` have none.
3. `converts` endpoints ∈ {metabolite, complex}; `catalyzes` source ∈
   {protein, complex, tf}; `activates` never joins two metabolites.
4. Node label ≤ 4 words, no symbols (`_ ^ \ < > =`, Greek, super/subscripts);
   those go in `math`.
5. No two nodes with the same normalised label; no node whose label is the
   question stem.
6. A `process` node must have ≥ 1 in-edge; a `stimulus` node must have ≥ 1
   out-edge and no in-edge.
7. Chapter entity registry: a label seen earlier in the chapter keeps its
   kind; conflict is an error on the later card.
8. Layout `flowchart TD`; only `inhibits` edges may point upward.

### Key on every card (decision 2026.10.21)

The user approved the language and required that "some sort of key needs to
be on cards with graphs". The key stays inside the PNG as the footer strip
(fixed order, only the kinds used, 14 px, under a thin rule), updated to
these glyphs, with the cross head labelled "inhibits (⊣)" so the Mermaid
substitution for the standard bar is taught on every card. No separate text
legend in the Back field. Rollout plan:
[[plan.concept-graph-design-language-v2.2026.10.21]].

### What this means for the live decks

The 374 live diagrams were generated under the first grammar. Moving them to
this language needs the model to re-emit each graph (the kind sets differ,
so a re-render alone cannot do it). Estimated cost is in line with the first
pass (~1.0 M input tokens for the three books). Until the user approves, the
language is a proposal; the code still carries the first grammar.

### Sources

Formal notations: SBGN PD L1 v2.1 (<https://sbgn.github.io/downloads/specifications/pd_level1_version2_1.pdf>),
SBGN AF L1 v1.2 and ER L1 v2.0 (<https://sbgn.github.io/specifications>),
Le Novère et al. 2009 Nat Biotechnol (<http://dbkgroup.org/Papers/lenovere_sbgn_nbt09.pdf>),
Vogt et al. 2013 PD→AF (<https://pmc.ncbi.nlm.nih.gov/articles/PMC4228393/>),
Touré et al. 2018 SBGN quick tips (<https://pmc.ncbi.nlm.nih.gov/articles/PMC5813898/>),
Kohn MIM (<https://pmc.ncbi.nlm.nih.gov/articles/PMC1345641/>),
CellDesigner process diagram (<https://celldesigner.org/documents/ProcessDiagram.html>),
KEGG legend (<https://www.genome.jp/kegg/document/help_pathway.html>),
Reactome key (<https://reactome.org/userguide/pathway-browser>),
GPML2021 (<https://pathvisio.org/documentation/Whats-New-GPML2021.html>),
BioTapestry (<https://pmc.ncbi.nlm.nih.gov/articles/PMC2762351/>),
SBOL Visual 3.0 (<https://sbolstandard.org/docs/SBOL-Visual-3.0.pdf>),
Mermaid flowchart syntax (<https://mermaid.js.org/syntax/flowchart.html>) and
inhibitory-arrow issue (<https://github.com/mermaid-js/mermaid/issues/3576>).

Textbook and journal conventions: CST pathway legend
(<https://learn.cellsignal.com/hubfs/poster-cell-biology-pathway.pdf>),
Nature Reviews artwork guide (<https://www.nature.com/documents/natrev-artworkguide.pdf>),
Cell Press graphical abstract guide (<https://crosstalk.cell.com/hubfs/Files/GA_guide.pdf>),
Wong *Arrows* (<https://halfonlab.ccr.buffalo.edu/PointsOfView/arrows.nmeth.1676.pdf>) and
*Color blindness* (<https://halfonlab.ccr.buffalo.edu/PointsOfView/colorblindness.pdf>),
IUBMB enzyme nomenclature guide (<https://iubmb.org/wp-content/uploads/sites/10116/2018/11/A-Brief-Guide-to-Enzyme-Classification-and-Nomenclature-rev.pdf>),
MSU cosubstrate curved-arrow convention (<https://openbooks.lib.msu.edu/cellsandmolecules/chapter/introduction-to-energy-metabolism/>),
CompoundChem arrows (<https://www.compoundchem.com/wp-content/uploads/2022/12/A-short-guide-to-arrows-in-chemistry.pdf>),
yeast nomenclature (<https://heyerlab.ucdavis.edu/wp-content/uploads/2013/08/Saccharomyces_cerevisiae.pdf>),
BioRender arrow taxonomy (<https://www.biorender.com/template/icon-pack-arrow-types>),
"25 Years of Pathway Figures" (<https://www.biorxiv.org/content/10.1101/2020.05.29.124503.full.pdf>).

Learning science and notation design: Nesbit & Adesope 2006
(<https://www.sfu.ca/~jcnesbit/research/NesbitAdesope2006.pdf>),
Schroeder et al. 2018 (<https://link.springer.com/article/10.1007/s10648-017-9403-9>),
Novak & Cañas (<https://cmap.ihmc.us/docs/theory-of-concept-maps.php>),
O'Donnell, Dansereau & Hall 2002 (<https://www.sfu.ca/~jcnesbit/EDUC220/ThinkPaper/OdonnellDansereau2002.pdf>),
Ayres & Sweller split-attention (<https://www.davidlewisphd.com/courses/EDD8121/readings/2006-AyersSweller.pdf>),
Krieglstein et al. 2022 (<https://pmc.ncbi.nlm.nih.gov/articles/PMC8788906/>),
Moody 2009 Physics of Notations (<https://www.researchgate.net/publication/220071545>),
Guerreiro et al. 2023 (<https://arxiv.org/pdf/2304.08654>),
Tversky 2011 *Visualizing Thought* (<https://mechanism.ucsd.edu/bill/teaching/F12/cs200/Readings/tversky.visualizingthought.2010.pdf>),
Alikhani & Stone 2018 *Arrows are the Verbs of Diagrams* (<https://aclanthology.org/C18-1301.pdf>),
Kobourov et al. 2015 Gestalt in graph drawing (<https://link.springer.com/chapter/10.1007/978-3-319-27261-0_50>),
Wilke colour pitfalls (<https://clauswilke.com/dataviz/color-pitfalls.html>),
CatPAW 2026 redundant encoding (<https://arxiv.org/abs/2602.06792>),
MermaidSeqBench LLM failure modes (<https://arxiv.org/html/2511.14967v2>).

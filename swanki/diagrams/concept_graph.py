"""
swanki/diagrams/concept_graph.py
[[swanki.diagrams.concept_graph]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/diagrams/concept_graph.py
Test file: tests/test_concept_graph.py

Structured concept-graph models for flashcard answers.

The LLM never writes Mermaid. It emits nodes/edges typed by a small, fixed
vocabulary (``NodeKind`` / ``EdgeKind``) and the emitter in
[[swanki.diagrams.mermaid]] turns that into Mermaid deterministically. That is
what keeps the visual language identical across every card: a transcription
factor is always the same shape and colour, inhibition is always the same
arrowhead, and the legend is derived from the kinds actually used.

The vocabulary and the lint rules enforced by the validators are the design
language in [[design.concept-graph-language]] (v2, approved 2026-10-21).
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

NodeKind = Literal[
    "gene", "tf", "protein", "complex", "metabolite", "process", "stimulus"
]

EdgeKind = Literal[
    "activates", "inhibits", "catalyzes", "converts", "binds", "indirect"
]

VERB_EDGES = frozenset({"activates", "inhibits", "indirect"})
UNLABELED_EDGES = frozenset({"catalyzes", "binds"})
CONVERT_ENDPOINTS = frozenset({"metabolite", "complex"})
CATALYSTS = frozenset({"protein", "complex", "tf"})
MAX_LABEL_WORDS = 4
MAX_VERB_WORDS = 3

_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,23}$")
_SYMBOL_RE = re.compile(r"[_^\\$<>=⁰¹²³⁴-⁹⁺⁻ⁿ₀-₉₊₋α-ωΑ-Ω]")
_NORM_RE = re.compile(r"[^a-z0-9]+")


def normalize_label(label: str) -> str:
    """Case- and punctuation-insensitive key for the entity registry."""
    return _NORM_RE.sub(" ", label.lower()).strip()


class ConceptNode(BaseModel):
    """One entity in the answer's concept graph."""

    id: str = Field(
        description="Short identifier, letters/digits/underscore, starts with a "
        "letter (e.g. GAL4, Gal80, glucose). Unique within the graph."
    )
    label: str = Field(
        description="Display text, at most 4 plain WORDS (no LaTeX, no HTML, no "
        "symbols, subscripts or Greek letters); the entity's name as the card "
        "wrote it. May be empty when `math` carries the whole label."
    )
    kind: NodeKind = Field(
        description="gene = gene, locus, promoter, UAS, operator, mRNA; "
        "tf = sequence-specific transcription factor; "
        "protein = protein, enzyme, receptor, polymerase; "
        "complex = multi-subunit assembly, ribosome, nucleosome, organelle or "
        "other cell structure, an engineered system or organism acting as one "
        "unit; "
        "metabolite = small molecule, substrate, product, cofactor, ion, "
        "feedstock, chemical product; "
        "process = process, phenotype, outcome or state that something else "
        "brings about (transcription, growth arrest, lower yield, higher "
        "cost) -- it must have at least one incoming edge; "
        "stimulus = environmental condition, perturbation, signal, mutation, "
        "constraint or other root cause -- it has outgoing edges only."
    )
    math: str | None = Field(
        default=None,
        description="LaTeX (no $ delimiters) rendered under the label. REQUIRED "
        "for anything the source would typeset as math: variables, constants "
        "(K_m, k_{cat}), equations and inequalities (\\Delta G < 0), "
        "Greek-letter positions, ratios, quantities with units. Never put such "
        "symbols in `label`.",
    )


class ConceptEdge(BaseModel):
    """A directed relationship between two nodes."""

    source: str = Field(description="id of the source node")
    target: str = Field(description="id of the target node")
    kind: EdgeKind = Field(
        description="activates = activates / induces / recruits / is required "
        "for / leads to (verb label REQUIRED); "
        "inhibits = represses / blocks / sequesters / degrades / limits (verb "
        "label REQUIRED); "
        "catalyzes = a protein, complex or tf node acting as the catalyst of a "
        "reaction, drawn onto the reaction's product (NO label); "
        "converts = substrate to product or assembly step, both endpoints "
        "metabolite or complex; the label is the enzyme name or cosubstrate "
        "pair, or nothing; "
        "binds = physical association, 'bound at', 'part of' (NO label); "
        "indirect = multi-step or inferred influence whose mechanism the "
        "answer leaves unstated (verb label REQUIRED)."
    )
    label: str | None = Field(
        default=None,
        description="1-3 plain words. A verb for activates / inhibits / "
        "indirect ('phosphorylates', 'raises cost of'); the enzyme name or "
        "cosubstrate pair for converts; omitted for catalyzes and binds. "
        "Symbols go in `math`.",
    )
    math: str | None = Field(
        default=None,
        description="Optional LaTeX edge annotation (no $ delimiters) for a "
        "constant, rate, or variable on the edge, e.g. 'K_R', 'k_{cat}'. Use "
        "this, never `label`, for anything with a symbol, subscript, "
        "superscript, or Greek letter.",
    )


class ConceptGroup(BaseModel):
    """A named compartment drawn around member nodes."""

    name: str = Field(description="Compartment title, plain words")
    members: list[str] = Field(description="ids of nodes inside the box")


class ConceptGraph(BaseModel):
    """A small directed graph that restates a card's answer visually."""

    nodes: list[ConceptNode] = Field(min_length=3, max_length=8)
    edges: list[ConceptEdge] = Field(min_length=2, max_length=10)
    groups: list[ConceptGroup] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def _check_references(self) -> "ConceptGraph":
        ids = [n.id for n in self.nodes]
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate node ids: {ids}")
        bad = [i for i in ids if not _ID_RE.match(i)]
        if bad:
            raise ValueError(f"node ids must match {_ID_RE.pattern}: {bad}")
        known = set(ids)
        for e in self.edges:
            if e.source not in known or e.target not in known:
                raise ValueError(
                    f"edge {e.source}->{e.target} references an unknown node id"
                )
            if e.source == e.target:
                raise ValueError(f"self-loop on {e.source}")
        seen_members: set[str] = set()
        for g in self.groups:
            for m in g.members:
                if m not in known:
                    raise ValueError(f"group {g.name!r} references unknown id {m}")
                if m in seen_members:
                    raise ValueError(f"node {m} is in more than one group")
                seen_members.add(m)
        return self

    @model_validator(mode="after")
    def _lint_nodes(self) -> "ConceptGraph":
        seen: dict[str, str] = {}
        for n in self.nodes:
            if not n.label.strip() and not n.math:
                raise ValueError(f"node {n.id} has neither label nor math")
            if len(n.label.split()) > MAX_LABEL_WORDS:
                raise ValueError(
                    f"node {n.id} label {n.label!r} exceeds {MAX_LABEL_WORDS} words"
                )
            if _SYMBOL_RE.search(n.label):
                raise ValueError(
                    f"node {n.id} label {n.label!r} carries symbols; move them "
                    "to `math`"
                )
            key = normalize_label(n.label)
            if key and key in seen:
                raise ValueError(
                    f"nodes {seen[key]} and {n.id} share the label {n.label!r}"
                )
            if key:
                seen[key] = n.id
        return self

    @model_validator(mode="after")
    def _lint_edges(self) -> "ConceptGraph":
        kind = {n.id: n.kind for n in self.nodes}
        for e in self.edges:
            where = f"{e.kind} edge {e.source}->{e.target}"
            words = len((e.label or "").split())
            if e.label and _SYMBOL_RE.search(e.label):
                raise ValueError(f"{where} label carries symbols; use `math`")
            if e.kind in VERB_EDGES and not 1 <= words <= MAX_VERB_WORDS:
                raise ValueError(
                    f"{where} needs a verb label of 1-{MAX_VERB_WORDS} words"
                )
            if e.kind in UNLABELED_EDGES and (e.label or e.math):
                raise ValueError(f"{where} must not carry a label")
            if e.kind == "converts":
                if words > MAX_LABEL_WORDS:
                    raise ValueError(f"{where} label exceeds {MAX_LABEL_WORDS} words")
                ends = {kind[e.source], kind[e.target]}
                if not ends <= CONVERT_ENDPOINTS:
                    raise ValueError(
                        f"{where} must join metabolite/complex nodes, got "
                        f"{kind[e.source]}->{kind[e.target]}; use activates with "
                        "a verb for other step chains"
                    )
            if e.kind == "catalyzes" and kind[e.source] not in CATALYSTS:
                raise ValueError(
                    f"{where} source must be protein/complex/tf, got {kind[e.source]}"
                )
            if (
                e.kind == "activates"
                and kind[e.source] == kind[e.target] == "metabolite"
            ):
                raise ValueError(
                    f"{where} joins two metabolites; use converts for "
                    "substrate -> product"
                )
        return self

    @model_validator(mode="after")
    def _lint_topology(self) -> "ConceptGraph":
        ids = {n.id for n in self.nodes}
        parent = {i: i for i in ids}

        def find(i: str) -> str:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for e in self.edges:
            parent[find(e.source)] = find(e.target)
        if len({find(i) for i in ids}) > 1:
            touched = {e.source for e in self.edges} | {e.target for e in self.edges}
            orphans = sorted(ids - touched)
            raise ValueError(
                f"nodes with no edges: {orphans}"
                if orphans
                else "graph is not connected; every node must reach every other"
            )
        targets = {e.target for e in self.edges}
        sources = {e.source for e in self.edges}
        for n in self.nodes:
            if n.kind == "process" and n.id not in targets:
                raise ValueError(
                    f"process node {n.id} has no incoming edge; a root cause "
                    "is a stimulus"
                )
            if n.kind == "stimulus" and (n.id in targets or n.id not in sources):
                raise ValueError(
                    f"stimulus node {n.id} must have outgoing edges only; "
                    "something that is caused is a process"
                )
        return self

    def kinds_by_label(self) -> dict[str, str]:
        """Normalised label -> node kind, for the document entity registry."""
        return {
            normalize_label(n.label): n.kind
            for n in self.nodes
            if normalize_label(n.label)
        }


class CardDiagramDecision(BaseModel):
    """Classification of one card plus, when applicable, its concept graph."""

    applicable: bool = Field(
        description="True only when the ANSWER describes relationships between "
        "three or more entities -- a regulatory network, pathway, signalling "
        "cascade, causal or dependency chain, trade-off with a stated "
        "mechanism, ordered sequence of steps -- such that a vertical graph "
        "would let a reader grasp the answer faster than the prose. False for "
        "definitions, single facts, numbers, dates, history, lists without "
        "relations, and two-item comparisons."
    )
    reason: str = Field(description="One sentence justifying the decision.")
    graph: ConceptGraph | None = Field(
        default=None,
        description="Required when applicable is true; must encode only what the "
        "card's question and answer state -- no added facts.",
    )

    @model_validator(mode="after")
    def _graph_matches_decision(self) -> "CardDiagramDecision":
        if self.applicable and self.graph is None:
            raise ValueError("applicable=true requires a graph")
        if not self.applicable:
            self.graph = None
        return self

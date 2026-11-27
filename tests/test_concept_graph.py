"""
tests/test_concept_graph.py
[[tests.test_concept_graph]]
https://github.com/Mjvolk3/Swanki/tree/main/tests/test_concept_graph.py
Test file: N/A

Tests for the concept-graph models and the deterministic Mermaid emitter.
"""

import pytest
from pydantic import ValidationError

from swanki.diagrams.concept_graph import (
    CardDiagramDecision,
    ConceptEdge,
    ConceptGraph,
    ConceptNode,
)
from swanki.diagrams.mermaid import emit_legend, emit_mermaid, node_label


def _gal() -> ConceptGraph:
    return ConceptGraph(
        nodes=[
            ConceptNode(id="glc", label="glucose present", kind="stimulus"),
            ConceptNode(id="gal", label="galactose", kind="metabolite"),
            ConceptNode(id="Gal80", label="Gal80", kind="protein"),
            ConceptNode(id="Gal4", label="Gal4", kind="tf"),
            ConceptNode(id="UAS", label="UAS GAL", kind="gene"),
            ConceptNode(id="tx", label="GAL1 transcription", kind="process"),
        ],
        edges=[
            ConceptEdge(source="glc", target="tx", kind="inhibits", label="represses"),
            ConceptEdge(
                source="gal", target="Gal80", kind="indirect", label="relieves"
            ),
            ConceptEdge(
                source="Gal80", target="Gal4", kind="inhibits", label="sequesters"
            ),
            ConceptEdge(source="Gal4", target="UAS", kind="binds"),
            ConceptEdge(source="Gal4", target="tx", kind="activates", label="induces"),
        ],
    )


def _nodes(*kinds: str) -> list[ConceptNode]:
    return [
        ConceptNode(id=f"n{i}", label=f"node {i}", kind=k) for i, k in enumerate(kinds)
    ]


def test_emit_mermaid_uses_fixed_grammar():
    src = emit_mermaid(_gal())
    assert src.splitlines()[1] == "flowchart TD"
    assert 'UAS["<i>UAS GAL</i>"]:::gene' in src
    assert 'Gal4(("Gal4")):::tf' in src
    assert 'gal(["galactose"]):::metabolite' in src
    assert 'tx{{"GAL1 transcription"}}:::process' in src
    assert 'glc>"glucose present"]:::stimulus' in src
    assert 'Gal4 -->|"induces"| tx' in src
    assert 'Gal80 --x|"sequesters"| Gal4' in src
    assert 'gal -.->|"relieves"| Gal80' in src
    assert "Gal4 --- UAS" in src
    assert "==>" not in src
    assert "classDef tf fill:#FFE6CC,stroke:#BD8800" in src
    # only kinds in use get a classDef
    assert "classDef complex" not in src


def test_regulated_enzyme_is_a_protein_with_a_catalysis_head():
    g = ConceptGraph(
        nodes=[
            ConceptNode(id="f6p", label="fructose 6-phosphate", kind="metabolite"),
            ConceptNode(id="fbp", label="fructose 1,6-bisphosphate", kind="metabolite"),
            ConceptNode(id="pfk", label="PFK-1", kind="protein"),
            ConceptNode(id="atp", label="ATP", kind="metabolite"),
        ],
        edges=[
            ConceptEdge(
                source="f6p", target="fbp", kind="converts", label="ATP to ADP"
            ),
            ConceptEdge(source="pfk", target="fbp", kind="catalyzes"),
            ConceptEdge(source="atp", target="pfk", kind="inhibits", label="inhibits"),
        ],
    )
    src = emit_mermaid(g)
    assert 'pfk("PFK-1"):::protein' in src
    assert "pfk --o fbp" in src
    assert 'f6p -->|"ATP to ADP"| fbp' in src


def test_legend_covers_only_used_kinds_and_names_the_bar():
    nodes, edges = emit_legend({"gene", "tf"}, {"inhibits"})
    src = nodes + edges
    assert "--x" in edges and "--x" not in nodes
    assert '"TF"' in src and "gene / DNA element" in src
    assert "metabolite" not in src
    assert "----x" in src and "-...->" not in src
    assert "inhibits (⊣)" in src


def test_math_label_is_single_katex_block_with_triple_backslash_breaks():
    node = ConceptNode(
        id="nuc", label="core nucleosome", kind="complex", math="146\\ \\text{bp}"
    )
    label = node_label(node)
    assert label.startswith("$$\\begin{gathered}") and label.endswith(
        "\\end{gathered}$$"
    )
    assert "\\textsf{core nucleosome}\\\\\\ 146" in label


def test_gene_math_label_is_italic():
    node = ConceptNode(id="g", label="GAL1 promoter", kind="gene", math="-200")
    assert "\\textit{GAL1 promoter}" in node_label(node)


def test_edge_math_renders_as_katex():
    g = ConceptGraph(
        nodes=[
            ConceptNode(id="X", label="free ligand", kind="metabolite", math="X"),
            ConceptNode(id="R", label="relaxed conformation", kind="complex"),
            ConceptNode(id="T", label="tense conformation", kind="complex"),
        ],
        edges=[
            ConceptEdge(source="R", target="T", kind="converts", math="L"),
            ConceptEdge(source="X", target="R", kind="activates", label="stabilises"),
        ],
    )
    src = emit_mermaid(g)
    assert 'R -->|"$$L$$"| T' in src


def test_tex_sanitize_groups_unicode_scripts_and_maps_symbols():
    from swanki.diagrams.mermaid import tex_sanitize

    assert tex_sanitize("Fe²⁺") == "Fe^{2+}"
    assert tex_sanitize("A⁻") == "A^{-}"
    assert tex_sanitize("H₂O") == "H_{2}O"
    assert tex_sanitize("ΔG < 0") == "\\Delta G \\lt  0"
    assert tex_sanitize("β6") == "\\beta 6"


def test_plain_label_wraps_long_text():
    node = ConceptNode(
        id="x", label="ATP-dependent chromatin remodeling complex", kind="protein"
    )
    assert "<br/>" in node_label(node)


def test_graph_rejects_dangling_edge_and_orphans():
    with pytest.raises(ValidationError, match="unknown node id"):
        ConceptGraph(
            nodes=_nodes("gene", "gene", "gene"),
            edges=[
                ConceptEdge(source="n0", target="n1", kind="binds"),
                ConceptEdge(source="n1", target="Z", kind="binds"),
            ],
        )
    with pytest.raises(ValidationError, match="no edges"):
        ConceptGraph(
            nodes=_nodes("gene", "gene", "gene"),
            edges=[
                ConceptEdge(source="n0", target="n1", kind="binds"),
                ConceptEdge(source="n1", target="n0", kind="binds"),
            ],
        )


def test_graph_rejects_disconnected_components():
    with pytest.raises(ValidationError, match="not connected"):
        ConceptGraph(
            nodes=_nodes("gene", "gene", "gene", "gene"),
            edges=[
                ConceptEdge(source="n0", target="n1", kind="binds"),
                ConceptEdge(source="n2", target="n3", kind="binds"),
            ],
        )


@pytest.mark.parametrize(
    ("kinds", "edges", "match"),
    [
        # influence edges need a verb
        (
            ("tf", "gene", "gene"),
            [("n0", "n1", "activates", None), ("n0", "n2", "binds", None)],
            "verb label",
        ),
        # binds / catalyzes carry none
        (
            ("tf", "gene", "gene"),
            [("n0", "n1", "binds", "at"), ("n0", "n2", "binds", None)],
            "must not carry",
        ),
        # converts joins metabolites or complexes
        (
            ("gene", "process", "tf"),
            [("n0", "n1", "converts", None), ("n2", "n0", "binds", None)],
            "metabolite/complex",
        ),
        # catalysts are macromolecules
        (
            ("metabolite", "metabolite", "metabolite"),
            [("n0", "n1", "catalyzes", None), ("n1", "n2", "converts", None)],
            "source must be",
        ),
        # substrate -> product is converts, not activates
        (
            ("metabolite", "metabolite", "metabolite"),
            [("n0", "n1", "activates", "becomes"), ("n1", "n2", "converts", None)],
            "two metabolites",
        ),
        # a process is caused by something
        (
            ("process", "process", "process"),
            [("n0", "n1", "activates", "causes"), ("n1", "n2", "activates", "causes")],
            "no incoming",
        ),
        # a stimulus is never caused
        (
            ("stimulus", "stimulus", "process"),
            [("n0", "n1", "activates", "causes"), ("n1", "n2", "activates", "causes")],
            "outgoing edges only",
        ),
    ],
)
def test_lint_rules(kinds, edges, match):
    with pytest.raises(ValidationError, match=match):
        ConceptGraph(
            nodes=_nodes(*kinds),
            edges=[
                ConceptEdge(source=s, target=t, kind=k, label=lb)
                for s, t, k, lb in edges
            ],
        )


def test_node_label_lint():
    edges = [
        ConceptEdge(source="a", target="b", kind="binds"),
        ConceptEdge(source="b", target="c", kind="binds"),
    ]

    def graph(label_a: str, label_b: str = "b") -> ConceptGraph:
        return ConceptGraph(
            nodes=[
                ConceptNode(id="a", label=label_a, kind="protein"),
                ConceptNode(id="b", label=label_b, kind="protein"),
                ConceptNode(id="c", label="c", kind="protein"),
            ],
            edges=edges,
        )

    with pytest.raises(ValidationError, match="exceeds 4 words"):
        graph("one two three four five")
    with pytest.raises(ValidationError, match="carries symbols"):
        graph("K_m of enzyme")
    with pytest.raises(ValidationError, match="share the label"):
        graph("Gal4", "gal4")


def test_graph_size_bounds():
    with pytest.raises(ValidationError):
        ConceptGraph(
            nodes=_nodes(*["protein"] * 9),
            edges=[
                ConceptEdge(source=f"n{i}", target=f"n{i + 1}", kind="binds")
                for i in range(8)
            ],
        )


def test_decision_requires_graph_when_applicable():
    with pytest.raises(ValidationError, match="requires a graph"):
        CardDiagramDecision(applicable=True, reason="x")
    d = CardDiagramDecision(applicable=False, reason="definition", graph=_gal())
    assert d.graph is None

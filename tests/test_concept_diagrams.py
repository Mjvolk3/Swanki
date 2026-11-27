"""
tests/test_concept_diagrams.py
[[tests.test_concept_diagrams]]
https://github.com/Mjvolk3/Swanki/tree/main/tests/test_concept_diagrams.py
Test file: tests/test_concept_diagrams.py

Tests for the concept-diagram pipeline stage (classifier and renderer mocked).
"""

from pathlib import Path

import pytest

from swanki.diagrams.concept_graph import (
    CardDiagramDecision,
    ConceptEdge,
    ConceptGraph,
    ConceptNode,
)
from swanki.models.cards import CardContent, PlainCard
from swanki.pipeline import concept_diagrams as cd


def _graph(kind: str = "protein", extra: int = 1) -> ConceptGraph:
    """Gal80 -| Gal4 -- UAS plus ``extra`` genes bound by Gal4."""
    more = [ConceptNode(id=f"g{i}", label=f"GAL{i}", kind="gene") for i in range(extra)]
    return ConceptGraph(
        nodes=[
            ConceptNode(id="a", label="Gal80", kind=kind),
            ConceptNode(id="b", label="Gal4", kind="tf"),
            ConceptNode(id="c", label="UAS", kind="gene"),
            *more,
        ],
        edges=[
            ConceptEdge(source="a", target="b", kind="inhibits", label="sequesters"),
            ConceptEdge(source="b", target="c", kind="binds"),
            *[ConceptEdge(source="b", target=n.id, kind="binds") for n in more],
        ],
    )


def _card(text: str = "How is Gal4 held inactive?", **front) -> PlainCard:
    return PlainCard(
        front=CardContent(text=text, **front),
        back=CardContent(text="Gal80 sequesters Gal4 bound at the UAS."),
        tags=["t"],
    )


@pytest.fixture
def rendered(monkeypatch):
    calls: list[Path] = []

    def fake_render(graph, dest):
        calls.append(dest)
        return "flowchart TD"

    monkeypatch.setattr(cd, "render_concept_graph", fake_render)
    return calls


def test_applicable_card_gets_a_diagram_and_others_do_not(
    monkeypatch, rendered, tmp_path
):
    yes, no, figure = _card(), _card("What year?"), _card(image_path="fig.png")
    decisions = {
        yes.card_id: CardDiagramDecision(
            applicable=True, reason="network", graph=_graph()
        ),
        no.card_id: CardDiagramDecision(applicable=False, reason="single fact"),
    }
    monkeypatch.setattr(cd, "_decide", lambda card, *a, **k: decisions[card.card_id])

    cards, audit = cd.run_concept_diagrams(
        [yes, no, figure], "m", tmp_path, source="a paper", max_workers=1
    )

    assert yes.diagram_path == f"concept-diagrams/concept_{yes.card_id}.png"
    assert no.diagram_path is None and figure.diagram_path is None
    assert [a.verdict for a in audit] == ["diagram", "not_applicable", "skipped"]
    assert rendered == [tmp_path / yes.diagram_path]
    assert "![Concept diagram](concept-diagrams/concept_" in yes.to_md()


def test_classifier_failure_ships_the_card_plain(monkeypatch, rendered, tmp_path):
    card = _card()

    def boom(*a, **k):
        raise ValueError("lint")

    monkeypatch.setattr(cd, "_decide", boom)
    _cards, audit = cd.run_concept_diagrams([card], "m", tmp_path, source="s")
    assert card.diagram_path is None and audit[0].verdict == "failed"


def test_registry_conflict_triggers_one_reask(monkeypatch, rendered, tmp_path):
    cards = [_card(f"q{i}?") for i in range(3)]
    odd = cards[2].card_id
    extras: list[str] = []

    def decide(card, model, instructions, extra=""):
        if extra:
            extras.append(extra)
            return CardDiagramDecision(applicable=True, reason="r", graph=_graph())
        kind = "complex" if card.card_id == odd else "protein"
        return CardDiagramDecision(applicable=True, reason="r", graph=_graph(kind))

    monkeypatch.setattr(cd, "_decide", decide)
    _cards, audit = cd.run_concept_diagrams(
        cards, "m", tmp_path, source="s", max_workers=1
    )

    assert len(extras) == 1 and '"gal80": "protein"' in extras[0]
    assert [a.registry_reask for a in audit] == [False, False, True]
    assert audit[2].graph["nodes"][0]["kind"] == "protein"


def test_cloze_cards_are_skipped():
    assert cd._eligible(_card("The {{c1::TF}} binds."), True) == "cloze card"


def test_small_graphs_and_the_cap_are_filtered(monkeypatch, rendered, tmp_path):
    cards = [_card(f"q{i}?") for i in range(4)]
    sizes = dict(zip((c.card_id for c in cards), (0, 1, 2, 3)))
    monkeypatch.setattr(
        cd,
        "_decide",
        lambda card, *a, **k: CardDiagramDecision(
            applicable=True, reason="r", graph=_graph(extra=sizes[card.card_id])
        ),
    )
    _cards, audit = cd.run_concept_diagrams(
        cards, "m", tmp_path, source="s", min_nodes=4, max_fraction=0.5, max_workers=1
    )
    # 3-node graph fails min_nodes; the cap keeps the 2 largest of 4 cards
    assert [a.verdict for a in audit] == ["filtered", "filtered", "diagram", "diagram"]
    assert "fewer than 4 nodes" in audit[0].reason and "max_fraction" in audit[1].reason

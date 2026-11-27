"""
swanki/pipeline/concept_diagrams.py
[[swanki.pipeline.concept_diagrams]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/pipeline/concept_diagrams.py
Test file: tests/test_concept_diagrams.py

Pipeline stage that classifies each finished card for whether its answer reads
faster as a concept graph and, when it does, renders one onto the card back.

Runs after the correctness and image-leak gates so only final card text is
classified, and before any markdown / .apkg is written so the diagram ships in
every downstream artifact. The model emits a typed ``ConceptGraph``
([[swanki.diagrams.concept_graph]]); shape, colour and arrowhead are assigned
deterministically by [[swanki.diagrams.mermaid]]. Cards are never dropped or
reworded here: a card whose graph cannot be produced simply ships without one.
"""

import json
import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ..diagrams.concept_graph import CardDiagramDecision, ConceptGraph
from ..diagrams.mermaid import render_concept_graph
from ..llm.agents import concept_diagram_agent
from ..models.cards import PlainCard
from .run_agent import GENERATION, run_agent

logger = logging.getLogger(__name__)

DIAGRAM_DIR = "concept-diagrams"

SYSTEM_PROMPT = """\
You decide whether a flashcard ANSWER from {source} would be understood faster
with a small vertical concept graph, and if so you emit the graph as typed
nodes and edges (you never write Mermaid).

Applicable only when the answer describes relationships among three or more
entities: a regulatory network (A activates B, C represses B), a pathway or
cascade, a causal or dependency chain, a trade-off whose mechanism is stated,
or an ordered sequence of steps. Not applicable for definitions, single facts,
numbers, dates and history, enumerations without relations, two-item
comparisons, or anything where the graph would just be the sentence redrawn.
{selectivity}

When applicable:
- Encode only what the question and answer state. Add nothing the card does
  not mention.
- One idea, 3-8 nodes, at most 10 edges. Top is upstream (stimulus, substrate,
  regulator, root cause); bottom is downstream (product, phenotype, outcome).
- Node kinds: gene, tf, protein, complex, metabolite, process, stimulus. A
  root cause, condition or constraint is a `stimulus` (outgoing edges only);
  anything that is brought about is a `process` (at least one incoming edge).
- Node labels are at most 4 plain words, as the card wrote them. Any variable,
  constant, equation, inequality, Greek-letter position, ratio or quantity
  with units goes in the `math` field as LaTeX, never in a label.
- Every activates / inhibits / indirect edge carries a 1-3 word verb so that
  node-edge-node reads as a sentence. catalyzes and binds carry no label.
- Enzymes ride the arrow: substrate -> product is a `converts` edge between
  metabolite (or complex) nodes with the enzyme name as its label. An enzyme
  becomes a protein node only when it is itself regulated, attached by a
  `catalyzes` edge. Never join two metabolites with `activates`.
- Chains that are not material conversions (step, cause, consequence) use
  `activates` with a verb such as "leads to" or "requires".
- Use groups only for a compartment the answer names explicitly.
{focus}"""

SELECTIVITY = {
    "strict": "Be strict: only an answer whose whole point is a mechanism or "
    "causal structure qualifies. Expect well under a fifth of cards.",
    "balanced": "Be selective: roughly a third of answers in mechanism-heavy "
    "material qualify, far fewer elsewhere.",
    "generous": "Be generous: any answer with three or more related entities "
    "qualifies, including high-level conceptual chains.",
}


class ConceptDiagramAuditEntry(BaseModel):
    """Per-card outcome of the concept-diagram stage."""

    card_id: str
    verdict: Literal["diagram", "not_applicable", "filtered", "skipped", "failed"]
    reason: str = Field(
        description="Classifier justification, skip / filter cause, or error"
    )
    diagram_path: str | None = None
    graph: dict | None = None
    mermaid: str | None = None
    registry_reask: bool = False


def _eligible(card: PlainCard, skip_with_image: bool) -> str | None:
    """Return why a card is skipped, or None when it should be classified."""
    if "{{c" in card.front.text or card.card_subtype == "cloze":
        return "cloze card"
    if skip_with_image and (card.front.image_path or card.back.image_path):
        return "card already carries a figure"
    return None


def _decide(
    card: PlainCard, model: str, instructions: str, extra: str = ""
) -> CardDiagramDecision:
    prompt = f"QUESTION:\n{card.front.text}\n\nANSWER:\n{card.back.text}{extra}"
    result = run_agent(
        concept_diagram_agent,
        prompt,
        model=model,
        instructions=instructions,
        tier=GENERATION,
        label="concept diagram",
    )
    return result.output


def _classify(
    card: PlainCard, model: str, instructions: str, extra: str = ""
) -> tuple[CardDiagramDecision | None, str]:
    """One classifier call; a failure yields (None, error) so the card ships."""
    try:
        return _decide(card, model, instructions, extra), ""
    except Exception as e:  # one unparseable graph must not sink the deck
        logger.warning(f"concept diagram failed for {card.card_id}: {e}")
        return None, f"{type(e).__name__}: {e}"


def build_registry(graphs: list[ConceptGraph]) -> dict[str, str]:
    """Majority node kind per normalised label across a document's graphs."""
    votes: dict[str, Counter[str]] = {}
    for g in graphs:
        for label, kind in g.kinds_by_label().items():
            votes.setdefault(label, Counter())[kind] += 1
    return {label: c.most_common(1)[0][0] for label, c in votes.items()}


def registry_conflicts(graph: ConceptGraph, registry: dict[str, str]) -> dict[str, str]:
    """Labels in ``graph`` typed differently from the registry -> required kind."""
    return {
        label: registry[label]
        for label, kind in graph.kinds_by_label().items()
        if registry.get(label, kind) != kind
    }


def structure_rank(graph: ConceptGraph) -> tuple[int, int, int]:
    """Sort key for how much structure a graph carries beyond its prose.

    Cycle rank first (reconvergent paths and feedback are what a sentence
    cannot show), then the number of distinct edge kinds, then size.
    """
    return (
        len(graph.edges) - len(graph.nodes) + 1,
        len({e.kind for e in graph.edges}),
        len(graph.nodes),
    )


def run_concept_diagrams(
    cards: list[PlainCard],
    model: str,
    output_dir: Path,
    *,
    source: str,
    focus: str = "",
    selectivity: str = "balanced",
    skip_cards_with_image: bool = True,
    min_nodes: int = 4,
    max_fraction: float | None = None,
    max_workers: int = 8,
) -> tuple[list[PlainCard], list[ConceptDiagramAuditEntry]]:
    """Classify every eligible card and attach a rendered graph where it helps.

    Args:
        cards: Final (gated) cards; ``diagram_path`` is set in place.
        model: pydantic-ai model string for the classifier.
        output_dir: Pipeline output directory; PNGs land in ``concept-diagrams/``.
        source: Human description of the document, for the prompt.
        focus: Optional domain guidance appended to the prompt.
        selectivity: ``strict`` | ``balanced`` | ``generous``.
        skip_cards_with_image: Leave cards that already carry a figure alone.
        min_nodes: Drop graphs smaller than this (a 3-node chain is the
            sentence redrawn).
        max_fraction: Hard cap on the share of ``cards`` that get a diagram;
            the graphs with the most structure (:func:`structure_rank`) win.
        max_workers: Concurrency bound for classifier calls.

    Returns:
        The same card list and one audit entry per card.
    """
    instructions = SYSTEM_PROMPT.format(
        source=source,
        selectivity=SELECTIVITY[selectivity],
        focus=f"\nDomain guidance:\n{focus}\n" if focus else "",
    )
    audit: dict[str, ConceptDiagramAuditEntry] = {}
    todo: list[PlainCard] = []
    for card in cards:
        skip = _eligible(card, skip_cards_with_image)
        if skip:
            audit[str(card.card_id)] = ConceptDiagramAuditEntry(
                card_id=card.card_id, verdict="skipped", reason=skip
            )
        else:
            todo.append(card)
    logger.info(f"concept diagrams: classifying {len(todo)} of {len(cards)} cards")

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        results = list(ex.map(lambda c: _classify(c, model, instructions), todo))

    graphs: dict[str, ConceptGraph] = {}
    by_id = {c.card_id: c for c in todo}
    for card, (decision, error) in zip(todo, results):
        if decision is None:
            verdict, reason = "failed", error
        elif decision.graph is None:
            verdict, reason = "not_applicable", decision.reason
        else:
            verdict, reason = "diagram", decision.reason
            graphs[str(card.card_id)] = decision.graph
        audit[str(card.card_id)] = ConceptDiagramAuditEntry(
            card_id=card.card_id, verdict=verdict, reason=reason
        )

    # Deterministic selectivity. The prompt-level dial is weak on mechanism-heavy
    # sources (measured 26 -> 24 of 32 from balanced to strict on a metabolic
    # engineering review), so size and the cap are enforced on the graph itself.
    ranked = sorted(graphs, key=lambda i: structure_rank(graphs[i]), reverse=True)
    keep = len(cards) if max_fraction is None else int(max_fraction * len(cards))
    for rank, card_id in enumerate(ranked):
        if len(graphs[card_id].nodes) < min_nodes:
            why = f"graph has fewer than {min_nodes} nodes"
        elif rank >= keep:
            why = f"outside the max_fraction={max_fraction} cap"
        else:
            continue
        del graphs[card_id]
        audit[card_id].verdict = "filtered"
        audit[card_id].reason = f"{why}; {audit[card_id].reason}"

    # Same entity, same glyph across the document: re-ask the cards that typed
    # a shared label against the majority, naming the kind they must use.
    registry = build_registry(list(graphs.values()))
    for card_id, graph in list(graphs.items()):
        conflicts = registry_conflicts(graph, registry)
        if not conflicts:
            continue
        extra = (
            "\n\nElsewhere in this document these entities are already typed; "
            f"use exactly these kinds: {json.dumps(conflicts)}"
        )
        decision, _error = _classify(by_id[card_id], model, instructions, extra)
        audit[card_id].registry_reask = True
        if decision is not None and decision.graph is not None:
            graphs[card_id] = decision.graph

    for card_id, graph in graphs.items():
        entry = audit[card_id]
        rel = f"{DIAGRAM_DIR}/concept_{card_id}.png"
        try:
            entry.mermaid = render_concept_graph(graph, output_dir / rel)
        except RuntimeError as e:  # mmdc rejected the source; card ships plain
            logger.warning(f"concept diagram render failed for {card_id}: {e}")
            entry.verdict, entry.reason = "failed", str(e).splitlines()[0]
            continue
        entry.graph = graph.model_dump()
        entry.diagram_path = rel
        by_id[card_id].diagram_path = rel

    counts = Counter(a.verdict for a in audit.values())
    logger.info(f"concept diagrams: {dict(counts)}")
    return cards, [audit[str(c.card_id)] for c in cards]


def write_audit(audit: list[ConceptDiagramAuditEntry], path: Path) -> None:
    """Write the per-card stage outcome to ``path`` as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([a.model_dump() for a in audit], f, indent=2, ensure_ascii=False)

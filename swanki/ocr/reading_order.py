"""
swanki/ocr/reading_order.py
[[swanki.ocr.reading_order]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/ocr/reading_order.py
Test file: tests/test_ocr_reading_order.py

Box-aware reading-order repair for MinerU output.

MinerU flattens a page into a single reading order (left column top-to-bottom,
then right column). For a full-width boxed sidebar (e.g. a Nature "Box 1") whose
own content flows in two internal columns, that pass splits the box across the
page's two column reads and interleaves adjacent main-column paragraphs into the
middle of it -- so the narration hops between box and main text.

Policy (per user): read a page top-to-bottom, but once a *self-contained*
section (a box; figure captions are already landmark-bracketed) begins it must be
read to completion before the main column resumes -- even though the physical
column below the box returns to the main paper.

Only pages that actually carry a box are touched; every other page is returned
byte-identical (no LLM call). The LLM returns a *permutation of block indices*,
never rewritten text, and the permutation is validated to cover every block, so
this can neither drop nor alter a single word -- it only reorders MinerU blocks.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, Field
from pydantic_ai import Agent

logger = logging.getLogger(__name__)

_BOX_LABEL_RE = re.compile(r"^\s*Box\s*\d+\b", re.IGNORECASE)

# A title whose width spans this fraction of the page's content width is treated
# as a full-width banner (box title / spanning header) rather than a normal
# single-column section heading.
_FULL_WIDTH_FRACTION = 0.6


class ReadingOrder(BaseModel):
    """LLM-returned corrected reading order as a permutation of block indices."""

    order: list[int] = Field(
        description=(
            "The 0-based input block indices in corrected reading order. MUST be "
            "a permutation of every input index exactly once -- do not add, drop "
            "or repeat any index."
        )
    )


reading_order_agent: Agent[None, ReadingOrder] = Agent(
    output_type=ReadingOrder, retries=3
)


_SYSTEM_PROMPT = (
    "You reorder the text blocks of ONE scientific-paper page into the correct "
    "reading order for a spoken read-aloud.\n\n"
    "You are given the page's blocks in the OCR engine's (often wrong) order. "
    "Each block has an index, a type, a bounding box [x1,y1,x2,y2] (x grows "
    "right, y grows DOWN), and its text.\n\n"
    "Return ONLY an ordering: the list of block indices in corrected reading "
    "order. It MUST be a permutation of every input index exactly once. Never "
    "rewrite, translate, drop, merge or invent text -- you only choose an order.\n\n"
    "Rules:\n"
    "1. Read the page top-to-bottom. For ordinary two-column body text, read the "
    "left column top-to-bottom, then the right column.\n"
    "2. SELF-CONTAINED SECTIONS must be read to completion once begun. A boxed "
    "sidebar (usually introduced by a full-width banner title, sometimes with a "
    "'Box N' label, and often containing an enumerated list like (1),(2),(3)...) "
    "is self-contained: emit its title and ALL of its items consecutively as one "
    "uninterrupted block, in the box's own internal order, BEFORE returning to "
    "the main column.\n"
    "3. Do NOT let a main-column paragraph fall in the MIDDLE of a box just "
    "because OCR placed its bounding box within the box's column band. Judge by "
    "CONTENT: a paragraph that reads as the paper's own narrative (e.g. it says "
    "'In this Perspective, we...', or references the box from outside such as "
    "'(Box 1)') belongs to the MAIN column, not inside the box.\n"
    "4. Preserve the main narrative's own sentence continuity (a sentence split "
    "across a column break continues with its other half)."
)


def _page_content_width(blocks: list[dict[str, Any]]) -> float:
    """Content width of a page = span of all block x-extents. 0 if unknown."""
    xs1 = [b["bbox"][0] for b in blocks if b.get("bbox")]
    xs2 = [b["bbox"][2] for b in blocks if b.get("bbox")]
    if not xs1 or not xs2:
        return 0.0
    return float(max(xs2) - min(xs1))


def page_has_box(blocks: list[dict[str, Any]]) -> bool:
    """True if the page carries a boxed sidebar worth reorder repair.

    Signals: a ``Box N`` label (any block, including discarded), or a full-width
    banner title spanning >= ``_FULL_WIDTH_FRACTION`` of the page content width.
    """
    if any(_BOX_LABEL_RE.match(str(b.get("text", ""))) for b in blocks):
        return True
    width = _page_content_width(blocks)
    if width <= 0:
        return False
    for b in blocks:
        if not b.get("text_level"):  # only heading/title blocks
            continue
        bbox = b.get("bbox")
        if bbox and (bbox[2] - bbox[0]) >= _FULL_WIDTH_FRACTION * width:
            return True
    return False


def _validate_permutation(order: list[int], n: int) -> list[int]:
    """Coerce an LLM ordering into a strict permutation of ``range(n)``.

    Keeps the first occurrence of each in-range index, then appends any index the
    model omitted in its original position -- so no block is ever lost even if the
    model returns a slightly malformed list.
    """
    seen: set[int] = set()
    clean: list[int] = []
    for i in order:
        if 0 <= i < n and i not in seen:
            seen.add(i)
            clean.append(i)
    if len(clean) != n:
        missing = [i for i in range(n) if i not in seen]
        clean.extend(missing)
    return clean


def reorder_page_blocks(
    blocks: list[dict[str, Any]], model: str | None
) -> list[dict[str, Any]]:
    """Return ``blocks`` reordered so any box is read to completion, or unchanged.

    No-ops (returns the input list) when the page has no box, when ``model`` is
    None, or when the LLM call fails -- reorder repair must never break a page.

    Args:
        blocks: The page's content_list blocks, in MinerU order.
        model: pydantic-ai model string, or None to disable repair.

    Returns:
        A reordered (or unchanged) list referencing the same block dicts.
    """
    if model is None or len(blocks) < 3 or not page_has_box(blocks):
        return blocks

    lines = []
    for i, b in enumerate(blocks):
        text = str(b.get("text", "")).replace("\n", " ")
        lines.append(
            f"[{i}] type={b.get('type')} level={b.get('text_level') or '-'} "
            f"bbox={b.get('bbox')} text={text[:240]!r}"
        )
    prompt = "PAGE BLOCKS:\n" + "\n".join(lines)

    result = reading_order_agent.run_sync(
        prompt, model=model, instructions=_SYSTEM_PROMPT
    )
    order = _validate_permutation(result.output.order, len(blocks))
    if order == list(range(len(blocks))):
        logger.info("reading-order repair: box page unchanged (already in order)")
    else:
        logger.info(
            "reading-order repair: reordered %d blocks on a box page", len(blocks)
        )
    return [blocks[i] for i in order]

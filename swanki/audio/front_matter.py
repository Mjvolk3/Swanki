"""
swanki/audio/front_matter.py
[[swanki.audio.front_matter]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/audio/front_matter.py
Test file: tests/test_audio_front_matter.py

Decide what a reading leaves out of a paper's opening: journal sidebar,
affiliations, licence text and the like are dropped, and the author line is
reduced to plain names.
"""

import logging
import re

from ..llm.agents import front_matter_agent
from ..models.document import FrontMatterPlan
from ..pipeline.run_agent import run_agent

logger = logging.getLogger(__name__)

# The opening ends at the first body heading; without one, at this many blocks.
_BODY_HEADING = re.compile(
    r"^#+\s*(?:\d+\.?\s*)?(?:introduction|background|results|main)\b", re.IGNORECASE
)
_MAX_OPENING_BLOCKS = 80
_FALLBACK_OPENING_BLOCKS = 40
_BLOCK_PREVIEW_CHARS = 400

_INSTRUCTIONS = (
    "You are given the opening blocks of a scientific document, each numbered. "
    "The document will be read aloud to a listener. Decide which blocks are "
    "publication metadata that a reader would skip.\n\n"
    "DROP: article-type labels and journal or publisher banners; affiliations "
    "and addresses; correspondence, e-mail, lead-contact and equal-contribution "
    "notes; 'Citation:' or 'cite this article' lines; editor; received, accepted "
    "and published dates; peer-review history; copyright and licence text, "
    "including a continuation of it in a later block; data or code availability "
    "statements; funding; competing interests; keyword lists; DOI and URL lines; "
    "page headers and footers; a repeated author list and its heading.\n\n"
    "KEEP: the title; the abstract or summary, every part of it, including a "
    "part that resumes after a metadata sidebar interrupted it; highlights; 'In "
    "brief'; the author summary; every heading and paragraph of the body. When "
    "unsure, keep.\n\n"
    "Also name the block that holds the author list and return the authors' "
    "names in order. That block is replaced by the plain names, so do not also "
    "list it in drop_blocks."
)


def opening_size(blocks: list[str]) -> int:
    """Number of leading blocks that precede the body."""
    for i, block in enumerate(blocks[:_MAX_OPENING_BLOCKS]):
        if _BODY_HEADING.match(block.strip()):
            return i
    return min(len(blocks), _FALLBACK_OPENING_BLOCKS)


def spoken_byline(names: list[str]) -> str:
    """Author names as one spoken sentence."""
    if len(names) == 1:
        return f"By {names[0]}."
    return f"By {', '.join(names[:-1])}, and {names[-1]}."


def apply_front_matter_plan(
    page_blocks: list[list[str]], plan: FrontMatterPlan, n: int
) -> list[str]:
    """Rebuild each page without the blocks ``plan`` drops.

    Blocks are numbered across pages in reading order; only the first ``n`` may
    be named.

    Raises:
        ValueError: If the plan names a block outside the opening.
    """
    byline = plan.byline_block if plan.author_names else None
    named = [*plan.drop_blocks, *([] if byline is None else [byline])]
    bad = [i for i in named if not 0 <= i < n]
    if bad:
        raise ValueError(f"front-matter plan names blocks outside 0..{n - 1}: {bad}")
    drop = set(plan.drop_blocks) - {byline}
    pages: list[str] = []
    i = 0
    for blocks in page_blocks:
        kept: list[str] = []
        for block in blocks:
            if i == byline:
                kept.append(spoken_byline(plan.author_names))
            elif i not in drop:
                kept.append(block)
            i += 1
        pages.append("\n\n".join(kept))
    return pages


def strip_front_matter_pages(pages: list[str], model: str) -> list[str]:
    """Remove publication metadata from the opening pages of a document.

    Works page by page, before pages are joined: a sidebar that continues at the
    top of page 2 sits between two halves of the abstract, and dropping it there
    lets the page join glue the abstract back into one sentence. Only whole
    blocks are removed and only the author line is rewritten, so the abstract
    and body reach the reading word for word.
    """
    page_blocks = [page.split("\n\n") for page in pages]
    blocks = [block for page in page_blocks for block in page]
    n = opening_size(blocks)
    numbered = "\n\n".join(
        f"[{i}] {block.strip()[:_BLOCK_PREVIEW_CHARS]}"
        for i, block in enumerate(blocks[:n])
        if block.strip()
    )
    plan: FrontMatterPlan = run_agent(
        front_matter_agent,
        numbered,
        model=model,
        label="reading front matter",
        instructions=_INSTRUCTIONS,
    ).output
    logger.info(
        "Front matter: dropping %d of %d opening blocks; byline -> %d names",
        len(set(plan.drop_blocks)),
        n,
        len(plan.author_names),
    )
    return apply_front_matter_plan(page_blocks, plan, n)

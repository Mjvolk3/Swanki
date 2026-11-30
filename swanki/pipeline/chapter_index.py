"""
swanki/pipeline/chapter_index.py
[[swanki.pipeline.chapter_index]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/pipeline/chapter_index.py
Test file: tests/test_chapter_index.py

Build, persist, and load chapter-index.yaml: a structured artifact of numbered
equations, figures, and theorems extracted from a chapter's cleaned markdown.
Used by solution-manual mode to inline cross-chapter references onto cards.
"""

import json
import re
import subprocess
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

# Equations: $$...$$ block with optional trailing (N.M) tag, OR \tag{N.M} inside.
_EQUATION_BLOCK = re.compile(r"\$\$([^$]+?)\$\$\s*(?:\(([0-9]+\.[0-9]+)\))?", re.DOTALL)
_EQUATION_INLINE_TAG = re.compile(r"\\tag\{([0-9]+\.[0-9]+)\}")
# Theorems: capture statement up to the next blank line or end-of-file.
_THEOREM = re.compile(
    r"^(Theorem|Lemma|Proposition|Definition|Corollary)\s+([0-9.]+)[\s.:]+(.+?)(?=\n\n|\Z)",
    re.MULTILINE | re.DOTALL,
)
# Figures: ![alt](url) immediately followed by "Fig N.M:" or "Figure N.M:" caption.
_FIGURE_BLOCK = re.compile(
    r"!\[([^\]]*)\]\(([^)]+)\)\s*\n+\s*(?:Fig\.|Figure)\s+([0-9]+\.[0-9]+)\s*[:|]\s*([^\n]+)",
    re.MULTILINE,
)
# An equation label in the PDF text layer: a word that is exactly "(N.M)".
_LABEL_WORD = re.compile(
    r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)">'
    r"\(([0-9]+\.[0-9]+)\)</word>"
)
_PAGE_TAG = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">')
# Slack, in PDF points, when testing a label against an equation box.
_LABEL_SLACK = 3.0
# A label starts no further left than this fraction of the equation box's width.
_LABEL_ZONE_START = 0.75


class NumberedEquation(BaseModel):
    """A numbered equation extracted from chapter markdown."""

    id: str
    latex: str
    page_idx: int
    display: bool = True


class NumberedFigure(BaseModel):
    """A numbered figure with caption + image path extracted from chapter markdown."""

    id: str
    caption: str
    image_path: str
    page_idx: int


class NumberedTheorem(BaseModel):
    """A numbered theorem-style statement (theorem/lemma/etc.)."""

    id: str
    kind: Literal["theorem", "lemma", "proposition", "definition", "corollary"]
    statement: str
    page_idx: int


class ChapterIndex(BaseModel):
    """All numbered items in one chapter, used for cross-reference resolution."""

    chapter_id: str
    equations: list[NumberedEquation] = Field(default_factory=list)
    figures: list[NumberedFigure] = Field(default_factory=list)
    theorems: list[NumberedTheorem] = Field(default_factory=list)


def layout_equations(middle_json: Path, pdf_path: Path) -> list[NumberedEquation]:
    r"""Number MinerU's display equations from the PDF's own text layer.

    MinerU 4 usually reads the ``(N.M)`` label into the LaTeX as ``\tag{N.M}``,
    which the markdown pass picks up. This covers what that misses: an equation
    left untagged, and a run of stacked equations merged into one block that
    carries a single tag. The label survives in the text layer, at the
    right-hand end of the equation box or beyond it and inside the box's
    vertical extent, which separates it from the same ``(N.M)`` cited in
    running prose.

    Args:
        middle_json: MinerU 4 ``*_middle.json`` (equation boxes per page, as
            fractions of the page).
        pdf_path: The PDF that was OCR'd.

    Returns:
        One NumberedEquation per label found on a display equation.
    """
    bbox_xml = subprocess.run(
        ["pdftotext", "-bbox", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    text_pages = bbox_xml.split("<page ")[1:]
    equations: list[NumberedEquation] = []
    for page in json.loads(middle_json.read_text())["pages"]:
        page_xml = "<page " + text_pages[page["page_idx"]]
        tag = _PAGE_TAG.search(page_xml)
        assert tag is not None, "pdftotext -bbox page without width/height"
        width, height = float(tag.group(1)), float(tag.group(2))
        labels = [
            (float(x), (float(y0) + float(y1)) / 2, eq_id)
            for x, y0, y1, eq_id in _LABEL_WORD.findall(page_xml)
        ]
        for block in page["blocks"]:
            if block["type"] != "equation":
                continue
            latex = str(block.get("content", "")).strip()
            x0, y0, x1, y1 = block["bbox"]
            x0, y0, x1, y1 = x0 * width, y0 * height, x1 * width, y1 * height
            # The box may or may not take in the label at its right-hand end.
            label_zone = x0 + _LABEL_ZONE_START * (x1 - x0)
            hits = [
                eq_id
                for x, y, eq_id in labels
                if x >= label_zone and y0 - _LABEL_SLACK <= y <= y1 + _LABEL_SLACK
            ]
            if not hits:
                continue
            # MinerU merges a run of stacked equations into one block, so a
            # block can carry several labels; each one maps to the whole block.
            equations.extend(
                NumberedEquation(id=eq_id, latex=latex, page_idx=page["page_idx"])
                for eq_id in hits
            )
    return equations


def build_chapter_index(
    clean_md_files: list[Path],
    chapter_id: str,
    middle_json: Path | None = None,
    pdf_path: Path | None = None,
) -> ChapterIndex:
    """Extract numbered equations, figures, and theorems from cleaned markdown.

    Args:
        clean_md_files: Per-page cleaned markdown (output of MarkdownCleaner).
        chapter_id: Identifier like 'bishop2024_CH01'.
        middle_json: MinerU ``*_middle.json``; with ``pdf_path``, equations the
            markdown left unnumbered are numbered from the PDF text layer.
        pdf_path: The PDF that was OCR'd.

    Returns:
        Populated ChapterIndex.
    """
    equations: list[NumberedEquation] = []
    figures: list[NumberedFigure] = []
    theorems: list[NumberedTheorem] = []

    for page_idx, md_file in enumerate(clean_md_files):
        text = md_file.read_text()

        for m in _EQUATION_BLOCK.finditer(text):
            latex = m.group(1).strip()
            eq_id = m.group(2)
            if eq_id is None:
                tag_match = _EQUATION_INLINE_TAG.search(latex)
                if tag_match:
                    eq_id = tag_match.group(1)
            if eq_id:
                equations.append(
                    NumberedEquation(id=eq_id, latex=latex, page_idx=page_idx)
                )

        for m in _THEOREM.finditer(text):
            kind_str = m.group(1).lower()
            theorems.append(
                NumberedTheorem(
                    id=m.group(2),
                    kind=kind_str,  # type: ignore[arg-type]
                    statement=m.group(3).strip(),
                    page_idx=page_idx,
                )
            )

        for m in _FIGURE_BLOCK.finditer(text):
            figures.append(
                NumberedFigure(
                    id=m.group(3),
                    caption=m.group(4).strip(),
                    image_path=m.group(2),
                    page_idx=page_idx,
                )
            )

    if middle_json is not None and pdf_path is not None:
        seen = {eq.id for eq in equations}
        equations.extend(
            eq for eq in layout_equations(middle_json, pdf_path) if eq.id not in seen
        )

    return ChapterIndex(
        chapter_id=chapter_id,
        equations=equations,
        figures=figures,
        theorems=theorems,
    )


def write_chapter_index(index: ChapterIndex, output_path: Path) -> None:
    """Persist chapter index as YAML."""
    output_path.write_text(yaml.safe_dump(index.model_dump(), sort_keys=False))


def load_chapter_index(yaml_path: Path) -> ChapterIndex:
    """Load chapter index from YAML."""
    return ChapterIndex.model_validate(yaml.safe_load(yaml_path.read_text()))

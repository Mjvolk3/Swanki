"""
swanki/ocr/figures.py
[[swanki.ocr.figures]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/ocr/figures.py
Test file: tests/test_ocr_figures.py

Regroup the panels of a multi-panel figure into one figure block.

MinerU 4 detects each panel of a figure as its own ``image``/``chart`` block,
captioned with the panel letter, and hangs the legend on the last panel. Text
drawn inside the figure comes out as short body blocks between the panels. One
image per panel multiplies image summaries and image cards and strips each
panel of its legend, so a run of panels is merged back into a single ``figure``
block whose image is the union box cropped from the source PDF page.
"""

import re
import subprocess
from pathlib import Path
from typing import Any

from pypdf import PdfReader

VISUAL_TYPES = frozenset({"image", "chart"})
# Page furniture never belongs to a figure and never ends a run of panels.
_FURNITURE_TYPES = frozenset(
    {"discarded", "header", "footer", "page_number", "page_footnote", "aside_text"}
)
_LEGEND_LABEL = re.compile(
    r"^(?:Extended Data |Supplementary )?(?:Figure|Fig\.?|Scheme)\s+S?\d+", re.I
)
# A caption this long is a legend even without a "Fig. N" label; a panel
# caption is a letter or a few words.
_LEGEND_MIN_CHARS = 80
# Text drawn inside a figure is a label or a short line, never a paragraph.
_FIGURE_TEXT_MAX_CHARS = 200
# Margin around the union box, in content-list units (1/1000 of the page).
# Panel letters sit just outside a panel box, above and left of it.
_CROP_PAD_LEAD = 25
_CROP_PAD_TRAIL = 8
# A journal logo in the running head or foot comes out as a small image: it lies
# wholly inside the top or bottom band of the page (1/1000 units) and is short.
_HEAD_BAND_END = 110
_FOOT_BAND_START = 930
_LOGO_MAX_HEIGHT = 60
_CROP_DPI = 200


def captions(block: dict[str, Any]) -> list[str]:
    """Caption strings of an image or chart block."""
    return list(block.get(f"{block['type']}_caption") or [])


def footnotes(block: dict[str, Any]) -> list[str]:
    """Footnote strings of an image or chart block."""
    return list(block.get(f"{block['type']}_footnote") or [])


def has_legend(block: dict[str, Any]) -> bool:
    """True if a panel carries the figure legend, which closes the figure."""
    return any(
        _LEGEND_LABEL.match(c.strip()) or len(c) >= _LEGEND_MIN_CHARS
        for c in captions(block)
    )


def is_page_logo(block: dict[str, Any]) -> bool:
    """True for a small image in the running head or foot: a logo, not a figure."""
    bbox = block.get("bbox")
    if block.get("type") not in VISUAL_TYPES or not bbox:
        return False
    in_band = bbox[3] <= _HEAD_BAND_END or bbox[1] >= _FOOT_BAND_START
    return bool(in_band and bbox[3] - bbox[1] <= _LOGO_MAX_HEIGHT)


def _is_figure_text(block: dict[str, Any]) -> bool:
    """True for a block short enough to be text drawn inside a figure."""
    if block.get("type") == "equation":
        return True
    return (
        block.get("type") == "text"
        and not block.get("text_level")
        and len(str(block.get("text", ""))) <= _FIGURE_TEXT_MAX_CHARS
    )


def _union(boxes: list[list[float]]) -> list[float]:
    return [
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    ]


def _center_inside(bbox: list[float], box: list[float]) -> bool:
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


def _figure_span(blocks: list[dict[str, Any]], start: int) -> list[int]:
    """Indices of the blocks forming the figure whose first panel is at start.

    Walks forward over panels, short text and page furniture until a panel
    carrying the legend, or a block that cannot be part of a figure. Short text
    must sit among the panels (see _drawn_in_figure); a block that does not
    cuts the figure off before it. Furniture is never included.
    """
    span = [start]
    for i in range(start + 1, len(blocks)):
        if _is_panel(blocks[span[-1]]) and has_legend(blocks[span[-1]]):
            break
        block = blocks[i]
        if block.get("type") in _FURNITURE_TYPES or is_page_logo(block):
            continue
        if block.get("type") not in VISUAL_TYPES and not _is_figure_text(block):
            break
        if not block.get("bbox"):
            break
        span.append(i)

    while True:
        while not _is_panel(blocks[span[-1]]):
            span.pop()
        panel_boxes = [blocks[i]["bbox"] for i in span if _is_panel(blocks[i])]
        stray = next(
            (
                n
                for n, i in enumerate(span)
                if not _is_panel(blocks[i])
                and not _drawn_in_figure(blocks[i]["bbox"], panel_boxes)
            ),
            None,
        )
        if stray is None:
            return span
        span = span[:stray]


def _drawn_in_figure(bbox: list[float], panel_boxes: list[list[float]]) -> bool:
    """True if a text box sits among the panels.

    It must lie inside their union box and be level with at least one of them.
    A line in the gap between two stacked images is level with neither, so it
    is body text and splits them.
    """
    level = any(bbox[1] < p[3] and p[1] < bbox[3] for p in panel_boxes)
    return level and _center_inside(bbox, _union(panel_boxes))


def _is_panel(block: dict[str, Any]) -> bool:
    return block.get("type") in VISUAL_TYPES and not is_page_logo(block)


def group_figure_panels(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge each run of figure panels on one page into a single figure block.

    Args:
        blocks: One page's content_list blocks, in MinerU order.

    Returns:
        The blocks with every multi-panel run replaced by one block of type
        ``figure`` (``bbox``, ``page_idx``, ``captions``, ``footnotes``); text
        drawn inside the figure is dropped with its panels. A lone image or
        chart is returned unchanged.
    """
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(blocks):
        block = blocks[i]
        if not _is_panel(block) or not block.get("bbox"):
            out.append(block)
            i += 1
            continue
        span = _figure_span(blocks, i)
        panels = [blocks[j] for j in span if _is_panel(blocks[j])]
        if len(panels) < 2:
            out.append(block)
            i += 1
            continue
        members = set(span)
        out.append(
            {
                "type": "figure",
                "page_idx": block.get("page_idx", 0),
                "bbox": _union([blocks[j]["bbox"] for j in span]),
                # A caption of a few characters is a panel letter.
                "captions": [c for p in panels for c in captions(p) if len(c) > 3],
                "footnotes": [f for p in panels for f in footnotes(p)],
            }
        )
        # Furniture skipped over inside the span keeps its place after the figure.
        out.extend(blocks[j] for j in range(i + 1, span[-1]) if j not in members)
        i = span[-1] + 1
    return out


def crop_figure(pdf_path: Path, block: dict[str, Any], dest: Path) -> None:
    """Render a figure block's box from the source PDF page to a JPEG at dest.

    Args:
        pdf_path: The PDF that was OCR'd.
        block: A ``figure`` block; ``bbox`` is in 1/1000 of the page.
        dest: Output path, ending in ``.jpg``.
    """
    page_idx = int(block["page_idx"])
    page = PdfReader(str(pdf_path)).pages[page_idx]
    width, height = float(page.cropbox.width), float(page.cropbox.height)
    if page.rotation in (90, 270):
        width, height = height, width
    scale = _CROP_DPI / 72
    x0, y0, x1, y1 = block["bbox"]
    x0, y0 = max(x0 - _CROP_PAD_LEAD, 0), max(y0 - _CROP_PAD_LEAD, 0)
    x1, y1 = min(x1 + _CROP_PAD_TRAIL, 1000), min(y1 + _CROP_PAD_TRAIL, 1000)
    subprocess.run(
        [
            "pdftoppm",
            "-f",
            str(page_idx + 1),
            "-l",
            str(page_idx + 1),
            "-r",
            str(_CROP_DPI),
            "-x",
            str(round(x0 / 1000 * width * scale)),
            "-y",
            str(round(y0 / 1000 * height * scale)),
            "-W",
            str(round((x1 - x0) / 1000 * width * scale)),
            "-H",
            str(round((y1 - y0) / 1000 * height * scale)),
            "-jpeg",
            "-singlefile",
            str(pdf_path),
            str(dest.with_suffix("")),
        ],
        check=True,
        capture_output=True,
    )

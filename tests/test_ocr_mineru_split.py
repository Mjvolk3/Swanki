"""
tests/test_ocr_mineru_split.py
[[tests.test_ocr_mineru_split]]

Tests for splitting MinerU content_list.json into per-page md-singles.
"""

import shutil
from pathlib import Path

from swanki.ocr.mineru import split_content_list_to_pages

FIXTURE = Path(__file__).parent / "fixtures" / "mineru" / "sample_content_list.json"


def _setup_raw(tmp_path: Path) -> Path:
    raw_dir = tmp_path / "mineru-raw"
    images = raw_dir / "images"
    images.mkdir(parents=True)
    (images / "fig1.jpg").write_bytes(b"\xff\xd8\xff")
    (images / "tab1.jpg").write_bytes(b"\xff\xd8\xff")
    shutil.copy2(FIXTURE, raw_dir / "doc_content_list.json")
    return raw_dir


def test_split_groups_blocks_by_page_with_backfill(tmp_path):
    raw_dir = _setup_raw(tmp_path)
    output_base = tmp_path / "out"
    pages = split_content_list_to_pages(
        raw_dir / "doc_content_list.json", raw_dir, output_base, num_pages=3
    )
    assert [p.name for p in pages] == ["page-1.md", "page-2.md", "page-3.md"]
    # Page 3 has no blocks -> empty backfill file exists.
    assert (output_base / "md-singles" / "page-3.md").read_text() == ""


def test_split_renders_headings_and_equations(tmp_path):
    raw_dir = _setup_raw(tmp_path)
    output_base = tmp_path / "out"
    split_content_list_to_pages(
        raw_dir / "doc_content_list.json", raw_dir, output_base, num_pages=3
    )
    page1 = (output_base / "md-singles" / "page-1.md").read_text()
    assert "# Introduction" in page1
    assert "first paragraph" in page1
    assert "$$E = mc^2$$" in page1
    # header + discarded noise blocks must be skipped
    assert "Running Head" not in page1
    assert "Reprinted from" not in page1


def test_split_copies_images_and_rewrites_path(tmp_path):
    raw_dir = _setup_raw(tmp_path)
    output_base = tmp_path / "out"
    split_content_list_to_pages(
        raw_dir / "doc_content_list.json", raw_dir, output_base, num_pages=3
    )
    page2 = (output_base / "md-singles" / "page-2.md").read_text()
    assert "![](images/fig1.jpg)" in page2
    assert (output_base / "images" / "fig1.jpg").exists()
    # table body passes through
    assert "<table>" in page2
    # page_number noise skipped
    assert page2.strip() != "2"


def test_legend_continuation_in_discarded_bucket_is_kept():
    from swanki.ocr.mineru import is_caption_continuation

    legend = (
        "(J) Scaled protein count shows the model comes slightly short of doubling. "
        * 3
    )
    assert is_caption_continuation({"type": "discarded", "text": legend})
    assert not is_caption_continuation({"type": "discarded", "text": "Cell Article"})
    whole = "Figure 5. Comparisons between simulations with and without operons. " * 3
    assert is_caption_continuation({"type": "discarded", "text": whole})
    assert not is_caption_continuation(
        {
            "type": "discarded",
            "text": "Please cite this article in press as: X et al. " * 5,
        }
    )
    assert not is_caption_continuation({"type": "text", "text": legend})


def test_legend_tail_filed_as_page_footnote_is_kept():
    # MinerU 4 files the legend tail under page_footnote, not discarded.
    from swanki.ocr.mineru import is_caption_continuation

    legend = "(J) Scaled protein count shows the model comes short of doubling. " * 3
    assert is_caption_continuation({"type": "page_footnote", "text": legend})
    assert not is_caption_continuation(
        {"type": "page_footnote", "text": "1 Department of Chemistry, " * 8}
    )


def _split_blocks(tmp_path, blocks, **kwargs):
    import json

    raw_dir = tmp_path / "mineru-raw"
    (raw_dir / "images").mkdir(parents=True)
    for block in blocks:
        if block.get("img_path"):
            (raw_dir / block["img_path"]).write_bytes(b"\xff\xd8\xff")
    content_list = raw_dir / "doc_content_list.json"
    content_list.write_text(json.dumps(blocks))
    output_base = tmp_path / "out"
    split_content_list_to_pages(content_list, raw_dir, output_base, 1, **kwargs)
    return output_base, (output_base / "md-singles" / "page-1.md").read_text()


def test_mineru4_block_types_render(tmp_path):
    _, page = _split_blocks(
        tmp_path,
        [
            {"type": "equation", "text": "S v = 0", "text_format": "latex"},
            {"type": "text", "text": "modification,<sup>34</sup> and H<sub>2</sub>O"},
            {"type": "text", "text": "E. coli <sub>dictate</sub> the rate"},
            {
                "type": "chart",
                "img_path": "images/page_0_chart_3.jpg",
                "content": "",
                "chart_caption": ["Figure S5. ATP costs"],
                "chart_footnote": ["(A-C) Costs are averaged."],
            },
            {"type": "list", "sub_type": "text", "list_items": ["• one", "• two"]},
            {
                "type": "code",
                "sub_type": "code",
                "code_body": "x = 1",
                "code_caption": ["Listing 1"],
                "code_footnote": [],
            },
            {"type": "footer", "text": "NATURE COMMUNICATIONS | (2022) 13:801"},
        ],
    )
    assert "$$\nS v = 0\n$$" in page
    assert "modification,$^{34}$ and H$_{2}$O" in page
    assert "E. coli dictate the rate" in page
    assert (
        "![](images/page_0_chart_3.jpg)\n\nFigure S5. ATP costs\n\n(A-C) Costs" in page
    )
    assert "• one\n\n• two" in page
    assert "```\nx = 1\n```\n\nListing 1" in page
    assert "NATURE COMMUNICATIONS" not in page


def test_figure_panels_merge_into_one_cropped_image(tmp_path):
    from unittest.mock import patch

    panels = [
        {
            "type": "chart",
            "img_path": f"images/p{i}.jpg",
            "bbox": [100 + 400 * i, 100, 450 + 400 * i, 300],
            "chart_caption": [caption],
            "chart_footnote": [],
        }
        for i, caption in enumerate(["a", "Fig. 2 Predicted and measured response."])
    ]
    with patch("swanki.ocr.mineru.crop_figure") as crop:
        output_base, page = _split_blocks(
            tmp_path, panels, pdf_path=tmp_path / "doc.pdf"
        )
    assert page == (
        "![](images/page_0_figure_100_100.jpg)\n\n"
        "Fig. 2 Predicted and measured response."
    )
    assert crop.call_args.args[2] == output_base / "images/page_0_figure_100_100.jpg"
    assert crop.call_args.args[1]["bbox"] == [100, 100, 850, 300]


def test_without_a_pdf_panels_stay_separate(tmp_path):
    panels = [
        {
            "type": "chart",
            "img_path": f"images/p{i}.jpg",
            "bbox": [100 + 400 * i, 100, 450 + 400 * i, 300],
            "chart_caption": [],
            "chart_footnote": [],
        }
        for i in range(2)
    ]
    _, page = _split_blocks(tmp_path, panels)
    assert page.count("![](images/p") == 2

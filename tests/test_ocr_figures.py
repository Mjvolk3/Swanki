"""
tests/test_ocr_figures.py
[[tests.test_ocr_figures]]
https://github.com/Mjvolk3/Swanki/tree/main/tests/test_ocr_figures.py

Regrouping MinerU 4 figure panels into one figure block.
"""

from swanki.ocr.figures import group_figure_panels, is_page_logo

LEGEND = "Fig. 1 Model formulation and calibration of protein synthesis parameters."


def _panel(kind: str, bbox: list[int], *caption: str) -> dict:
    return {
        "type": kind,
        "bbox": bbox,
        "page_idx": 2,
        "img_path": f"images/{bbox[0]}.jpg",
        f"{kind}_caption": list(caption),
        f"{kind}_footnote": [],
    }


def _text(text: str, bbox: list[int], **extra) -> dict:
    return {"type": "text", "text": text, "bbox": bbox, "page_idx": 2, **extra}


def test_panels_and_text_drawn_in_the_figure_become_one_figure() -> None:
    body = _text("The steady-state balances " * 20, [70, 600, 480, 900])
    blocks = [
        _panel("image", [194, 66, 512, 273], "b"),
        _text("Find maximal feasible μ", [563, 100, 800, 115]),
        {"type": "equation", "text": "S v = 0", "bbox": [563, 113, 620, 124]},
        _panel("chart", [210, 280, 497, 486], "C"),
        _panel("chart", [520, 280, 806, 486], "d", LEGEND),
        body,
    ]
    out = group_figure_panels(blocks)
    assert [b["type"] for b in out] == ["figure", "text"]
    assert out[0]["bbox"] == [194, 66, 806, 486]
    assert out[0]["captions"] == [LEGEND]
    assert out[1] is body


def test_legend_closes_a_figure_so_the_next_one_stays_separate() -> None:
    blocks = [
        _panel("chart", [100, 100, 400, 300], "a"),
        _panel("chart", [450, 100, 800, 300], "b", LEGEND),
        _panel("chart", [100, 500, 400, 700], "a"),
        _panel("chart", [450, 500, 800, 700], "Fig. 2 Second figure."),
    ]
    out = group_figure_panels(blocks)
    assert [b["bbox"] for b in out] == [[100, 100, 800, 300], [100, 500, 800, 700]]


def test_a_paragraph_between_two_images_keeps_them_apart() -> None:
    blocks = [
        _panel("image", [100, 100, 400, 300]),
        _text("A full paragraph of body text. " * 12, [100, 320, 900, 480]),
        _panel("image", [100, 500, 400, 700]),
    ]
    assert group_figure_panels(blocks) == blocks


def test_short_text_outside_the_panels_is_not_swallowed() -> None:
    # A one-line paragraph below both panels' union box ends the figure there.
    line = _text("See the next section.", [100, 800, 400, 815])
    blocks = [
        _panel("chart", [100, 100, 400, 300]),
        _panel("chart", [450, 100, 800, 300]),
        line,
        _panel("chart", [100, 850, 400, 950]),
    ]
    out = group_figure_panels(blocks)
    assert [b["type"] for b in out] == ["figure", "text", "chart"]
    assert out[0]["bbox"] == [100, 100, 800, 300]


def test_heading_is_never_figure_text() -> None:
    heading = _text("Results", [300, 200, 420, 215], text_level=1)
    blocks = [
        _panel("chart", [100, 100, 400, 300]),
        heading,
        _panel("chart", [450, 100, 800, 300]),
    ]
    assert group_figure_panels(blocks) == blocks


def test_journal_logo_is_furniture_not_a_panel() -> None:
    logo = _panel("image", [97, 63, 237, 99])
    assert is_page_logo(logo)
    assert not is_page_logo(_panel("image", [97, 63, 237, 400]))
    blocks = [
        logo,
        _panel("chart", [111, 131, 368, 263], "A"),
        _panel("chart", [377, 131, 634, 263], "B"),
    ]
    out = group_figure_panels(blocks)
    assert [b["type"] for b in out] == ["image", "figure"]
    assert out[1]["bbox"] == [111, 131, 634, 263]

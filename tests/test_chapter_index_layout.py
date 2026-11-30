"""
tests/test_chapter_index_layout.py
[[tests.test_chapter_index_layout]]
https://github.com/Mjvolk3/Swanki/tree/main/tests/test_chapter_index_layout.py

Numbering MinerU display equations from the PDF text layer.
"""

import json
from pathlib import Path
from unittest.mock import patch

from swanki.models.problem_set import ProblemUnit
from swanki.pipeline.chapter_index import ChapterIndex, layout_equations
from swanki.pipeline.problem_set import problem_evidence, resolve_references


def _word(x: float, y0: float, y1: float, text: str) -> str:
    return f'<word xMin="{x}" yMin="{y0}" xMax="{x + 30}" yMax="{y1}">{text}</word>'


def _equation(bbox: list[int], latex: str) -> dict:
    """A MinerU 4 equation block; bbox given in points on the 504x720 page."""
    x0, y0, x1, y1 = bbox
    return {
        "type": "equation",
        "bbox": [x0 / 504, y0 / 720, x1 / 504, y1 / 720],
        "content": latex,
    }


def _run(tmp_path: Path, blocks: list[dict], words: list[str]) -> list:
    middle = tmp_path / "x_middle.json"
    middle.write_text(json.dumps({"pages": [{"page_idx": 0, "blocks": blocks}]}))
    xml = '<page width="504.000000" height="720.000000">' + "".join(words)
    with patch("swanki.pipeline.chapter_index.subprocess.run") as run:
        run.return_value.stdout = xml
        return layout_equations(middle, tmp_path / "x.pdf")


def test_label_beside_equation_numbers_it(tmp_path: Path) -> None:
    eqs = _run(
        tmp_path,
        [_equation([186, 378, 406, 392], "a = b")],
        [_word(442, 381, 391, "(2.114)")],
    )
    assert [(e.id, e.latex) for e in eqs] == [("2.114", "a = b")]


def test_prose_citation_is_not_a_label(tmp_path: Path) -> None:
    # Same vertical band, but left of the equation's right edge; and a
    # right-margin citation on a line with no equation.
    eqs = _run(
        tmp_path,
        [_equation([186, 378, 406, 392], "a = b")],
        [_word(200, 381, 391, "(2.66)"), _word(442, 500, 510, "(2.67)")],
    )
    assert eqs == []


def test_label_inside_the_equation_box_numbers_it(tmp_path: Path) -> None:
    # MinerU 4 often stretches the box over the label at its right-hand end.
    eqs = _run(
        tmp_path,
        [_equation([236, 540, 474, 562], "a = b")],
        [_word(453, 547, 556, "(2.1)")],
    )
    assert [e.id for e in eqs] == ["2.1"]


def test_stacked_equations_share_one_block(tmp_path: Path) -> None:
    eqs = _run(
        tmp_path,
        [_equation([229, 301, 365, 363], "a \\\\ b \\\\ c")],
        [
            _word(448, 320, 330, "(2.15)"),
            _word(448, 335, 345, "(2.16)"),
            _word(448, 350, 360, "(2.17)"),
        ],
    )
    assert [e.id for e in eqs] == ["2.15", "2.16", "2.17"]


def test_bare_citation_lists_equation_beside_problem() -> None:
    index = ChapterIndex(
        chapter_id="x",
        equations=[{"id": "2.115", "latex": "p(w|s)", "page_idx": 0}],
    )
    problem = ProblemUnit(
        problem_id="2.41",
        subtype="theory_problem",
        statement="Substitute (2.115) and again (2.115) into (9.9).",
    )
    resolved = resolve_references(problem, index, [])
    assert resolved.referenced_equations == ["(2.115): $$p(w|s)$$"]
    assert "p(w|s)" in problem_evidence(resolved)

r"""
swanki/diagrams/mermaid.py
[[swanki.diagrams.mermaid]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/diagrams/mermaid.py
Test file: tests/test_concept_graph.py

Deterministic Mermaid emission + PNG rendering for ``ConceptGraph``.

Visual grammar (fixed, so every card speaks the same language; the v2 design
language in [[design.concept-graph-language]]):

    node kind   shape          palette (torchcell draw.io pastels)
    gene        rectangle      yellow  #FFF2CC / #BCA04C  (label italic)
    tf          circle         orange  #FFE6CC / #BD8800
    protein     rounded box    purple  #E1D5E7 / #846592
    complex     framed box     purple2 #CAB8D4 / #6E5479
    metabolite  stadium        blue    #DAE8FC / #5F7DA8
    process     hexagon        red     #F8CECC / #A24A46
    stimulus    flag           grey    #F5F5F5 / #5A5A5A

    edge kind   arrow
    activates   -->   solid arrow + verb
    inhibits    --x   cross head + verb
    catalyzes   --o   circle head
    converts    -->   solid arrow + enzyme name / cosubstrate pair
    binds       ---   plain line
    indirect    -.->  dotted arrow + verb

Line thickness is not a channel (no ``==>``): it does not survive a phone.

Palette, ``theme: base`` + Arial, semantic ``classDef`` names, and the
one-KaTeX-block-per-label rule (``\\text{}`` for words, triple backslash for
line breaks) follow the torchcell mermaid conventions
(torchcell/notes/torchcell.models.equivariant_cell_graph_transformer.mermaid.colors.md).
Rendering shells out to ``mmdc`` (mermaid-cli 11.x, which bundles KaTeX); a
legend showing only the kinds actually used is rendered separately and stacked
under the diagram with Pillow so the image defines its own language.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from swanki.diagrams.concept_graph import (
    ConceptGraph,
    ConceptNode,
    EdgeKind,
    NodeKind,
)

MMDC_CANDIDATES = (
    "mmdc",
    str(Path.home() / ".nvm/versions/node/v18.20.8/bin/mmdc"),
)

# kind -> (open, close, fill, stroke, legend name)
NODE_STYLE: dict[str, tuple[str, str, str, str, str]] = {
    "gene": ("[", "]", "#FFF2CC", "#BCA04C", "gene / DNA element"),
    "tf": ("((", "))", "#FFE6CC", "#BD8800", "TF"),
    "protein": ("(", ")", "#E1D5E7", "#846592", "protein / enzyme"),
    "complex": ("[[", "]]", "#CAB8D4", "#6E5479", "complex / assembly"),
    "metabolite": ("([", "])", "#DAE8FC", "#5F7DA8", "metabolite"),
    "process": ("{{", "}}", "#F8CECC", "#A24A46", "process / phenotype"),
    "stimulus": (">", "]", "#F5F5F5", "#5A5A5A", "stimulus / condition"),
}

EDGE_ARROW: dict[str, str] = {
    "activates": "-->",
    "inhibits": "--x",
    "catalyzes": "--o",
    "converts": "-->",
    "binds": "---",
    "indirect": "-.->",
}

# The cross head stands in for the standard inhibition bar, which Mermaid lacks
# (mermaid-js/mermaid#3576); naming the bar in the key teaches the substitution.
EDGE_LEGEND: dict[str, str] = {
    "activates": "activates",
    "inhibits": "inhibits (⊣)",
    "catalyzes": "catalyzes",
    "converts": "converts (enzyme name)",
    "binds": "binds",
    "indirect": "indirect",
}

INIT = (
    '%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Arial", '
    '"fontSize": "16px", "primaryTextColor": "#1F1D1A", "lineColor": "#4A4A4A", '
    '"edgeLabelBackground": "#ffffff", '
    '"clusterBkg": "#F5EEDD", "clusterBorder": "#E0D6BE"}, '
    '"flowchart": {"nodeSpacing": 30, "rankSpacing": 40, "curve": "basis"}}}%%'
)
LEGEND_INIT = (
    INIT.replace('"fontSize": "16px"', '"fontSize": "14px"')
    .replace(
        '"nodeSpacing": 30, "rankSpacing": 40', '"nodeSpacing": 14, "rankSpacing": 18'
    )
    .replace('"curve": "basis"', '"curve": "linear"')
)

WRAP_AT = 18


def _wrap_words(text: str, width: int = WRAP_AT) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        lines.append(cur)
    return lines


def _plain_label(text: str) -> str:
    text = text.replace('"', "#quot;")
    return "<br/>".join(_wrap_words(text))


def _tex_text(text: str) -> str:
    # KaTeX \text{} tolerates most characters; escape the ones it does not.
    for ch in "\\{}#%&$_^~":
        text = text.replace(ch, "\\" + ch)
    text = text.replace('"', "''")
    return text


_MATH_SMELL = re.compile(r"[_^\\$<>=⁻⁺α-ωΔ]")
# Mermaid HTML-escapes < and > before KaTeX sees them, and KaTeX does not
# accept raw Unicode Greek; both are mapped to their LaTeX commands.
_TEX_MAP = {
    "<": "\\lt ",
    ">": "\\gt ",
    "Δ": "\\Delta ",
    "α": "\\alpha ",
    "β": "\\beta ",
    "γ": "\\gamma ",
    "δ": "\\delta ",
    "ε": "\\varepsilon ",
    "ζ": "\\zeta ",
    "η": "\\eta ",
    "θ": "\\theta ",
    "κ": "\\kappa ",
    "λ": "\\lambda ",
    "μ": "\\mu ",
    "ν": "\\nu ",
    "ξ": "\\xi ",
    "π": "\\pi ",
    "ρ": "\\rho ",
    "σ": "\\sigma ",
    "τ": "\\tau ",
    "φ": "\\phi ",
    "χ": "\\chi ",
    "ψ": "\\psi ",
    "ω": "\\omega ",
    "′": "'",
}


_SUP = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ", "0123456789+-n"))
_SUB = dict(zip("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-"))
_SUP_RUN = re.compile("[" + "".join(_SUP) + "]+")
_SUB_RUN = re.compile("[" + "".join(_SUB) + "]+")


def tex_sanitize(math: str) -> str:
    """Make model-written or label-derived LaTeX safe for mermaid + KaTeX.

    Runs of Unicode super/subscript characters become one group (``Fe²⁺`` ->
    ``Fe^{2+}``); a per-character map would emit ``Fe^{2}^{+}``, which KaTeX
    rejects as a double superscript.
    """
    math = _SUP_RUN.sub(
        lambda m: "^{" + "".join(_SUP[c] for c in m.group()) + "}", math
    )
    math = _SUB_RUN.sub(
        lambda m: "_{" + "".join(_SUB[c] for c in m.group()) + "}", math
    )
    for uni, tex in _TEX_MAP.items():
        math = math.replace(uni, tex)
    return math.replace('"', "''")


def _math_label(label: str, math: str | None, *, italic: bool = False) -> str:
    # \textsf keeps words sans-serif so KaTeX labels match the Arial plain labels.
    font = "textit" if italic else "textsf"
    rows = [f"\\{font}{{{_tex_text(line)}}}" for line in _wrap_words(label)]
    if math:
        rows.append(tex_sanitize(math))
    # Mermaid collapses `\\` to `\` before KaTeX sees it; `\\\` yields a break.
    body = "\\\\\\ ".join(rows)
    return f"$$\\begin{{gathered}}{body}\\end{{gathered}}$$"


def _auto_math(text: str) -> str:
    r"""Safety net: a plain label that smells of LaTeX becomes one KaTeX block.

    Word tokens are wrapped in ``\textsf{}``; tokens carrying ``_``, ``^`` or a
    backslash are passed to KaTeX as written, so ``K_R`` never reaches the
    reader as a literal underscore even when the model put it in `label`.
    """
    parts = []
    for tok in text.split():
        if _MATH_SMELL.search(tok):
            parts.append(tex_sanitize(tok))
        else:
            parts.append(f"\\textsf{{{_tex_text(tok)}}}")
    return "$$" + "\\ ".join(parts) + "$$"


def node_label(node: ConceptNode) -> str:
    """Mermaid label for a node, KaTeX-wrapped when it carries math.

    Gene labels are italic (nomenclature, not emphasis): ``<i>`` for plain
    labels since htmlLabels is on, ``textit`` inside a KaTeX block.
    """
    italic = node.kind == "gene"
    if node.math:
        return _math_label(node.label, node.math, italic=italic)
    if _MATH_SMELL.search(node.label):
        return _auto_math(node.label)
    plain = _plain_label(node.label)
    return f"<i>{plain}</i>" if italic else plain


def edge_label(label: str | None, math: str | None) -> str | None:
    """Mermaid edge annotation: KaTeX when math is present, else plain words."""
    if math:
        words = f"\\textsf{{{_tex_text(label)}}}\\ " if label else ""
        return f"$${words}{tex_sanitize(math)}$$"
    if label and _MATH_SMELL.search(label):
        return _auto_math(label)
    return _plain_label(label) if label else None


def _node_decl(node: ConceptNode) -> str:
    open_, close, *_ = NODE_STYLE[node.kind]
    return f'{node.id}{open_}"{node_label(node)}"{close}:::{node.kind}'


def _edge_decl(
    source: str, target: str, kind: str, label: str | None, math: str | None = None
) -> str:
    arrow = EDGE_ARROW[kind]
    text = edge_label(label, math)
    if text:
        return f'{source} {arrow}|"{text}"| {target}'
    return f"{source} {arrow} {target}"


def _class_defs(kinds: set[str]) -> list[str]:
    return [
        f"classDef {k} fill:{NODE_STYLE[k][2]},stroke:{NODE_STYLE[k][3]},"
        f"stroke-width:2px,color:#1F1D1A"
        for k in NODE_STYLE
        if k in kinds
    ]


def emit_mermaid(graph: ConceptGraph) -> str:
    """Emit a vertical (top-down) Mermaid flowchart for ``graph``."""
    grouped = {m for g in graph.groups for m in g.members}
    by_id = {n.id: n for n in graph.nodes}
    lines = [INIT, "flowchart TD"]
    for i, g in enumerate(graph.groups):
        lines.append(f'  subgraph grp{i}["{_plain_label(g.name)}"]')
        lines.append("    direction TB")
        lines.extend(f"    {_node_decl(by_id[m])}" for m in g.members)
        lines.append("  end")
    lines.extend(f"  {_node_decl(n)}" for n in graph.nodes if n.id not in grouped)
    lines.extend(
        f"  {_edge_decl(e.source, e.target, e.kind, e.label, e.math)}"
        for e in graph.edges
    )
    lines.extend(f"  {c}" for c in _class_defs({n.kind for n in graph.nodes}))
    return "\n".join(lines) + "\n"


def emit_legend(node_kinds: set[str], edge_kinds: set[str]) -> list[str]:
    """Emit the key for the kinds used: a node row and an edge row.

    Two separate left-to-right flowcharts, stacked by the renderer. In one
    flowchart the edge swatches inherit the node row's ranks, which bent the
    lines and parked the label on the arrowhead (the cross of ``inhibits``
    disappeared under its own name).
    """
    nk: list[NodeKind] = [k for k in NODE_STYLE if k in node_kinds]  # type: ignore[misc]
    nodes = [LEGEND_INIT, "flowchart LR"]
    for k in nk:
        open_, close, _f, _s, name = NODE_STYLE[k]
        nodes.append(f'  L_{k}{open_}"{name}"{close}:::{k}')
    # Invisible links chain the swatches into one row; unlinked nodes would
    # otherwise stack vertically even under LR.
    if len(nk) > 1:
        nodes.append("  " + " ~~~ ".join(f"L_{k}" for k in nk))
    nodes.extend(f"  {c}" for c in _class_defs(set(nk)))

    ek: list[EdgeKind] = [k for k in EDGE_ARROW if k in edge_kinds]  # type: ignore[misc]
    edges = [LEGEND_INIT, "flowchart LR"]
    for ekind in ek:
        edges.append(f'  E_{ekind}_a((" ")):::blank')
        edges.append(f'  E_{ekind}_b((" ")):::blank')
        # Three ranks long, so line shows either side of the label and the
        # head stands clear of it.
        arrow = EDGE_ARROW[ekind]
        arrow = arrow.replace(".", "...") if "." in arrow else "--" + arrow
        edges.append(f'  E_{ekind}_a {arrow}|"{EDGE_LEGEND[ekind]}"| E_{ekind}_b')
    edges.extend(f"  E_{a}_b ~~~ E_{b}_a" for a, b in zip(ek, ek[1:]))
    edges.append("  classDef blank fill:#ffffff,stroke:#ffffff,color:#ffffff")
    return ["\n".join(nodes) + "\n", "\n".join(edges) + "\n"]


def find_mmdc() -> str:
    """Locate the mermaid-cli binary (PATH first, then the nvm install)."""
    for cand in MMDC_CANDIDATES:
        found = shutil.which(cand) or (cand if Path(cand).exists() else None)
        if found:
            return found
    raise FileNotFoundError(
        "mmdc (mermaid-cli) not found; `npm i -g @mermaid-js/mermaid-cli`"
    )


def render_mermaid_png(source: str, dest: Path, *, scale: int = 2) -> None:
    """Render Mermaid source to ``dest`` (PNG, white background) via mmdc."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "diagram.mmd"
        src.write_text(source)
        cfg = Path(td) / "puppeteer.json"
        cfg.write_text(json.dumps({"args": ["--no-sandbox"]}))
        # mmdc is a `#!/usr/bin/env node` script: under SLURM / cron the nvm bin
        # dir is not on PATH, so put the binary's own directory there.
        mmdc = find_mmdc()
        env = {**os.environ, "PATH": f"{Path(mmdc).parent}:{os.environ['PATH']}"}
        result = subprocess.run(
            [
                mmdc,
                "-i",
                str(src),
                "-o",
                str(dest),
                "-b",
                "white",
                "-s",
                str(scale),
                "-p",
                str(cfg),
            ],
            capture_output=True,
            text=True,
            env=env,
        )
        if result.returncode:
            errors = [ln for ln in result.stderr.splitlines() if "rror" in ln]
            raise RuntimeError(
                f"mmdc failed ({result.returncode}): {errors[:2]}\n--- source ---\n{source}"
            )


def _stack(top: Path, rows: list[Path], dest: Path, *, gap: int = 24) -> None:
    """Stack the diagram over a thin rule and the centred legend rows."""
    a = Image.open(top).convert("RGB")
    key = [Image.open(r).convert("RGB") for r in rows]
    width = max(a.width, *(k.width for k in key))
    rule = 2
    row_gap = gap // 2
    height = a.height + gap + rule + gap + sum(k.height + row_gap for k in key)
    canvas = Image.new("RGB", (width, height), "white")
    canvas.paste(a, ((width - a.width) // 2, 0))
    y = a.height + gap
    canvas.paste((0xE0, 0xD6, 0xBE), (int(width * 0.1), y, int(width * 0.9), y + rule))
    y += rule + gap
    for k in key:
        canvas.paste(k, ((width - k.width) // 2, y))
        y += k.height + row_gap
    canvas.save(dest, optimize=True)


def render_concept_graph(graph: ConceptGraph, dest: Path) -> str:
    """Render ``graph`` plus its legend into one PNG at ``dest``.

    Returns:
        The Mermaid source of the diagram (for the ledger / review).
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    source = emit_mermaid(graph)
    legend = emit_legend({n.kind for n in graph.nodes}, {e.kind for e in graph.edges})
    with tempfile.TemporaryDirectory() as td:
        top = Path(td) / "diagram.png"
        render_mermaid_png(source, top)
        rows = [Path(td) / f"legend{i}.png" for i in range(len(legend))]
        for row_source, row in zip(legend, rows):
            render_mermaid_png(row_source, row)
        _stack(top, rows, dest)
    return source


_SOUND_RE = re.compile(r"\[sound:[^\]]+\]")


def strip_sound_tags(field_html: str) -> tuple[str, list[str]]:
    """Split an Anki field into (body without sound tags, sound tags in order)."""
    tags = _SOUND_RE.findall(field_html)
    body = _SOUND_RE.sub("", field_html).rstrip()
    return body, tags

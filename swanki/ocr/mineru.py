"""
swanki/ocr/mineru.py
[[swanki.ocr.mineru]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/ocr/mineru.py
Test file: tests/test_ocr_mineru_split.py

MinerU 4.x OCR via an isolated subprocess (swanki-mineru conda env), then split
the flat content_list.json into per-page md-singles/page-N.md to match the
Mathpix contract. Fresh every run -- no idempotency short-circuit.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from swanki.ocr.figures import crop_figure, group_figure_panels, is_page_logo
from swanki.ocr.text_layer import backfill_from_text_layer
from swanki.processing.markdown_cleaner import _natural_sort_key

logger = logging.getLogger(__name__)

# content_list.json block types that are page noise, not card content. MinerU 4
# sorts page furniture into header/footer/page_number/page_footnote/aside_text;
# "discarded" was the single noise bucket of MinerU 2.
_SKIP_TYPES = frozenset(
    {"discarded", "header", "footer", "page_number", "page_footnote", "aside_text"}
)

# MinerU also files the tail of a figure legend that runs past its figure as
# page furniture (Cell: the legend of Figure 5 resumes at "(J) Scaled protein
# count ..." -- "discarded" under MinerU 2, "page_footnote" under MinerU 4), and
# sometimes a whole legend (Cell Systems: "Figure 5. Comparisons between
# simulations ..."). Such a block opens with a panel or figure label and is long
# prose, which no running head or footer is.
_PANEL_LABEL = re.compile(
    r"^(?:\(?[A-Z](?:\s*(?:and|to|[-–,])\s*[A-Z])*\)\s"
    r"|(?:Figure|Fig\.?|Table|Scheme)\s+S?\d+[.:|]?\s)"
)
_CAPTION_TAIL_MIN_CHARS = 150


def is_caption_continuation(block: dict[str, Any]) -> bool:
    """True for a page-furniture block that continues a figure legend."""
    text = str(block.get("text", "")).strip()
    return (
        block.get("type") in _SKIP_TYPES
        and len(text) >= _CAPTION_TAIL_MIN_CHARS
        and _PANEL_LABEL.match(text) is not None
    )


def _resolve_mineru_python(ocr_config: dict[str, Any]) -> str:
    """Resolve the ``swanki-mineru`` interpreter, machine-independently.

    Order: the configured ``python_bin`` if it exists on disk; else the
    ``swanki-mineru`` env sitting beside the running interpreter's conda env;
    else the configured path unchanged (so the subprocess fails with a clear
    path). This survives differing conda roots across machines -- e.g.
    ``~/miniconda3`` on gilahyper vs ``~/opt/miniconda3`` elsewhere -- without a
    per-run override.
    """
    configured: str = os.path.expanduser(
        ocr_config.get("python_bin", "~/opt/miniconda3/envs/swanki-mineru/bin/python")
    )
    if Path(configured).exists():
        return configured
    exe = Path(sys.executable).resolve()
    if "envs" in exe.parts:
        envs_dir = Path(*exe.parts[: exe.parts.index("envs") + 1])
        sibling = envs_dir / "swanki-mineru" / "bin" / "python"
        if sibling.exists():
            logger.info(
                "MinerU python_bin %s not found; using sibling env %s",
                configured,
                sibling,
            )
            return str(sibling)
    return configured


def _ocr_gpu_pin(ocr_config: dict[str, Any]) -> str | None:
    """Resolve an explicit MinerU GPU pin, or None to inherit the ambient device.

    Returns the configured ``cuda_visible_devices`` as a string when set, else
    None so the subprocess inherits the ambient ``CUDA_VISIBLE_DEVICES``. Under
    SLURM ``--gres=gpu:1`` the cgroup exposes only the allocated card as local
    index 0, so inheriting is correct -- a hardcoded index (the old ``"3"``)
    would be out of range. Outside SLURM an unset ambient lets MinerU see every
    visible GPU; set ``models.ocr.cuda_visible_devices`` to pin manually.
    """
    pin = ocr_config.get("cuda_visible_devices")
    if pin is None or str(pin) == "":
        return None
    return str(pin)


def convert_pdf_mineru(
    pdf_path: Path | None,
    output_base: Path,
    ocr_config: dict[str, Any],
) -> list[Path]:
    """Run MinerU on the whole PDF, then split output into per-page markdown.

    Args:
        pdf_path: Original source PDF (the per-page split is not used here).
        output_base: Pipeline output directory; writes md-singles/ and images/.
        ocr_config: The models.ocr config subtree (mineru knobs).

    Returns:
        Naturally-sorted list of per-page markdown paths (md-singles/page-N.md).

    Raises:
        RuntimeError: If pdf_path is None, SWANKI_DATA/mineru_home is
            underivable, or the MinerU subprocess exits non-zero.
    """
    if pdf_path is None:
        raise RuntimeError("MinerU OCR requires source_pdf_path (unset on resume).")

    raw_dir = output_base / "mineru-raw"
    if raw_dir.exists():
        shutil.rmtree(raw_dir)  # fresh every run -- never reuse stale OCR
    raw_dir.mkdir(parents=True)

    home_cfg = ocr_config.get("mineru_home")
    if not home_cfg and not os.getenv("SWANKI_DATA"):
        raise RuntimeError("Set SWANKI_DATA or ocr.mineru_home for MinerU")
    mineru_home = home_cfg or f"{os.getenv('SWANKI_DATA', '')}/models/mineru/home"
    mineru_home = os.path.expandvars(os.path.expanduser(mineru_home))

    env = os.environ.copy()
    env.update(
        {
            # MinerU's config and model weights; never the default ~/.mineru.
            "MINERU_HOME": mineru_home,
            "HF_HOME": str(Path(mineru_home).parent / "hf_cache"),
            "MINERU_MODEL_SOURCE": "huggingface",
            "MINERU_DEVICE_MODE": ocr_config.get("device_mode", "cuda"),
            "MINERU_MODEL_SMALL_BACKEND": ocr_config.get("small_backend", "torch"),
            "MINERU_MODEL_VLM_ENGINE": ocr_config.get("vlm_engine", "llama-cpp"),
            "MINERU_TELEMETRY_DISABLED": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            # The xet CDN is unreachable from gilahyper; a model download over
            # it retries forever. Plain HTTPS works.
            "HF_HUB_DISABLE_XET": "1",
        }
    )
    # GPU: honor an explicit config pin if given, else inherit the ambient
    # CUDA_VISIBLE_DEVICES (SLURM sets the allocated GPU, local index 0). The
    # VLM runs on llama.cpp's Vulkan backend, which ignores
    # CUDA_VISIBLE_DEVICES, so the pin is repeated for it. Under SLURM the
    # cgroup already hides every card but the allocated one from both.
    gpu_pin = _ocr_gpu_pin(ocr_config)
    if gpu_pin is not None:
        env["CUDA_VISIBLE_DEVICES"] = gpu_pin
        env["GGML_VK_VISIBLE_DEVICES"] = gpu_pin

    python_bin = _resolve_mineru_python(ocr_config)
    runner = str(
        Path(__file__).resolve().parents[2]
        / ocr_config.get("runner", "scripts/run_mineru_swanki.py")
    )
    cmd = [
        python_bin,
        runner,
        "--pdf-path",
        str(pdf_path),
        "--out-dir",
        str(raw_dir),
        "--tier",
        ocr_config.get("tier", "standard"),
        "--method",
        ocr_config.get("method", "auto"),
    ]
    gpu_label = env.get("CUDA_VISIBLE_DEVICES", "ambient/all")
    logger.info(f"Running MinerU on {pdf_path.name} (GPU {gpu_label})")
    proc = subprocess.run(
        cmd,
        env=env,
        capture_output=True,
        text=True,
        timeout=ocr_config.get("timeout", 3600),
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"MinerU failed (exit {proc.returncode}): {proc.stderr[-2000:]}"
        )

    stem = pdf_path.stem
    num_pages = len(PdfReader(str(pdf_path)).pages)
    pages = split_content_list_to_pages(
        raw_dir / f"{stem}_content_list.json",
        raw_dir,
        output_base,
        num_pages,
        pdf_path=pdf_path if ocr_config.get("merge_figure_panels", True) else None,
    )
    logger.info(f"MinerU produced {len(pages)} page markdown files")
    if ocr_config.get("text_layer_backfill", True):
        recovered = backfill_from_text_layer(
            pdf_path, pages, output_base / "ocr-backfill.json"
        )
        logger.info(f"Text-layer backfill recovered {recovered} sentences")
    return sorted(pages, key=_natural_sort_key)


# MinerU 4 marks superscripts and subscripts with HTML tags where MinerU 2
# flattened them into the line ("modification,34"). A short one becomes inline
# LaTeX, the form the rest of the text already uses; a longer one is a
# mis-detected word and is unwrapped.
_SUP_SUB = re.compile(r"<(sup|sub)>(.*?)</\1>")
_SCRIPT_BODY = re.compile(r"[\w+\-−–,.*†‡§ ]{1,16}")


def _scripts_to_latex(text: str) -> str:
    """Rewrite ``<sup>x</sup>`` / ``<sub>x</sub>`` as ``$^{x}$`` / ``$_{x}$``."""

    def swap(match: re.Match[str]) -> str:
        tag, body = match.group(1), match.group(2)
        if not _SCRIPT_BODY.fullmatch(body) or (tag == "sub" and len(body) > 4):
            return body
        return f"${'^' if tag == 'sup' else '_'}{{{body}}}$"

    return _SUP_SUB.sub(swap, text)


def _copy_image(img_path: str, raw_dir: Path, images_dir: Path) -> str:
    """Copy a MinerU image into images_dir; return its markdown image tag."""
    name = Path(img_path).name
    src = raw_dir / img_path
    if src.exists():
        shutil.copy2(src, images_dir / name)
    return f"![](images/{name})"


def _with_caption(body: str, block: dict[str, Any], *keys: str) -> str:
    """Append the block's caption, then its footnote, as paragraphs after body.

    MinerU 4 often files the body of a legend ("(A-C) Costs are averaged ...")
    as the footnote of the panel that carries the legend's title.
    """
    parts = [body]
    for key in keys:
        text = _scripts_to_latex(" ".join(block.get(key, []) or []))
        if text:
            parts.append(text)
    return "\n\n".join(parts)


def _render_block(
    block: dict[str, Any],
    raw_dir: Path,
    images_dir: Path,
    pdf_path: Path | None = None,
) -> str | None:
    """Render one content_list block to markdown, or None if it should be skipped.

    Image blocks have their referenced file copied into images_dir so downstream
    image resolution (output_base/images/...) finds them. A merged ``figure``
    block (see swanki/ocr/figures.py) is cropped from pdf_path.
    """
    btype = block.get("type")
    if is_caption_continuation(block):
        return _scripts_to_latex(str(block["text"]).strip())
    if btype in _SKIP_TYPES:
        return None

    if btype == "text":
        text = _scripts_to_latex(str(block.get("text", "")))
        level = block.get("text_level")
        if level:
            return "#" * int(level) + " " + text
        return text

    if btype == "equation":
        latex = str(block.get("text", "")).strip()
        if not latex:
            return None
        # MinerU 4 gives the bare LaTeX; MinerU 2 gave it already delimited.
        return latex if latex.startswith("$$") else f"$$\n{latex}\n$$"

    if btype == "figure":
        assert pdf_path is not None, "a merged figure needs the source PDF"
        x0, y0 = block["bbox"][:2]
        name = f"page_{block['page_idx']}_figure_{round(x0)}_{round(y0)}.jpg"
        crop_figure(pdf_path, block, images_dir / name)
        return _with_caption(f"![](images/{name})", block, "captions", "footnotes")

    if btype in ("image", "chart"):
        if is_page_logo(block):
            # Drop the logo; keep any text MinerU hung on it as a caption.
            return _with_caption("", block, f"{btype}_caption").strip() or None
        img_path = block.get("img_path")
        if not img_path:
            return None
        md = _copy_image(img_path, raw_dir, images_dir)
        # A chart read at the advanced tier carries its data as text.
        content = str(block.get("content") or "").strip()
        if content:
            md = f"{md}\n\n{content}"
        return _with_caption(md, block, f"{btype}_caption", f"{btype}_footnote")

    if btype == "table":
        body = _with_caption(str(block.get("table_body", "")), block, "table_footnote")
        caption = _scripts_to_latex(" ".join(block.get("table_caption", []) or []))
        return f"{caption}\n\n{body}" if caption else body

    if btype in ("list", "index"):
        # One paragraph per item, as MinerU 2 emitted them.
        items = [_scripts_to_latex(str(i)) for i in block.get("list_items", []) or []]
        return "\n\n".join(items) or None

    if btype == "code":
        body = str(block.get("code_body", "")).strip()
        if not body:
            return None
        if block.get("sub_type") == "code":
            body = f"```\n{body}\n```"
        return _with_caption(body, block, "code_caption", "code_footnote")

    # Unknown / other types: emit any text we can, else skip.
    fallback = block.get("text")
    return str(fallback) if fallback else None


def split_content_list_to_pages(
    content_list_path: Path,
    raw_dir: Path,
    output_base: Path,
    num_pages: int,
    pdf_path: Path | None = None,
) -> list[Path]:
    """Split MinerU's flat content_list.json into per-page markdown files.

    Groups blocks by page_idx and emits md-singles/page-N.md for every page in
    1..num_pages (empty file for pages with no content) so the per-page index
    stays contiguous and 1:1 with the source PDF -- downstream stages index
    these positionally.

    Args:
        content_list_path: Path to <stem>_content_list.json.
        raw_dir: MinerU flat output dir (holds images/ referenced by img_path).
        output_base: Pipeline output dir; writes md-singles/ and images/.
        num_pages: Authoritative source PDF page count.
        pdf_path: Source PDF; when given, the panels of each multi-panel
            figure are merged into one image cropped from it.

    Returns:
        List of all written page markdown paths.
    """
    md_singles_dir = output_base / "md-singles"
    images_dir = output_base / "images"
    md_singles_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)

    blocks = json.loads(content_list_path.read_text())

    page_blocks: dict[int, list[dict[str, Any]]] = {}
    for block in blocks:
        page_blocks.setdefault(int(block.get("page_idx", 0)), []).append(block)

    by_page: dict[int, list[str]] = {}
    for page_idx, on_page in page_blocks.items():
        if pdf_path is not None:
            on_page = group_figure_panels(on_page)
        for block in on_page:
            rendered = _render_block(block, raw_dir, images_dir, pdf_path)
            if rendered is not None:
                by_page.setdefault(page_idx, []).append(rendered)

    page_files: list[Path] = []
    for n in range(1, num_pages + 1):
        content = "\n\n".join(by_page.get(n - 1, []))
        page_path = md_singles_dir / f"page-{n}.md"
        page_path.write_text(content)
        page_files.append(page_path)

    return page_files

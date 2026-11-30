"""
scripts/run_mineru_swanki.py
[[scripts.run_mineru_swanki]]
https://github.com/Mjvolk3/Swanki/tree/main/scripts/run_mineru_swanki.py

MinerU 4.x OCR worker, run under the isolated `swanki-mineru` conda env (Python
3.11). Invoked as a subprocess by swanki/ocr/mineru.py. Stdlib-only at module top
so it imports cleanly under the isolated env without pulling swanki (3.13) deps.

Usage::

    python scripts/run_mineru_swanki.py \
        --pdf-path /abs/path/to/paper.pdf \
        --out-dir /abs/path/to/output_base/mineru-raw \
        --tier standard \
        --method auto

Uses the stateless parser SDK (`mineru.parser.parse`): no Doclib server, so no
telemetry and no remote parsing. Writes a flat layout next to --out-dir:
`{stem}.md`, `{stem}_content_list.json` (Content List V1), `{stem}_middle.json`
and `images/`. Exit codes: 0 ok, 2 PDF missing, 4 MINERU_HOME underivable.
"""

# NOTE: MINERU_HOME (config + model weights) must be on os.environ BEFORE mineru
# is imported -- MinerU resolves its home at import/config-load time and would
# otherwise write to ~/.mineru. The subprocess prologue (swanki/ocr/mineru.py)
# sets it; `_ensure_mineru_home` re-asserts it with a $SWANKI_DATA fallback so
# manual invocations also work. The mineru imports are therefore deferred into
# main() and the import-at-top rule is waived for those lines.

import argparse
import json
import os
import sys
from pathlib import Path


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the MinerU worker."""
    parser = argparse.ArgumentParser(
        description="Run MinerU OCR on a PDF and write flat outputs to --out-dir.",
    )
    parser.add_argument("--pdf-path", required=True, type=Path, help="Absolute path to input PDF")
    parser.add_argument("--out-dir", required=True, type=Path, help="Flat output directory")
    parser.add_argument(
        "--tier",
        default="standard",
        choices=["flash", "basic", "standard", "advanced"],
        help="MinerU quality tier (default: standard)",
    )
    parser.add_argument(
        "--method",
        default="auto",
        choices=["auto", "txt", "ocr"],
        help="MinerU OCR mode (default: auto)",
    )
    return parser.parse_args()


def _ensure_mineru_home() -> None:
    """Make sure MINERU_HOME is set before MinerU is imported.

    The subprocess prologue sets it explicitly. On a manual invocation that
    didn't, fall back to $SWANKI_DATA/models/mineru/home.
    """
    # Standalone parsing is outside MinerU's telemetry scope; pin it off anyway.
    os.environ.setdefault("MINERU_TELEMETRY_DISABLED", "1")
    if "MINERU_HOME" in os.environ:
        Path(os.environ["MINERU_HOME"]).mkdir(parents=True, exist_ok=True)
        return
    data_root = os.environ.get("SWANKI_DATA")
    if not data_root:
        print(
            "ERROR: MINERU_HOME unset and SWANKI_DATA unset; cannot derive MinerU home",
            file=sys.stderr,
        )
        sys.exit(4)
    home = Path(data_root) / "models" / "mineru" / "home"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["MINERU_HOME"] = str(home)


def main() -> int:
    """Parse args, run the MinerU parser, write flat outputs to --out-dir."""
    args = _parse_args()
    pdf_path: Path = args.pdf_path.resolve()
    out_dir: Path = args.out_dir.resolve()
    stem = pdf_path.stem

    if not pdf_path.is_file():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    _ensure_mineru_home()

    # MinerU imports MUST come after MINERU_HOME setup (see module note).
    from docvortex.export import (  # type: ignore[import-not-found]  # noqa: E402, I001, PLC0415
        materialize_middle,
        validate_materialized_assets,
    )
    from mineru.parser import ParseResult, parse  # type: ignore[import-not-found]  # noqa: E402, I001, PLC0415
    from mineru.render import RenderFormat, render  # type: ignore[import-not-found]  # noqa: E402, I001, PLC0415

    result = parse(pdf_path, tier=args.tier, ocr_mode=args.method)

    # Externalize image bytes to relative "images/..." paths, so the img_path in
    # the content list resolves against out_dir in swanki/ocr/mineru.py.
    middle, assets = materialize_middle(result.middle_json)
    validate_materialized_assets(middle, assets)
    exported = ParseResult(middle_json=middle)

    (out_dir / f"{stem}.md").write_text(exported.markdown(), encoding="utf-8")
    (out_dir / f"{stem}_middle.json").write_text(exported.to_json(), encoding="utf-8")
    with (out_dir / f"{stem}_content_list.json").open("w", encoding="utf-8") as f:
        json.dump(render(middle, RenderFormat.CONTENT_LIST), f, indent=2, ensure_ascii=False)
    for rel_path, payload in assets.items():
        dest = out_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)

    print(f"OK: {pdf_path.name} -> {out_dir}/{stem}.md (tier={args.tier})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

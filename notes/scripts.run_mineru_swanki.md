---
id: scripts0runmineru0001
title: run_mineru_swanki
desc: ''
updated: 1779300000000
created: 1779300000000
---

## 2026-05-21 — MinerU worker for the isolated swanki-mineru env

Stdlib-only CLI worker run under the `swanki-mineru` conda env, invoked as a subprocess by [[swanki.ocr.mineru]]. Adapted from iBioFoundry-AI's `run_mineru.py`.

- Defers `from mineru.cli.common import do_parse` until after `_ensure_hf_home()` — MinerU reads the HF cache path at import time, so HF_HOME must be set first.
- `_ensure_hf_home` falls back to `$SWANKI_DATA/models/mineru/hf_cache` (Swanki uses `SWANKI_DATA`, not iBioFoundry's `DATA_ROOT`).
- Flattens MinerU's nested `{scratch}/{stem}/auto/` tree to `--out-dir`: `{stem}.md`, `{stem}_content_list.json`, `{stem}_middle.json`, and `images/` (kept as `images/`, not `{stem}_images/`, so the relative `img_path` in content_list resolves directly in the splitter).
- Exit codes: 0 ok, 2 PDF missing, 3 no md produced, 4 HF_HOME underivable.

See [[plan.transition-ocr-to-mineru-dual-path.2026.05.19]].

## 2026.11.30 - Rewritten for MinerU 4

`mineru.cli.common.do_parse` no longer exists. The worker now calls `mineru.parser.parse(pdf, tier, ocr_mode)`, the stateless SDK, and writes the same flat layout itself: `materialize_middle` externalises image bytes to `images/...`, `render(middle, RenderFormat.CONTENT_LIST)` produces the Content List V1 that [[swanki.ocr.mineru]] splits, and the result's markdown and middle JSON are written beside it. There is no nested scratch tree to flatten any more.

- `--backend` and `--lang` are gone; `--tier` (`flash|basic|standard|advanced`, default `standard`) replaces them.
- `_ensure_mineru_home` replaces `_ensure_hf_home`: `MINERU_HOME` must be set before `mineru` is imported, with `$SWANKI_DATA/models/mineru/home` as the fallback for a manual run.
- Exit codes: 0 ok, 2 PDF missing, 4 `MINERU_HOME` underivable. Code 3 (no markdown produced) is gone; a failed parse raises.

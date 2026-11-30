---
id: ocr0mineru0mod0001
title: mineru
desc: ''
updated: 1779300000000
created: 1779300000000
---

## 2026-05-21 — MinerU OCR via isolated subprocess + per-page splitter

`convert_pdf_mineru(pdf_path, output_base, ocr_config)` runs MinerU on the whole PDF once (one model load) via a subprocess into the isolated `swanki-mineru` conda env (Python 3.11, torch<2.11), then splits the flat output into `md-singles/page-N.md`.

Key decisions:

- **Subprocess, not in-process.** Swanki is Python 3.13; MinerU pins torch<2.11 and bundles a paddleocr fork, so it lives in a separate conda env invoked through `scripts/run_mineru_swanki.py`. The subprocess boundary also cleanly handles GPU pinning (`CUDA_VISIBLE_DEVICES`) and the HF_HOME-before-import ordering.
- **Fresh every run.** `mineru-raw/` is `rmtree`d each call — no idempotency short-circuit — until MinerU output proves stable (operator directive).
- **Lazy HF_HOME.** Resolved here from `models.ocr.hf_home` or `$SWANKI_DATA/models/mineru/hf_cache`, never via `${oc.env:...}` yaml interpolation, so the default Mathpix path never depends on `SWANKI_DATA` at Hydra compose time.
- **GPU 3.** Defaults `CUDA_VISIBLE_DEVICES=3` (the GPU freed from Fish by `scripts/free-gpu-for-mineru.sh`).
- **Page-split via `content_list.json`.** MinerU emits one flat `.md` with NO page markers; `split_content_list_to_pages` groups blocks by `page_idx`, renders text/heading/equation/image/table (skipping `header`/`footer`/`page_number`/etc.), copies images to `output_base/images/` so `ImageProcessor` resolves them, and backfills an empty `page-N.md` for every page in `1..num_pages` (count from `PdfReader`) to keep the per-page index 1:1 and contiguous with the source PDF — downstream stages index these positionally.

content_list.json schema is the documented MinerU 2.x pipeline-backend schema. See [[plan.transition-ocr-to-mineru-dual-path.2026.05.19]].

## 2026-05-21 — Validated against a real MinerU run (mineru 2.7.6)

Ran the runner on the 9-page Wigner paper (GPU 3, pipeline backend). Findings:

- Schema confirmed: `text` blocks carry `type`/`text`/`text_level`/`bbox`/`page_idx`; headings use `text_level`. All 9 pages present and contiguous (page_idx 0-8).
- **New block type `discarded`** — MinerU's own noise bucket (the reprint/copyright footer landed here). It was NOT in the documented schema and initially leaked into `page-1.md` via the fallback branch. Added `discarded` to `_SKIP_TYPES`; MinerU's own flat `.md` omits these too, so skipping aligns us with native output.
- **Per-page reconstruction is clean**: splitter output is byte-for-byte equivalent to MinerU's native flat `.md` (modulo trailing whitespace), so the `content_list.json` -> per-page approach is not lossy. The persistent-MinerU-server-per-page idea remains a viable future simplification for Mathpix-parity, but is not needed for output quality.
- This paper had no image/table/equation blocks (text-only); those branches remain covered by the hand-built unit fixture against the documented schema.

## 2026-05-21 — Default flipped to mineru + luoWhenCausalInference2020 vs Mathpix comparison

Flipped `models.ocr.provider` to `mineru` in all 5 model configs (default.yaml + fish_speech*). The in-code fallback in `pipeline.py` stays `mathpix` (zero-dependency safe default if a config omits the ocr block); the shipped user-facing default is now mineru. Use `models.ocr.provider=mathpix` per-run for handwriting.

Ran MinerU on `luoWhenCausalInference2020` (2-page Nature methods paper, 4 equations + 1 figure) and compared per-page md to the prior Mathpix `md-singles/`:

- **Math delimiters:** MinerU `$...$` / `$$...$$`; Mathpix `\(...\)` / `\[...\]`. Equivalent content; both downstream-safe (markdown_cleaner already normalizes mathpix's, MinerU is already `$`).
- **Images (MinerU win):** MinerU extracts local `images/<hash>.jpg` (6 files, persistent/offline); Mathpix emits expiring `https://cdn.mathpix.com/cropped/...` URLs. This was the original motivation and it holds.
- **Structure:** Mathpix emits semantic LaTeX (`\title`, `\begin{abstract}`, `\author`, `\caption{}`); MinerU emits flat `#` markdown headings and captures the running journal header ("CAUSALITY IN MACHINE LEARNING") as an H1. MinerU keeps the figure-caption text but not as an attached `\caption{}`. Net: MinerU ~+230 words/page (running header + inline caption text).
- **OCR character accuracy (Mathpix win, minor):** MinerU intermittently drops ligatures / chars in the abstract font — "efciently" (efficiently), "woul" (would); earlier Wigner run had "EFFECTIVENSS". Mathpix rendered all correctly. Real but minor and intermittent; it would propagate into card text. Worth watching; the `discarded` cleanup already removes the worst noise.

Verdict: differences are acceptable for the default flip given the local-image and zero-cost wins; the ligature regression is the one thing to monitor on text-dense pages (the downstream LLM card-generation step rephrases text and should correct most ligature drops; markdown_cleaner does regex normalization only and won't).

## 2026-05-21 — OCR promoted to its own Hydra group (per-run switch)

Moved OCR config out of `models/*.yaml` into a dedicated `swanki/conf/ocr/` group (`mineru.yaml`, `mathpix.yaml`) wired into `config.yaml` defaults as `ocr: mineru`. Per-run selection is now `ocr=mineru` (default) or `ocr=mathpix` -- mirrors the `models=fish_speech` pattern and decouples OCR from the LLM/TTS model group. `pipeline.py` reads `self.config.get("ocr", {})` (was `config["models"]["models"]["ocr"]`); the in-code fallback stays `mathpix`. Verified via Hydra compose: `ocr=mathpix` and `ocr=mineru models=fish_speech` resolve correctly.

## 2026-05-25 — `_resolve_mineru_python` for cross-machine env detection

Cherry-picked from local-`main` commit `7b92a73` (concurrent agent's MinerU env fix). Added `_resolve_mineru_python(ocr_config)` that, when the configured `python_bin` doesn't exist on disk, derives the `swanki-mineru` sibling env from the running interpreter's `sys.executable` (walks up to the parent `envs/` dir and looks for `swanki-mineru/bin/python`). Fixes the gilahyper-vs-other-machines path drift where the shipped default is `~/opt/miniconda3/...` but gilahyper has `~/miniconda3/...`. No per-run `ocr.python_bin=` override needed; an explicit override still wins if it exists.

Validated on gilahyper during the GRE page-1 live run: prior to the cherry-pick, the pipeline failed with `FileNotFoundError: ~/opt/miniconda3/envs/swanki-mineru/bin/python` and required `ocr.python_bin=...` to proceed; after the cherry-pick, `_resolve_mineru_python({})` returns `/home/michaelvolk/miniconda3/envs/swanki-mineru/bin/python` directly. Note that the concurrent agent's commit `7b92a73` also touches `scripts/zotero_paper_import.py` (out-of-scope for this PR); only the `swanki/ocr/mineru.py` hunk was cherry-picked.

## 2026-05-25 — Type-annotate `configured` in `_resolve_mineru_python` for mypy

Added `: str` annotation on `configured` so mypy stops flagging the two `return configured` paths as returning `Any` (the underlying `ocr_config.get(...)` returns `Any` from `dict[str, Any]`, which propagates through `os.path.expanduser`). Mirrors the existing `return str(sibling)` pattern. Trivial divergence from `7b92a73` -- a 5-char addition -- so the upstream PR conflict will be a clear "keep ours".

## 2026.06.06 — GPU pin honors the ambient allocation (SLURM)

Dropped the hardcoded `CUDA_VISIBLE_DEVICES="3"` default. New `_ocr_gpu_pin(ocr_config)` returns the configured `cuda_visible_devices` only when explicitly set, else `None` so the subprocess inherits the ambient `CUDA_VISIBLE_DEVICES`. Under SLURM `--gres=gpu:1` the cgroup exposes the allocated card as local index 0, so a baked-in "3" was out of range; inheriting is correct. `mineru.yaml` sets `cuda_visible_devices: null` (inherit) and fixes the stale `~/opt/miniconda3` `python_bin` default to `~/miniconda3` per [[reference_gilahyper_conda_paths]]. Tested in `tests/test_ocr_mineru_gpu_pin.py` (no implicit "3", explicit pin honored). Part of [[plan.slurm-native-serverless-fish.2026.06.06]] / [[runbook.slurm-cutover]].

## 2026.11.27 - Keep figure-legend tails; backfill from the text layer

On Cell-format papers MinerU files the tail of a long figure legend, and sometimes a whole legend, under `discarded`, which `_render_block` dropped. `is_caption_continuation` now keeps a `discarded` block that starts with a panel label such as `(J)` or with `Figure N.`/`Fig.`/`Table`/`Scheme` and is at least 150 characters long. Regions MinerU leaves out of every block are recovered afterwards by [[swanki.ocr.text_layer]], called from `convert_pdf_mineru` when `ocr.text_layer_backfill` is true.

## 2026.11.30 - MinerU 2.7.6 to 4.2.3

MinerU 4 is a rewrite, not an upgrade in place. `mineru.cli.common.do_parse`, the `pipeline`/`vlm-auto-engine`/`hybrid-auto-engine` backends, the `mineru[pipeline]` extra, the `lang` hint and `mineru.json` are gone. What replaced them, and what changed here:

- **Entry point.** The worker ([[scripts.run_mineru_swanki]]) calls the stateless SDK, `mineru.parser.parse(pdf, tier=..., ocr_mode=...)`. The other entry point, `mineru parse`, goes through a local "Doclib" server that caches documents, has usage telemetry on by default and can be configured to parse remotely. The stateless SDK is outside all three: nothing is sent anywhere. `MINERU_TELEMETRY_DISABLED=1` and `HF_HUB_DISABLE_TELEMETRY=1` are set regardless.
- **Tiers replace backends.** `ocr.tier`: `basic` is small models only, which is what `pipeline` was; `standard` adds the MinerU2.5-Pro 1.2B VLM; `advanced` spends more VLM compute and reads chart data out as text; `flash` uses the text layer alone. Default is `standard`. On the 11-page test paper `standard` took 15 s of inference against 25 s for `basic`, and read `S x v = 0` where `basic` read `S x V = O`.
- **Engines.** `ocr.small_backend: torch` and `ocr.vlm_engine: llama-cpp`, passed as `MINERU_MODEL_SMALL_BACKEND` / `MINERU_MODEL_VLM_ENGINE` so MinerU does no hardware probing and writes no choice back to its config. The VLM runs on llama.cpp's Vulkan backend. vLLM (`mineru[full]`) is the alternative; it reserves most of a card by default, and Fish shares the card in a SLURM job, so it is not installed.
- **GPU pin.** Vulkan ignores `CUDA_VISIBLE_DEVICES`. Under SLURM the cgroup hides every card but the allocated one from both runtimes, which is the production path. For a manual pin, `ocr.cuda_visible_devices` is now also exported as `GGML_VK_VISIBLE_DEVICES`.
- **Home.** `MINERU_HOME=$SWANKI_DATA/models/mineru/home` holds MinerU's config and weights (2.1 GB for `standard`), so nothing lands in `~/.mineru`. Override with `ocr.mineru_home`; `ocr.hf_home` is gone. `HF_HOME` stays beside it at `models/mineru/hf_cache`.
- **xet.** `HF_HUB_DISABLE_XET=1`. The xet CDN (`cas-server-direct.xethub.hf.co`) is unreachable from gilahyper; the first `standard` run sat for ten minutes retrying the VLM download before I found it in `hf_cache/xet/logs/`. Plain HTTPS downloads the same files in seconds.
- **torch.** `mineru[torch]` now resolves to torch 2.15 with CUDA 13.2 wheels, which work on the 580 driver, so the `torch<2.11` pin is dropped.
- **License.** "MinerU Open Source License": Apache 2.0 plus two terms, a separate commercial license above 100 million monthly users or USD 20 million monthly revenue, and an attribution duty when offering MinerU as an online service to third parties. Neither applies to local use.

Changes to the content list that the splitter now handles:

| MinerU 4                                                         | Was                                                        | Handling                                                                                                                                                                        |
|------------------------------------------------------------------|------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `header`, `footer`, `page_number`, `page_footnote`, `aside_text` | one `discarded` bucket                                     | skipped as before; `is_caption_continuation` now looks at every skipped type, because the Figure 5 legend tail on the thornburg paper moved from `discarded` to `page_footnote` |
| one `image`/`chart` per figure panel                             | one `image` per figure                                     | merged back, see [[swanki.ocr.figures]]                                                                                                                                         |
| `chart` blocks                                                   | did not exist; the fallback branch would have dropped them | rendered like images                                                                                                                                                            |
| `list`, `index` with `list_items`                                | text blocks                                                | one paragraph per item                                                                                                                                                          |
| `code` with `code_body`                                          | none                                                       | fenced, with caption                                                                                                                                                            |
| `equation` text is bare LaTeX                                    | already wrapped in `$$`                                    | wrapped here                                                                                                                                                                    |
| `<sup>34</sup>`, `<sub>2</sub>` in text                          | flattened: "modification,34"                               | `$^{34}$`, `$_{2}$`; a subscript longer than four characters is a mis-detected word and is unwrapped                                                                            |
| `*_footnote` holds legend bodies                                 | mostly empty                                               | rendered after the caption                                                                                                                                                      |
| image names `page_2_chart_18.jpg`                                | content hashes                                             | no change needed                                                                                                                                                                |

Checked against the 2.7.6 output of the same PDFs: `elsemmanWholecellModelingYeast2022` 69,862 to 66,858 characters, 5 images both; `thornburgBringingGeneticallyMinimal2026` 189,012 to 183,500 characters, 12 images both, 46 to 53 display equations. A 5-gram comparison of the prose found no paragraph lost in either direction beyond re-tokenised LaTeX. Run through `Pipeline.split_pdf` / `convert_to_markdown` / `clean_markdown` with the production overrides under `srun --gres=gpu:1`: 18 s for 11 pages, 43 s for 39, 103 s for the 63-page Bishop CH02. No card or audio generation was run on 4.2.3 output.

The 2.7.6 env is kept at `~/miniconda3/envs/swanki-mineru-2.7.6`. Rolling back means moving it back to `swanki-mineru` and checking out the commit before this one; the old code cannot read 4.x output and the new code cannot drive 2.x.

---
id: saj6ueflne6gjiywvgc005f
title: Swanki Reading Redeliver
desc: ''
updated: 1795823275003
created: 1795823275003
---

## 2026.11.27 - Deliver a regenerated reading without losing the other tracks

A reading-only regen (`mode=audio_only audio=reading`) writes a directory that holds only the reading, and Zotero delivery replaces a paper's whole bundle, so delivering that directory would drop the cards, summary and lecture. The merge-aware delivery of PR #50 is not on main.

This no-GPU job takes the newest `$SWANKI_DATA/<regen base>*` directory, moves the old reading, `full_read`, `reading_chunks` and reports into `<full dir>/_superseded_<timestamp>/` (nothing is deleted), copies the new reading in under the full directory's audio prefix, calls `sync_to_zotero` on the full directory, then submits `swanki_finalize_abs.sbatch` with a per-paper dirty flag. Submit it with `--dependency=afterok:<regen job>` and the four `SWANKI_REDELIVER_*` variables documented in the script header.

The ABS finalizer it submits uses `--dependency=singleton`, so it waits behind every earlier `swanki-abs` job, pending ones included. On 2026.11.26 three finalizers sat behind finalizers whose own generation jobs had not started; they were released by hand with `scontrol update Dependency=`.

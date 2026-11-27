---
id: jayn25pfcfy1imm0vmfmqc0
title: '24'
desc: ''
updated: 1787787476067
created: 1787787476067
---

## Context

The generation queue was built as a producer/consumer pair in `b5a072f` (2026-06-01,
"fire-and-forget serial generation queue"): `scripts/swanki_enqueue.sh` writes a JSON
spec into `~/.swanki-queue/pending/`, and `scripts/swanki_queue.sh` — a systemd `--user`
unit, `swanki-queue.service` — drains one spec at a time with FIFO ordering, an atomic
claim, and orphan requeue. `notes/scripts.swanki_queue.md` is explicit about why it was
serial rather than SLURM: "The bottleneck is the single shared Fish TTS server, not
compute slots — one swanki run already saturates all its workers, so parallelism only
thrashes the GPU." SLURM was carried only as a "forward-compat stub".

That premise is dead. Per-job Fish — a TTS server brought up *inside* each SLURM job on
a derived free port exported as `SWANKI_FISH_PORTS` — removed the single-shared-server
bottleneck entirely. On 2026-06-06 the stub became the real backend
([[plan.slurm-native-serverless-fish.2026.06.06]], [[runbook.slurm-cutover]]), and every
job since has gone through `sbatch scripts/swanki_job.sbatch`. The drainer has not run
in months: `systemctl --user list-unit-files | grep -i swanki` returns nothing, and
`~/.swanki-queue/pending/` holds zero specs.

What makes this urgent rather than cosmetic is a silent-success failure mode.
`scripts/swanki_enqueue.sh:39` reads `EXECUTOR="${SWANKI_QUEUE_EXECUTOR:-local}"` — the
default is the **dead** backend. A bare `scripts/swanki_enqueue.sh --pdf … --key …`
validates its arguments, writes a spec to `pending/`, prints `queued: <path>`, and exits
`0`. Nothing will ever pick it up. This is the same species of bug as the prompt-routing
one that opened this session: the command succeeds, the work never happens, and nobody
finds out until someone wonders where the cards went.

Compounding it, the token `local` means two different things across the pair. In
`swanki_enqueue.sh:106+` `local` means "write a JSON spec and stop." In
`swanki_queue.sh:89-93` `local` means "conda activate swanki && swanki ${args[@]}" — run
it *now*, inline. One is a queue operation, the other is an execution strategy. That
collision is the concrete form of "things getting confused."

So: retire the bash queue, and replace it with a **dispatch layer** — a typed
job-submission contract in Python with pluggable backend connectors. On gilahyper the
connector is SLURM, and **SLURM remains the protocol here**; "retire the queue" must not
be read as "stop using SLURM." The point of the layer is that a future VM without SLURM
gets a *different connector* — some cheaper, lighter queueing system for this job shape —
rather than a fork of the submission logic. "Endpoint" here means a stable typed
contract other code can call (`submit(spec) -> handle`), not a shell script and not a
network service; nothing in this plan opens a socket.

## Relevant Files

| Path                                                                | Action    | Purpose                                                                                              | Stance  |
|---------------------------------------------------------------------|-----------|------------------------------------------------------------------------------------------------------|---------|
| `swanki/dispatch/__init__.py`                                       | NEW       | Package export surface: `JobSpec`, `SubmitResult`, `get_backend`.                                    | n-a     |
| `swanki/dispatch/spec.py`                                           | NEW       | Pydantic `JobSpec` (pdf, key, content_key, voice, author, extra, chaining) + hydra argv composition. | n-a     |
| `swanki/dispatch/backend.py`                                        | NEW       | `DispatchBackend` Protocol + registry keyed by name.                                                 | n-a     |
| `swanki/dispatch/backends/slurm.py`                                 | NEW       | sbatch connector: `SWANKI_JOB_*` export, dependency composition, `--parsable` jobid.                 | n-a     |
| `swanki/dispatch/backends/local.py`                                 | NEW       | Inline connector (the VM-without-SLURM path); the drainer's 4-line branch, lifted.                   | n-a     |
| `swanki/dispatch/backends/noop.py`                                  | NEW       | Dry-run connector: compose and print the argv, submit nothing.                                       | n-a     |
| `swanki/dispatch/__main__.py`                                       | NEW       | Thin CLI: same flags as today's enqueue script, so recipes keep working.                             | n-a     |
| `tests/test_dispatch_spec.py`                                       | NEW       | Argv composition, validation, `extra` splitting, author-with-space.                                  | n-a     |
| `tests/test_dispatch_backends.py`                                   | NEW       | Backend selection, slurm command construction (no real sbatch), noop output.                         | n-a     |
| `scripts/swanki_enqueue.sh`                                         | MODIFY    | Becomes a ~10-line shim that execs the Python CLI; slurm default.                                    | in-flux |
| `scripts/swanki_queue.sh`                                           | DELETE    | 226-line bash drainer. Not installed, not running, no pending specs.                                 | n-a     |
| `scripts/swanki-queue.service`                                      | DELETE    | systemd unit for the drainer. Not installed on any machine.                                          | n-a     |
| `scripts/swanki_dequeue.sh`                                         | DELETE    | 192-line spec slicer/dashboard; operates only on `pending/` for the drainer.                         | n-a     |
| `Makefile`                                                          | MODIFY    | `queue`, `queue-list`, `queue-clean-failed` all shell out to `swanki_dequeue.sh`.                    | stable  |
| `scripts/swanki_job.sbatch`                                         | REFERENCE | The SLURM job body. Do not restructure — see Gotcha 6.                                               | stable  |
| `scripts/swanki_finalize_abs.sbatch`                                | REFERENCE | No-GPU ABS finalizer, chained per chapter. Dispatch must keep submitting it.                         | stable  |
| `CLAUDE.md`                                                         | MODIFY    | "Generation Queue" section + the "Legacy local drainer" paragraph.                                   | stable  |
| `.claude/skills/swanki-queue/SKILL.md`                              | MODIFY    | 86-line skill whose premise (edit specs in `pending/`) largely evaporates.                           | in-flux |
| `notes/scripts.swanki_queue.md`                                     | MODIFY    | Append a retirement section; keep the rationale as history.                                          | stable  |
| `notes/scripts.swanki_enqueue.md`                                   | MODIFY    | Record the shim + where the logic moved.                                                             | stable  |
| `notes/scripts.swanki_dequeue.md`                                   | MODIFY    | Append retirement.                                                                                   | stable  |
| `notes/runbook.slurm-cutover.md`                                    | REFERENCE | The 2026-06-06 migration record; this plan finishes it.                                              | stable  |
| `swanki/delivery/source.py`                                         | REFERENCE | `SyncSource` Protocol at line 52 — the in-repo precedent to copy.                                    | stable  |
| `notes/plan.guard-book-voice-prompts-in-enqueue-path.2026.08.23.md` | REFERENCE | Wants a submit-time voice/prompt gate; this layer is where it lands.                                 | in-flux |

## Key Design Decisions

1. **Delete the drainer outright rather than deprecate it.** `swanki_queue.sh` (226
   lines) plus `swanki_dequeue.sh` (192 lines) plus the unit file is ~420 lines of
   unexercised machinery guarding a directory with zero files in it. Leaving it in place
   is what produced the `local`-default trap: a plausible-looking path that silently does
   nothing. A tombstone section in `notes/scripts.swanki_queue.md` preserves the
   rationale; git preserves the code.

2. **Dispatch lives in `swanki/`, not `scripts/`.** This is the decisive constraint.
   `.pre-commit-config.yaml` scopes ruff and ruff-format to `^(swanki|tests)/`, mypy to
   `^swanki/`, and pytest to `^(swanki|tests)/.*\.py$`; there is no shellcheck hook.
   Nothing in the repo lints, type-checks, or tests `scripts/` — a scripts-only change
   gets **zero** automated coverage. Under `swanki/` the same code gets `mypy --strict`
   and pytest for free. Rejected: rewriting the pair as better bash — it would be
   correct today and unverified forever, and it cannot express a typed contract.

3. **A `DispatchBackend` Protocol, following `SyncSource`.** `swanki/delivery/source.py:52`
   already establishes the pattern: a `typing.Protocol` with a small method surface and
   concrete implementations registered by name. A future queueing system becomes a new
   class plus a registry entry — the user's "some other queueing sys … cheaper for this
   kind of job" — not a fork of the submission path. Rejected: an ABC with shared base
   behavior; there is nothing meaningful to share between "sbatch this" and "run it now,"
   and a Protocol keeps the connectors independent.

4. **Argv composition moves into `JobSpec`, once.** Three places compose the identical
   hydra argv today and can drift: `scripts/swanki_job.sbatch:169-176`,
   `scripts/swanki_queue.sh:78-84`, and the hand-run recipe in the CLAUDE.md "Workstation
   Defaults" section. Deleting the drainer removes one. Putting composition in the model
   makes it testable, and the sbatch's copy stays only because the sbatch must run
   standalone (Gotcha 6). Two copies with a test pinning one beats three with none.

5. **The default executor flips `local` -> `slurm`.** A bare invocation on gilahyper
   should do the right thing. This is the direct fix for `swanki_enqueue.sh:39`. The
   knob keeps its name — `SWANKI_QUEUE_EXECUTOR` is in muscle memory, CLAUDE.md, and
   auto-memory (`reference_slurm_enqueue_audio_default.md`) — but an unknown value must
   now be a hard error, never a silent fallback.

6. **`local` is redefined to mean "run it inline, now."** The queue-writing sense dies
   with the spec directories, so the collision resolves itself: one token, one meaning,
   and it is the meaning `swanki_queue.sh:89-93` already used. This is precisely the VM
   path the user described — a box with no SLURM runs `local` and blocks until done.

7. **Keep a CLI entry point at the current path.** `scripts/swanki_enqueue.sh` becomes a
   shim that execs the Python CLI, so every CLAUDE.md recipe, chaining script, and habit
   keeps working unchanged. Rejected: a hard cutover to a new command name — it would
   invalidate the documented enqueue line in the middle of an active generation campaign.
   Whether the *name* should eventually change is deliberately left open (Open Questions).

8. **The voice/prompt validation gate is designed for, not built here.**
   [[plan.guard-book-voice-prompts-in-enqueue-path.2026.08.23]] wants a submit-time
   (pre-GPU) check that voice and prompt config agree. `JobSpec` validation is exactly
   the right seam — it runs before a GPU is allocated, and a Pydantic validator fails
   loudly. Rejected: folding that gate into `swanki_job.sbatch`, which only fires *after*
   SLURM has granted a GPU, wasting an allocation to discover a config mismatch. This
   plan builds the seam and stops; that plan fills it.

9. **No spec files, no FIFO, no state machine.** SLURM already owns queueing, ordering,
   dependencies, and retry. Reimplementing `pending/ running/ done/ failed/` in Python
   would rebuild the thing being retired. `submit()` returns a handle and the backend
   owns the job from there. Consequence: `.claude/skills/swanki-queue/`'s reorder and
   edit-a-spec workflows have no replacement — by design, since `scancel` and re-submit
   cover them.

## Approach

**The contract.** `JobSpec` is a Pydantic model holding what a generation job needs:
`pdf` (a path that must exist — today's `[ -f "$pdf" ]` check at `swanki_enqueue.sh:62`,
promoted to a validator), `citation_key`, optional `content_key`, `voice` (defaulting to
`fish_speech`), optional `author`, and `extra` as a raw override string. Chaining fields
— `singleton: bool`, `after: str | None`, `dependency: str | None` — ride along on the
spec even though only the SLURM connector reads them; a future backend with its own
ordering primitive can interpret them, and a backend that has none rejects them
explicitly rather than dropping them. The model exposes two derived views: the hydra
argv (`pdf_path=…`, `citation_key=…`, the pinned `audio=all anki=default ocr=mineru
models=<voice> zotero=default`, the conditional `content_key`/`+output_dir`/`+author`,
`pipeline.processing.confirm_before_generation=false`, then the split `extra`), and the
`SWANKI_JOB_*` environment mapping the sbatch consumes.

**The connector.** `DispatchBackend` is a Protocol with one required method,
`submit(spec: JobSpec) -> SubmitResult`, plus a `name` attribute. `SubmitResult` carries
a backend-opaque `job_id` (a SLURM jobid; `None` or a synthetic id for `local`/`noop`)
and the log path, so the caller can chain and so the finalizer submission has something
to depend on. Registry lookup by name, with an unknown name raising — never defaulting.

**The three connectors.**

- `slurm` — a faithful port of `swanki_enqueue.sh:66-105`. Compose `deps` from
  `singleton` / `afterok:<after>` / raw `dependency`, comma-join (comma is AND in
  sbatch), build the `sbatch --parsable --job-name --export=ALL --output=…` argv, splice
  `SWANKI_SBATCH_EXTRA` word-split, export the `SWANKI_JOB_*` block, and return the
  jobid. Log path stays `~/.swanki-queue/logs/slurm-%j.log`.
- `local` — the drainer's `swanki_queue.sh:89-93` branch: activate the env, run `swanki`
  with the composed argv, block, propagate the exit code. This is the VM path.
- `noop` — compose everything, print it, submit nothing. Replaces both today's `noop`
  branch and the `DRY_RUN=1` path, which collapse into one thing.

**Job inputs cross into the sbatch as exported `SWANKI_JOB_*` variables, not `--export=…`
key/value pairs.** This is deliberate and documented (`notes/scripts.swanki_enqueue.md`,
2026.06.06): `--export` splits on commas, which mangles a multi-token `--extra` and a
spaced `--author`. Python must reproduce this exactly — mutate the child environment, do
not build an `--export` list:

```python
env = {**os.environ, "SWANKI_JOB_PDF": str(spec.pdf), "SWANKI_JOB_EXTRA": spec.extra}
subprocess.run(sbatch_argv, env=env, check=True, capture_output=True, text=True)
```

**Order of work.** (1) Build `swanki/dispatch/` with tests and get it green under
`mypy --strict`. (2) Verify the `slurm` connector's composed argv is byte-identical to
the bash version's under `DRY_RUN`, for a paper, a book chapter, and a chained
`--singleton --after`. (3) Replace `scripts/swanki_enqueue.sh` with the shim. (4) Delete
`swanki_queue.sh`, `swanki-queue.service`, `swanki_dequeue.sh`, and repoint the three
`Makefile` targets. (5) Update CLAUDE.md, the skill, and the four module notes. (6)
Submit one real chapter end to end and confirm it reaches ABS.

**Out of scope.** The voice/prompt gate itself (decision 8). Anything inside
`swanki_job.sbatch` beyond leaving it callable. The delivery chain — Zotero -> Anki ->
ABS, and `feedback_queue_done_means_delivered`'s ordering requirement — is the sbatch's
job and stays there. No actual second queueing backend is written; the plan only proves a
third connector is a class, not a fork.

## Gotchas

1. **`local` means two different things in the two scripts.** `swanki_enqueue.sh:106+`
   treats it as "write a spec"; `swanki_queue.sh:89-93` treats it as "run swanki inline."
   Do not port both senses. Sidestep: `local` keeps exactly the execution sense, the
   spec-writing sense is deleted with the drainer, and an unknown `SWANKI_QUEUE_EXECUTOR`
   raises rather than falling back.

2. **`$extra` is word-split on purpose; `--author` is not.** `swanki_enqueue.sh:82-83`
   and `swanki_job.sbatch:174-176` both carry `# shellcheck disable=SC2206` because
   callers pass multiple hydra overrides in one `--extra` string. `--author` routinely
   contains a space and is safe only because it never touches `$extra`. Sidestep: split
   `extra` with `shlex.split` (not `.split()`, which mishandles a quoted override), and
   pass `author` as a single unsplit argv element. Cover both with a test.

3. **`~/.swanki-queue/` is live state, not queue debris.** It holds `logs/` — every
   `slurm-<jobid>.log`, the substrate of all forensics — plus `abs.lock`, `anki.lock`,
   the `abs-dirty` flag, and `regen-2026.08.11-job-deck-map.tsv`. Sidestep: delete
   *nothing* under that root in this change. The only candidates for later cleanup are
   the six spec dirs (`pending/ running/ done/ failed/ held/ undelivered/`), and that is
   an Open Question, not part of the work.

4. **`scripts/swanki_dequeue.sh` and three `Makefile` targets are collateral.** Not in
   the original brief: `swanki_dequeue.sh` is 192 lines of spec slicer/dashboard reading
   `$SWANKI_QUEUE_DIR/pending/`, and `Makefile`'s `queue`, `queue-list`, and
   `queue-clean-failed` all shell out to it. Deleting the drainer strands all four.
   Sidestep: delete the script and repoint the Makefile targets at `squeue`/`sacct` in
   the same commit, so `make queue` never becomes a dashboard of an empty directory.

5. **The finalizer's `SWANKI_ABS_DIRTY` must stay per chapter.**
   `scripts/swanki_finalize_abs.sbatch` is submitted per chapter as
   `--dependency="singleton,afterok:<jobid>"` with a chapter-specific flag path. With a
   shared default flag, a finalizer mid-refresh deletes a newer chapter's flag on
   completion and that chapter **silently never reaches ABS**. Sidestep: if dispatch ever
   grows finalizer submission, the flag path is a required field derived from
   `content_key`, never a default.

6. **`feat/merge-aware-delivery` is in flight on `swanki_job.sbatch`.** That worktree
   (`/home/michaelvolk/projects/Swanki.worktrees/feat/merge-aware-delivery`, commit
   `1b35299`, pushed) rewrites the delivery section around lines 222-260. Sidestep: touch
   `swanki_job.sbatch` in this work only if unavoidable, and if so only above line 200.
   Land whichever branch is ready first and rebase the other.

7. **Pre-commit covers nothing under `scripts/`.** ruff, ruff-format, mypy, and pytest
   are all path-scoped to `^(swanki|tests)/` (mypy to `^swanki/`), and there is no
   shellcheck hook. A regression introduced in the bash shim is invisible to CI. Sidestep:
   keep the shim to `exec python -m swanki.dispatch "$@"` — few enough lines to read in
   one glance, with all logic on the covered side.

8. **`--singleton` chains stall silently on a failure.** A chapter submitted
   `--dependency=afterok:<prev>` enters `DependencyNeverSatisfied` when `<prev>` fails and
   sits in `squeue` forever, looking pending. Sidestep: the new CLI should not paper over
   this, but the module note must state it, and any future status command must surface
   the `(DependencyNeverSatisfied)` reason column rather than reporting "queued."

9. **Tests cannot import from `scripts/`.** It is not a package; the precedent for
   reaching in is `sys.path` insertion (`tests/test_swanki_anki_sync.py:18-21`). Sidestep:
   moot by construction — everything testable lives in `swanki/dispatch/`, so the new
   tests are ordinary imports.

10. **New `swanki/*.py` files must carry the exact 4-line frontmatter docstring.** The
    local `check-frontmatter` pre-commit hook requires path, `[[dotted.note]]`, the GitHub
    URL, and `Test file: tests/test_<name>.py`, followed by a one-line description; ruff
    enforces `convention = "google"` on the rest. Sidestep: write the header first on
    every new file, including `backends/*.py`.

11. **If any config lands in a Hydra group, use `defaults:` inheritance.** Groups do not
    merge — each variant file is a full standalone copy, which has already caused real
    drift here (`book_voice.yaml`'s `cards.system` went stale for three months; five
    `models/fish_speech_*.yaml` files are each missing seven keys present in
    `fish_speech.yaml`). Sidestep: prefer no new group at all; if one is unavoidable,
    follow `swanki/conf/prompts/glossary.yaml` and
    `swanki/conf/prompts/solution_manual.yaml`, which inherit via
    `defaults: [default, _self_]`.

## Verification

**Automated.** `pytest tests/test_dispatch_spec.py tests/test_dispatch_backends.py` —
argv composition for a paper (no `content_key`) and a book chapter (`content_key` +
derived `+output_dir=<key>/<content_key>`); `extra` splitting via `shlex` including a
quoted override; an author containing a space surviving as one argv element; a missing
PDF raising at construction; an unknown executor name raising. Then
`mypy --strict swanki/dispatch/`, `ruff check swanki/dispatch/ tests/`, and a full
`pytest` to confirm the delivery and sync suites are untouched.

**Differential smoke, before deleting anything.** Capture the bash version's output
first, then compare:

```bash
cd /home/michaelvolk/Documents/projects/Swanki
DRY_RUN=1 SWANKI_QUEUE_EXECUTOR=slurm scripts/swanki_enqueue.sh \
  --pdf <real.pdf> --key someKey --content-key someKey_CH03_a-slug \
  --voice fish_speech_bishop --author "Christopher Bishop" \
  --extra "audio=lecture cards.max=20" --singleton
```

Run it on `main` and on the branch; the composed sbatch argv, the dependency expression,
and all six `SWANKI_JOB_*` values must match. Repeat with `--after <jobid>` to confirm the
comma-joined `singleton,afterok:<jobid>` form.

**Live submission.** Submit one real chapter with `SWANKI_QUEUE_EXECUTOR` unset, to prove
the flipped default:

```bash
scripts/swanki_enqueue.sh --pdf <real.pdf> --key <key> --content-key <key>_CH##_<slug>
squeue -u "$USER" -o '%.10i %.10P %.20j %.8T %.10M %R'
```

Exactly one `swanki` job RUNNING (one GPU — swanki holds one at a time), a jobid printed
on stdout, and `~/.swanki-queue/logs/slurm-<jobid>.log` appearing. Then
`sacct -j <jobid> --format=JobID,State,Elapsed,ExitCode -X` for `COMPLETED`, and confirm
the chapter reaches Zotero, headless Anki, and ABS in that order
(`feedback_queue_done_means_delivered`).

**Manual checks.**

- `ls ~/.swanki-queue/` still shows `logs/`, `abs.lock`, `anki.lock`, `abs-dirty`, and
  `regen-2026.08.11-job-deck-map.tsv`.
- `make queue` and `make queue-list` do something useful, not error on a deleted script.
- `grep -rn "swanki_queue\.sh\|swanki_dequeue\.sh\|SWANKI_QUEUE_EXECUTOR" --include='*.md'
  --include='*.sh' --include='Makefile' .` returns only historical prose in `notes/`.
- `python -m swanki.dispatch --help` prints the same flag set the bash script documents
  at `swanki_enqueue.sh:17-35`.

## Open Questions

1. **Rename `scripts/swanki_enqueue.sh`?** Undecided, and deliberately so. "Enqueue" is
   now a misnomer — nothing is enqueued locally; a job is *submitted* to a backend. But
   the name is in CLAUDE.md, the skill, auto-memory, and chaining scripts, and this is a
   live campaign. Options: (a) keep the path, shim forever; (b) keep the path, add
   `swanki-submit` to `[project.scripts]` in `pyproject.toml` (alongside `swanki`,
   `swanki-cut`, `swanki-to-anki`, …) as the preferred name; (c) hard rename with a
   deprecation shim. (b) is cheapest and reversible. User's call.

2. **What becomes of `.claude/skills/swanki-queue/`?** Its 86 lines are built around spec
   files: reorder by renaming the timestamp prefix, hand-edit the `author` field of a spec
   JSON (SKILL.md:65 — a path that bypasses `swanki_enqueue.sh` entirely and can produce a
   spec the validator would reject), prune `failed/`. None of that survives. Rewrite it as
   a SLURM-facing skill (`squeue`, `scancel`, resubmit, read
   `~/.swanki-queue/logs/slurm-<jobid>.log`, spot `DependencyNeverSatisfied`), or delete
   it? A rewrite seems right — the *intent*, "let me look at and adjust the pending work,"
   is still real — but the surface changes completely.

3. **Archive or remove the six spec dirs?** `pending/ running/ done/ failed/ held/
   undelivered/` under `~/.swanki-queue/` hold historical specs from the June campaign
   (`done/` and `failed/` were last written 2026-06-09; `undelivered/` 2026-06-06). They
   are machine-local, unversioned, and nothing reads them after this change, but they are
   a record of what was generated. `trash` them, leave them, or fold anything worth
   keeping into the notes? Note `queue.log` (29 KB) is in the same category. Whatever is
   chosen, it is a separate manual step — not part of the code change.

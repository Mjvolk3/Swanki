---
id: 5919f28fc4494149b81400c
title: Lecture
desc: ''
updated: 1773142603440
created: 1773142603440
---

## 2026.03.10 - Educational lecture generation with semantic chunking and self-refinement

Extracted from monolithic audio module. Implements `chunk_by_headers` for semantic section splitting, `generate_and_validate_chunk` with per-section LLM critique, and an iterative refinement loop (`_refine_transcript`) targeting 50% of source length. Uses `instructor` for structured `LectureTranscriptFeedback` responses.

## 2026.03.11 - Lecture transcript refactor (Step 4)

Major overhaul addressing two problems: false mid-lecture conclusions when SI pages follow the main paper, and broken per-section word budgets causing excessively long lectures. Part of ([[plan.major-refactor-sequence.plan-0]]).

- **Length control refactor**: Removed `section_budget_words` / `section_max_words` params from `generate_and_validate_chunk()`. Critique prompt now checks quality only (LaTeX, citations, lists, tone). Length enforcement moved to `_refine_transcript()` via source-word ratio — injects length-reduction feedback when ratio > 0.7, logs warning when < 0.3. System prompt target changed to "40-60% of source manuscript length".
- **Broadened `chunk_by_headers()`**: Now matches unnumbered headers (`## Methods`, `## Results`) in addition to numbered (`## 1.0 Introduction`). Uses two regex patterns tried in order: numbered first, unnumbered fallback. Requires h2+ to avoid matching h1 titles.
- **SI splitting**: `generate_lecture_audio()` accepts `si_start_page` to split `markdown_files` into main and SI. Main content is chunked; SI is indexed separately.
- **SI indexing**: New `build_si_index()` parses SI content at markers (Extended Data Fig, Supplementary Fig, Table S, Methods headers) into a `dict[str, str]`. New `extract_relevant_si()` scans each main section for SI references and returns matched snippets with fuzzy key normalization.
- **SI enrichment**: Per-section SI snippets passed to `generate_and_validate_chunk()` via `si_reference_content` param, appended to user message. Single-pass path passes truncated SI directly. SI instructions appended to system prompt.
- **SI balance constraint**: When SI content is provided, critique prompt includes an SI BALANCE CHECK requiring at least 50% main paper coverage.

## 2026.03.12 - Migrate from instructor/OpenAI to pydantic-ai agents

Replaced dual-client pattern (`instructor.from_openai()` + `instructor.patch()`) with `lecture_critic_agent` and shared `text_agent` from `swanki.llm.agents`. Removed `openai_client` and `instructor_client` parameters from all functions. Three structured call sites now use `lecture_critic_agent.run_sync()` for critique and `text_agent.run_sync()` for generation/refinement. Critique-regenerate loop preserved identically. Part of Step 5 ([[plan.major-refactor-sequence.plan-0]]).

## 2026.03.13 - Lecture structure enforcement, analogy rule, section-aware assembly, bookends, acronyms

Addresses quality issues identified from listening to merzbacher paper lecture: meandering structure, over-analogizing, no section pauses, no bookend announcements.

- **Structure enforcement**: System prompt now mandates labeled sections (Introduction, 2-4 Results/Discussion, Conclusion and Future Directions) separated by `---SECTION_BREAK---` markers
- **Analogy rule**: New rule 7 -- "Use analogies to illuminate, not replace. Every analogy must be followed by the precise technical statement"
- **Section-aware assembly**: Replaced flat `combine_audio` with `combine_audio_with_section_pauses` for real silence between lecture sections
- **Bookends**: Generates lecture-specific bookends ("Today's lecture is posted as: ..." / "And with that we conclude: ...") via new `paper_title` parameter
- **Acronyms**: `extract_acronyms()` scans source content and injects definitions into the system prompt

## 2026.03.15 - Great Courses style overhaul, methods/SI classification, length caps, prosody improvements

Major lecture quality pass driven by listening to thornburg (39 min, repetitive methods sections) and docter (lecture longer than reading). Four areas of change.

- **System prompt rewrite**: Replaced generic educator prompt with Great Courses-style instructions. Influences: Sagan, Feynman, Lane. Mandatory opening roadmap ("Today we'll cover three things..."), spoken section transitions (no markdown headers), author-faithful tone (modest, never overselling), ban on meta-commentary ("in the text, an image shows", "for audio purposes"). Length target tightened from 40-60% to 25-35% of source.
- **Methods/SI section classification**: New `_PREAMBLE_HEADERS` and `_METHODS_SI_HEADERS` regex patterns. After `chunk_by_headers()`, sections are classified into main (drives lecture structure) vs methods/SI (enrichment only). Uses positional cascade: once a methods header (e.g., "KEY RESOURCES TABLE") is seen, all subsequent sections are methods/SI. Methods/SI content is indexed via `build_si_index()` and passed to main sections as enrichment context through the existing `extract_relevant_si()` pipeline. For thornburg: 67 sections reduced to 12 main + 55 enrichment.
- **Hard length cap**: `_refine_transcript()` now truncates at `min(source_words, 4500)` after refinement, finding the last sentence boundary. Prevents lectures from exceeding ~30 minutes regardless of refinement loop outcome.
- **Prosody**: Paragraph-only TTS chunking via `chunk_text_paragraphs()` (4500 char max, never mid-sentence). 3-second section pauses (up from 2s). SSML `<break>` tags injected via `add_tts_pauses()`. Premium `eleven_multilingual_v2` model for lecture TTS; all other audio types use cheaper `eleven_flash_v2_5`.

## 2026.04.03 - Fish Speech prosody tags and tts_kwargs passthrough

Added Fish Speech inline prosody tag support for lecture audio generation, producing more expressive and natural-sounding lectures when using the self-hosted TTS provider.

- **Prosody tag instructions**: When `provider=fish_speech`, appends `_FISH_SPEECH_TAG_INSTRUCTIONS` to the lecture system prompt. Instructs the LLM to insert `[pause]`, `[short pause]`, `[emphasis]`, `[excited]`, and `[inhale]` tags sparingly (1-3 per section) for natural pacing and emphasis. ElevenLabs path is unchanged.
- **Provider-aware pauses**: `add_tts_pauses()` call now passes the provider so post-processing uses `[pause]` tags instead of SSML `<break>` for Fish Speech.
- **tts_kwargs passthrough**: `generate_lecture_audio()`, bookend calls, and all `text_to_speech()` calls forward `**tts_kwargs`.
- **Critic accepts Fish Speech tags**: `_CRITIQUE_PROMPT_FISH_SPEECH` variant adds an exception so `[pause]`, `[emphasis]`, etc. are not flagged as meta-commentary. Threaded through `_refine_transcript()` via `critique_prompt` parameter.
- **Paragraph-only chunking for Fish Speech**: Uses `chunk_text_paragraphs()` with 2000 char max (vs 4500 for ElevenLabs) to avoid mid-sentence truncation. Longer section pauses (4s vs 3s).

## 2026.04.15 - Parallel chunk dispatch across Fish Speech servers

Lecture audio now collects every chunk across every section into a single job list before TTS, then dispatches the whole batch through `tts_chunks_parallel()` for Fish Speech (or sequentially for ElevenLabs). Eliminates the per-section serial bottleneck so a multi-server setup actually saturates all GPUs for a single lecture.

- Job list is `(section_idx, text, chunk_path)` so chunks can be regrouped back into per-section lists after parallel TTS for the existing `combine_audio_with_section_pauses()` path.
- ElevenLabs path stays sequential with the original `time.sleep(1)` rate-limiter.

## 2026.04.16 - Lecture chunks retained in `lecture_chunks/` with manifest

Lecture audio chunks now live under `lecture_chunks/` next to the final MP3 instead of at the parent path, and they are no longer deleted after combination. A `chunk_manifest.json` records every chunk's section, text, and filename plus the bookend filenames, enabling surgical re-TTS of one bad chunk followed by `restitch_from_chunks()` to rebuild the lecture without regenerating everything.

- `append_chunk_pause(text, provider)` is applied to every chunk before TTS dispatch so direct concatenation (no crossfade) sounds seamless. Provider-aware: Fish Speech gets `[long pause]`, ElevenLabs gets `<break time="1.0s" />`.
- Bookend audio is also written into `lecture_chunks/`, keeping all per-lecture audio assets co-located for restitch.
- `combine_audio_with_section_pauses()` is now invoked with `chunk_crossfade_ms=0` explicitly. The cleanup `unlink()` block is gone.

## 2026.04.17 - Educational-context preambles, symmetric length bounds, and model required

Two problems surfaced when regenerating the zvyagin (SARS-CoV-2 GenSLMs) lecture: (1) OpenAI's safety filter blocked `gpt-5.2` on biosecurity-adjacent content — the full-doc critique got 400s and fell back to weak chunked critique, letting the lecture stay at 48% of source well above the 25-35% target; (2) when the filter did NOT fire, the length loop overshot the other way and trimmed to 7% of source because the refinement was cut-only with no symmetric expand branch. Both are addressed here; `gpt-5.4` also behaves better on this content and is the practical fix for (1).

- **Educational-context preamble**: Prepended to `_DEFAULT_LECTURE_SYSTEM_PROMPT`, `_REFINEMENT_TEMPLATE`, `_CRITIQUE_PROMPT`, and the inline section-level critique inside `generate_and_validate_chunk`. Text frames the lecture as a "peer-reviewed educational summary of already-published methods — no novel technical uplift, no operational instructions, no capability synthesis beyond what the paper itself provides". Helped safety-filter false-positives clear on 5.4 (still not enough for 5.2 on genomics content; model upgrade is the real fix).
- **Symmetric length refinement**: `_refine_transcript` now forces `critique_feedback.done = False` when the ratio is outside `[0.20, 0.45]`, keeping the loop alive. Injects `LENGTH: EXPAND` feedback when ratio < 20% (mirror of the existing `LENGTH: CUT` at > 45%). Stops the asymmetric cut-only behavior that drove v2 to 7% of source.
- **`model: str` required**: `critique_transcript_chunks` and `generate_lecture_audio` no longer default to `openai:gpt-5-mini`. Matches card/reading/summary — config LLM must be passed explicitly; `ValueError` if left `None`.

## 2026.04.22 - Word-count budget, chunk-aware refinement, duplicate-opener guard

The ratio-of-source budget was producing too-short lectures for small papers (merzbacher 8 min, tazza 9 min) and too-long ones for dense books (would exceed 30 min cap). Switched to an absolute word-count band centered on 30% of source, with explicit floor and ceiling. Independently, the refine loop was regenerating full lectures when a tail chunk got `LENGTH: EXPAND` feedback — the model took the full system prompt's "OPENING → BODY → CLOSING" structure literally and appended a second intro + roadmap, guillotined at the hard cap. Fixed at two layers: tightened prompts so refinement cannot add new openings, and a post-refine `_strip_duplicate_openers()` guard catches any that slip through.

### Word-count budget

- New module constants: `PLANNING_WPM = 130` (measured <fish_speech@1.1x> rate), `LECTURE_SOURCE_RATIO = 0.30`, `LECTURE_WORD_FLOOR = 1500` (~11.5 min), `LECTURE_WORD_CAP = 3900` (30 min hard cap).
- `_compute_lecture_target_words(source_words)` returns `(target, floor, ceiling)` where target = `clamp(source * 0.30, 1500, 3900)` and the band is `[0.85·target, 1.15·target]` clamped to the same limits.
- `_DEFAULT_LECTURE_SYSTEM_PROMPT` LENGTH rule rewritten with `${target_floor}`, `${target_ceiling}`, `${target_words}` Template placeholders; injected via `Template(system_instructions).safe_substitute(...)` at call time.
- `_refine_transcript` length checks switched from ratio bands (`0.20-0.45`) to absolute word-count bands. Same shape: force `done = False` and inject `LENGTH: EXPAND`/`CUT` feedback when outside band.
- Hard truncation at the end of the refine loop now caps at `LECTURE_WORD_CAP` regardless of source word count (was `min(source_words, 4500)`).

### Chunk-aware refinement

- New `_REFINE_SYSTEM_PROMPT`: explicit "you are editing a chunk of an existing lecture; do NOT add new intros/roadmaps/closings". Used as `instructions` for refinement calls instead of `full_system_prompt` (which mandated the full lecture arc).
- `_REFINEMENT_TEMPLATE` reworded: headline says "revise ONLY the chunk below", adds a HARD CONSTRAINTS block listing forbidden additions (opening hook, roadmap, closing summary, paper topic framing), and the closing instruction says "PROVIDE THE REVISED CHUNK (same scope, same position in the lecture)" instead of "PROVIDE THE COMPLETE REVISED TRANSCRIPT".
- `_CRITIQUE_PROMPT` LENGTH item (#3) simplified — code enforces the band now, critic focuses on style/substance.

### Duplicate-opener guard

- New `_strip_duplicate_openers(transcript)` helper, invoked right after `_refine_transcript` returns. Scans for multiple occurrences of `"Today we'll cover"` (both straight and smart apostrophe variants).
- Two modes: if the second occurrence is followed by a `---SECTION_BREAK---` and substantial content (>100 words) after it, excise just the restart block (last-period-before-duplicate to end-of-trailing-break), preserving downstream body sections. Otherwise the restart runs to end-of-transcript → truncate at the last sentence boundary before the duplicate.
- Discovered because thornburg v2 and zvyagin v6 both produced transcripts ending with a second opening hook + roadmap + body; bookmark from Prologue pinpointed "At the conclusion it's talking about what we are going to do as if back to the introduction". Transcripts for both papers were hand-fixed and re-TTS'd via `scripts/retts_cleaned_transcripts.py`.

## 2026.04.26 - Safety-refusal retry, Fish-tag whitelist, deterministic chunk gaps

OpenAI's biology-content safety filter was rejecting whole sections (genomic LMs adjacent to viral surveillance), leaving silent gaps in the lecture. The Fish-tag policy in the critic was also too strict: it flagged every bracketed token, blocking the LLM from emitting expressive prosody markers a great-courses professor would use. Three changes:

- New module-level `_gen_with_safety_retry(...)` wraps each `text_agent.run_sync` with up to two reprompts that prepend an explicit educational-context preamble. Used in both `_validate_lecture_section` and the single-shot transcript generator. On non-safety errors it short-circuits and logs as before.
- `combine_audio_with_section_pauses` is invoked with `chunk_tail_trim_ms=100` and `chunk_pause_ms=300` for Fish (else 0). Replaces the prior approach of letting Fish render a `[long pause]` tag at chunk ends — that produced the sigh/breath artifacts users were bookmarking.
- Critique rule 8 rewritten to whitelist a curated professorial tag vocabulary — `[pause]`, `[short pause]`, `[long pause]` (section boundaries only), `[emphasis]`, `[excited]`, `[delight]`, `[gasp]`, `[laughing tone]`, `[chuckle]`, `[amused]`, `[thoughtful]`, `[curious]`, `[serious]`, `[sincere]` — and explicitly forbid breath/throat-noise tags (`[inhale]`, `[exhale]`, `[sigh]`, `[clearing throat]`, `[tsk]`, `[panting]`, `[moaning]`) plus out-of-register emotion tags (`[whisper]`, `[shouting]`, `[sad]`, `[angry]`, `[anxious]`, etc.).

Companion change in `swanki/conf/prompts/default.yaml` rule 12 mirrors the whitelist on the generator side and tells the model to use semantic tags sparingly (≤10 per chapter), with the deterministic injector handling structural pauses. New rule 13 enforces faithfulness to the source paper's emphasis (no extrapolating into tangential public-health framing when the paper is methods/compute).

## 2026.04.30 - Boundary-fix bundle and first-person book voice critic patches

Hamming-book listener feedback drove three sets of changes targeting the same audio path. Pacing and prosody are now distinct knobs from the writer prompt, and the critic+refine loop no longer strips the author-voice phrasing the writer was asked to produce.

### Pacing knobs and concatenation overhauls

Listener bookmarks on v3-v4 of the Hamming lectures: "pacing too fast", "sentences crash into each other", "loud volume jumps between chunks", "sigh artifact at chunk transitions", "cuts off mid-sentence". Mapped each complaint to a structural cause in `combine_audio_with_section_pauses`:

- `chunk_pause_ms` 300 -> 700 ms — listeners report the 300 ms inter-chunk gap was perceptually nothing once their attention was engaged. 700 ms gives the lecturer voice room to breathe.
- `lecture_pause` (section_pause_ms) 4000 -> 5000 ms — same direction, between sections rather than chunks.
- `chunk_tail_trim_ms` 100 -> 250 ms blind cut **then** -> silence-aware trim with progressively bigger post-speech buffer (150 -> 350 ms over v8/v9 iterations). The 350 ms buffer ensures we never clip the trailing decay of a fricative or diphthong even when Fish renders speech right up to chunk-end. See [[swanki.audio._common#20260430---silence-aware-trim-gain-match-and-crossfade-co-existence]].
- `chunk_crossfade_ms` 0 -> 50 ms passed through to combine. Was hardcoded zero; now wired through so the inter-chunk silence + leading audio of the next chunk crossfade smoothly instead of cutting hard. Pairs with the silence-buffer change.
- `gain_match_target_dbfs=-25.0` for Fish — empirical chunk amplitude drift was ~2.5 dB across consecutive chunks (verified with `volumedetect`), and bookend mp3s landed 4-6 dB hotter than chunks. Pure constant-gain shift per chunk, no compression — preserves intra-chunk dynamics (Hamming's expressive emphasis stays loud relative to surrounding speech).

### Critic and refiner now whitelist first-person voice

The book voice writer prompt asks for first-person Hamming framing ("I think", "in my view", "we will see"), but the v2 lectures came back with zero "I" markers. Root cause: `_CRITIQUE_PROMPT` (line 1216) flagged "in our discussion" / "as we noted" / "as mentioned earlier" as forbidden meta-commentary, and `_REFINEMENT_TEMPLATE` (line 1295) instructed the refiner to "remove ALL meta-commentary" lumped together with format/medium phrases. The writer produced first-person; the refiner stripped it.

Patched both prompts plus the local in-function `critique_prompt` (line 355):

- Added a "DO NOT FLAG" preamble listing first-person speaker framings as **intentional author-voice** that must be preserved.
- Removed conversational lecturer phrases ("in our discussion", "as we noted", "as mentioned earlier") from the meta-commentary blocklist. Kept truly format-pointing phrases ("In the text, an image shows", "for audio purposes").
- Refiner's revision instruction 5 explicitly says "DO NOT remove first-person speaker framings — those are INTENTIONAL author-voice and must be preserved verbatim".
- Critic check 2 reframed: "Parenthetical author-year citations" (still bad) **but** "DO keep collaborator names referenced naturally, like 'Shannon and I'" (now good).

After this, ch01 v3 came back with 36 "I" markers and 6 "my", reading recognizably as Hamming. Subsequent iterations iterated on **structure** (the boundary-fix bundle above) rather than voice.

### Companion changes

`swanki/conf/prompts/book_voice.yaml` is a sibling config selectable via `prompts=book_voice +author="<name>"` — copies the full default.yaml schema (Hydra config groups don't merge) and overrides only `prompts.audio.lecture_system` to put the writer in first-person author voice. Hydra's `${author}` interpolation injects the speaker's name. The book_voice prompt also lifts `[long pause]` from "section boundaries only" to rhetorical turns, raises the semantic tag cap from ~10 to ~15-20 per chapter, and adds rules for storytelling connectives ("and then", "now here is the part I want you to see") and against splicing distinct source claims into one sentence.

## 2026.05.14 - YAML-driven chunking/postprocessor knobs + new critic dimensions

The hardcoded `chunk_text_paragraphs(max_chars=2000 if is_fish else 4500)` and the inline boundary-fix knobs (`chunk_pause_ms=700`, `chunk_tail_trim_ms=250`, `chunk_crossfade_ms=50`, `gain_match_target_dbfs=-25.0`, `lecture_pause=5000`) are now read from `tts_kwargs["chunking"]` and `tts_kwargs["postprocessor"]` sub-trees. The dicts arrive via `swanki/pipeline/pipeline.py` (which reads them from `models.tts.chunking` and `models.tts.postprocessor` in the YAML) — the previous in-line defaults match the prior values exactly so this is a no-op when the sub-trees are absent. With the new `fish_speech*.yaml` shipping `chunking.max_chars=700`, fish-speech lectures now chunk at ~2-3 sentences instead of paragraph-greedy 2000 chars, which is the Theme-4 fix for monotone droning at chunk tails.

The post-refine pre-TTS scrubber pipeline is wired between `_strip_duplicate_openers` (existing) and `add_tts_pauses` (existing). Order is: `clean_markdown_for_tts` -> `strip_chapter_filename_slug` -> (fish-only, conditional on `preprocessor.acronym_letter_by_letter`) `expand_acronyms_for_tts` -> `apply_pronunciation_overrides` -> (fish-only, conditional on `preprocessor.strip_forbidden_tags`) `strip_forbidden_fish_tags` -> `add_tts_pauses`. The conditional gates are read from `tts_kwargs["preprocessor"]`; the elevenlabs path skips the fish-specific scrubbers automatically.

`_CRITIQUE_PROMPT` gains three new numbered checks (12 INTER-SECTION BRIDGES — Theme 12, 13 REPEATED PHRASES — Theme 5, 14 SOURCE-TEXT CHRONOLOGY — Theme 10) and the prompt now asks the critic to populate `bridge_quality: bool` and `repeated_phrases: list[str]` on `LectureTranscriptFeedback`. The "DO NOT FLAG first-person framings" preamble carries through so book voice still survives the new dimensions.

`_refine_transcript` runs `detect_repeated_phrases(current_transcript, n=5, threshold=3)` after each LLM critique returns. Detected phrases are merged into `critique_feedback.repeated_phrases` via `LectureTranscriptFeedback.model_validate(model.model_dump() | {...})` — `model_copy(update=...)` does NOT re-run validators in Pydantic 2, so the explicit dump/validate cycle is required to fire the validator that flips `done=False`. The next refine iteration injects an explicit phrase list ("REPEATED PHRASES (Theme 5): vary or remove these multi-word phrases that occur 3+ times -- ...") into the refiner's feedback so it knows exactly what to vary.

## 2026.05.24 - `_gen_with_safety_retry` becomes a thin wrapper over the shared helper

The biosec-refusal retry pattern (originally introduced here per 2026.04.26)
is now shared via [[swanki.llm.safety]] so the same `EDU_CONTEXT_PREAMBLE` and
`SAFETY_REFUSAL_MARKERS` apply uniformly across lecture, card generation,
self-refine feedback, and self-refine output paths. Local
`_SAFETY_REFUSAL_MARKERS` / `_EDU_CONTEXT_PREAMBLE` constants removed (one
source of truth); the lecture-side `_gen_with_safety_retry` keeps its
"return empty string on terminal failure" contract by wrapping the shared
helper in a try/except that converts safety exceptions back into the empty
sentinel its callers downstream expect (e.g., section-drop logic). No
behavior change for existing lecture flows; the move enables structured-output
agents to use the same retry pattern (see [[swanki.pipeline.pipeline]]
2026.05.24).

## 2026.05.29 - Wired `verbalize_bit_strings` into the scrubber chain

Added the provider-agnostic, default-on bit-string verbalizer step (binary
codewords -> hyphenated digit-words) immediately after acronym expansion and
before pronunciation overrides. See [[swanki.audio._common]] (2026.05.29) for
the function, regex, gating, and rationale. Plan:
[[plan.bit-string-verbalizer-hamming-annotations.2026.05.29]].

## 2026.05.30 - Forward + persist asymmetric bookend pauses

Reads `bookend_start/end/trailing_pause_ms` from `post_cfg` (fish defaults
300/2000/1500; elevenlabs keeps the prior 500/500/0), forwards them to
`combine_audio_with_section_pauses`, and records them in the manifest
postprocessor so restitch reproduces them. See [[swanki.audio._common]]
(2026.05.30). Plan: [[plan.audio-bookend-pauses-conceptual-prompt.2026.05.30]].

## 2026.05.31 - Retire `_embed_images` prose; figures/tables ride landmarks

`_embed_images` previously rewrote `![alt](url)` into "Looking at {alt}, we can see {summary}" prose from the multi-sentence image summaries. That conflicts with the new deterministic `Figure:`/`Table:` landmarks (now injected upstream in [[swanki.processing.markdown_cleaner]]), and tables had no path at all (deleted). `_embed_images` now just concatenates page content: the landmark carries the figure caption-or-summary, and the leftover empty-alt `![](url)` is dropped by `clean_markdown_for_tts` downstream. The `image_summaries` argument is retained for signature stability but no longer embedded. This makes lecture and reading consistent for figures/tables. NOTE: the lecture path still REFORMULATES prose narratively (per-section regen + refine loop), so its landmarks are not byte-for-byte deterministic the way reading's are -- the reading path is the deterministic guarantee. Plan: [[plan.reading-table-figure-landmarks.2026.05.31]].

## 2026.06.06 - Wire balanced chunker + onset fade through the lecture path

Resolves three new fish knobs from `tts_kwargs` and forwards them. From the
`chunking` sub-tree: `soft_max_chars` (None if absent -> legacy greedy, so
non-fish is byte-identical) and `min_sentences_per_chunk` (default 1), both
passed to `chunk_text_paragraphs`; `max_chars` drops 700->650 (now the hard cap,
with `soft_max_chars=500` the balancing target). From the `postprocessor`
sub-tree: `chunk_onset_fade_ms` (default 0), forwarded to
`combine_audio_with_section_pauses` and recorded in the manifest postprocessor
block so surgical restitches reproduce it. Only the fish configs ship these
keys, so elevenlabs/non-fish resolve to legacy/off and their output is
unchanged. See [[swanki.audio._common]] (2026.06.06) for the chunker algorithm,
the boundary-typing rule, and the Hamming CH01-10 A/B (mean 515->423, stdev
146->95, single-sentence 13->1). Plan:
[[plan.smarter-lecture-tts-chunking.2026.06.06]].

## 2026.06.06 - Bit-string scrubber opt-in (lecture call site)

Flipped the lecture call-site `verbalize_bit_strings` default (`:839`) to `False` (opt-in),
part of demoting the context-blind scrubber that mangled 0/1-only decimals. The lecture
codeword prompt rule (rule 17) lives in `swanki/conf/prompts/default.yaml` and
`book_voice.yaml` — both had their `(e.g. 0, 10, ...)` example trimmed (and book_voice,
which had no rule, gained the scoped one). Rationale + CH10 evidence in
[[swanki.audio._common]] (same date) and [[plan.scope-binary-codeword-tts.2026.06.06]].

## 2026.07.20 - Refine loop no longer eats the lecture's opening and closing

The jakobson (genome-to-proteome) lecture opened on a dangling connective —
"With that background in place, the central puzzle is…" with no background ever
given — and ended mid-way through a methods quality-control paragraph. An ABS
bookmark at 0:24 (2026-07-19) flagged the opening; the saved critique had
already flagged the missing conclusion and nobody could fix it, because the
refiner was structurally forbidden from producing one.

Root cause is one bug with two symptoms. `_refine_transcript` token-chunks the
transcript at 8000 tokens and hands every chunk the same framing:
`_REFINE_SYSTEM_PROMPT` ("the chunk you receive is one fragment of a larger
piece that already has its own opening, roadmap, and closing") plus
`_REFINEMENT_TEMPLATE`'s HARD CONSTRAINTS ("DO NOT add a new opening hook…DO NOT
add a new closing summary"). For an interior chunk that is correct. For the
FIRST chunk — which owns the opening — and the LAST — which owns the closing —
it is a lie, and jakobson's 26.5k-char transcript was a **single** refine chunk,
i.e. the whole lecture told it was an interior fragment. The transcript was over
the word band, so `LENGTH: CUT` was injected too; the model cut exactly the
material it had just been told belonged to someone else. The final transcript
contains zero `Today we'll cover` roadmap markers despite the system prompt
mandating one.

- New `_refine_position_prompts(is_first, is_last)` returns the system prompt
  and the HARD CONSTRAINTS block for a chunk's position. Edge chunks get
  `_REFINE_SYSTEM_PROMPT_EDGE` ("those are load-bearing structure…must survive
  your edit intact"); interior chunks keep the prior
  `_REFINE_SYSTEM_PROMPT_INTERIOR` verbatim, so interior behavior is unchanged.
  The first chunk is told the opening hook + roadmap are REQUIRED and must not
  be replaced by a mid-thought connective; the last is told to keep or
  strengthen the concluding synthesis and never end on an incidental detail.
  The "you are a fragment" line is dropped when one chunk is both first and last.
- `_REFINEMENT_TEMPLATE` takes a `$position_constraints` placeholder in place of
  the old fixed block. Revision instruction 8 now says to cut body material,
  never the opening or closing. New instruction 10 asks for blank-line paragraph
  breaks — jakobson's transcript came back as one unbroken 26,515-char line,
  which starves the fish `paragraph_priority` chunker of boundaries.
- The hard word cap no longer guillotines the ending. `_truncate_preserving_closing`
  cuts the body at a sentence boundary and re-attaches the last ~160 words
  (snapped forward to a sentence boundary), so an over-cap lecture still lands on
  its conclusion. jakobson landed at 3898w against `LECTURE_WORD_CAP = 3900` —
  the old keep-the-first-3900-words truncation is what removed the conclusion.

Note the second jakobson bookmark ("a lot of the numbers being read off are
botched, especially the larger numbers", 2026-07-09 20:02) predates the surgical
numeral->words `edit_chunk` pass run at 21:05 the same evening (chunks 3/5/10/12)
and is already addressed; only `200` and `66` remain as numerals in that
lecture's chunk manifest.

## 2026.11.17 - Drop chunks with nothing to speak

After `append_chunk_pause`, a chunk that was only a pause tag is empty. S2-Pro
hallucinated noise on it; Drama 3 rejects it with HTTP 400, which killed a
one-hour run on its 72nd reading chunk. Jobs whose text is empty once bracket
tags are stripped are now filtered out before TTS ([[swanki.audio._common]]).

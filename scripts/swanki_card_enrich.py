"""
scripts/swanki_card_enrich.py
[[scripts.swanki_card_enrich]]
https://github.com/Mjvolk3/Swanki/tree/main/scripts/swanki_card_enrich.py

Post-hoc enrichment of delivered cards in the live headless Anki collection:

1. **Inline styling** on every note -- one or two key phrases of the answer in
   ``<strong>`` (skipped when the answer is already bold) and ``<em>`` per the
   source's nomenclature (italic gene names and alleles, roman proteins,
   italic species names). Text is verified byte-identical modulo emphasis
   tags before anything is written.
2. **Concept diagrams** on notes with no existing image: an LLM classifies
   whether the answer is a network / pathway / dependency chain, and if so
   emits a typed graph that ``swanki.diagrams.mermaid`` renders in the fixed
   visual grammar (with legend) and appends to the Back.

Writes go through ``updateNoteFields`` (whole-field, Feedback preserved) and
``storeMediaFile`` -- the surgical-edit contract from
[[swanki.audio.card_replace]] -- followed by exactly one AnkiWeb ``sync``.
A per-note ledger (original fields, new fields, mermaid source, decision)
lands under ``<ledger-dir>/<deck>/`` so a run is resumable and ``--revert``
restores the originals.

    conda activate swanki
    python scripts/swanki_card_enrich.py --deck-prefix AAA::feldmann --dry-run --limit 8
    python scripts/swanki_card_enrich.py --deck-prefix AAA::feldmann
    python scripts/swanki_card_enrich.py --deck-prefix AAA::feldmann --revert
"""

import argparse
import asyncio
import base64
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from swanki.delivery.targets.anki import ankiconnect_call, default_ankiconnect_url
from swanki.diagrams.concept_graph import CardDiagramDecision
from swanki.diagrams.mermaid import render_concept_graph, strip_sound_tags
from swanki.llm.agents import card_styling_agent, concept_diagram_agent
from swanki.models.styling import StyledCardText, normalize_style_tags, verify_styled
from swanki.pipeline.concept_diagrams import SELECTIVITY, SYSTEM_PROMPT

DEFAULT_MODEL = "openai-responses:gpt-6.2-sol"  # conf/models/*.yaml llm block
SWANKI_DATA = Path("/scratch/projects/torchcell-scratch/Swanki_Data")
TAG_DIAGRAM = "concept-diagram"
TAG_STYLED = "styled"

_IMG_RE = re.compile(r"\n?<img [^>]*>")
_UUID_RE = re.compile(
    r"_([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})_"
)


@dataclass(frozen=True)
class BookProfile:
    """Per-book source description and typographic / diagram conventions."""

    key: str
    source: str
    italics: str
    diagram_focus: str


PROFILES: dict[str, BookProfile] = {
    "feldmannYeastMolecularCell2012": BookProfile(
        key="feldmannYeastMolecularCell2012",
        source="Feldmann, *Yeast: Molecular and Cell Biology* (2012)",
        italics="""\
- Yeast gene names and loci in italic uppercase: <em>GAL4</em>, <em>HIS3</em>,
  <em>MAT</em><em>a</em>, <em>HML</em>; mutant alleles italic lowercase:
  <em>gal4</em>, <em>rad52-1</em>; fusions like <em>GAL1-lacZ</em>.
- Protein names stay roman (Gal4, Gal4p, Rad52, Pol II) -- never italicise.
- Species and genus names italic: <em>Saccharomyces cerevisiae</em>,
  <em>S. cerevisiae</em>, <em>E. coli</em>; also <em>in vivo</em>, <em>in vitro</em>,
  <em>cis</em>, <em>trans</em>, <em>de novo</em>.
- Do not italicise ordinary English for emphasis; do not italicise acronyms
  (ORF, snRNP, tRNA), chemical names, or protein complexes.""",
        diagram_focus="""\
- Typical graphs: transcription-factor networks, chromatin / replication /
  repair machineries, signalling cascades, life-cycle transitions. Choose
  node kinds carefully: gene vs tf vs protein vs complex vs metabolite vs
  process vs stimulus.""",
    ),
    "alcamoSchaumsOutlineMicrobiology2010": BookProfile(
        key="alcamoSchaumsOutlineMicrobiology2010",
        source="Alcamo, *Schaum's Outline of Microbiology* (2010)",
        italics="""\
- Genus and species names italic, at every mention including abbreviations:
  <em>Escherichia coli</em>, <em>E. coli</em>, <em>Staphylococcus aureus</em>,
  <em>Bacillus</em>, <em>Streptococcus</em>; a genus used alone is still italic.
- Taxa above genus stay roman (Enterobacteriaceae, Firmicutes, Bacteria,
  Archaea); informal plurals and adjectives stay roman (staphylococci,
  streptococcal, bacilli as a shape, coliforms).
- Bacterial gene names italic lowercase with a capital fourth letter:
  <em>lacZ</em>, <em>recA</em>, <em>trp</em> operon; proteins roman (LacZ, RecA).
- Latin phrases italic: <em>in vivo</em>, <em>in vitro</em>, <em>in situ</em>,
  <em>de novo</em>. Chemical names, antibiotics, stains, media (MacConkey,
  Gram), and acronyms (ATP, DNA, pH) stay roman.""",
        diagram_focus="""\
- Typical graphs: metabolic pathways (glycolysis, fermentation branches,
  respiration), growth-phase sequences, classification hierarchies,
  structure -> function chains (cell wall layers, flagellar parts), and
  cause -> effect of culture conditions. Substrates, products, cofactors
  (ATP, NAD+) are metabolite nodes; named catalysts are edge labels on
  converts edges; organisms and cell structures are complex nodes.""",
    ),
    "kuchelSchaumOutlineBiochemistry2011": BookProfile(
        key="kuchelSchaumOutlineBiochemistry2011",
        source="Kuchel et al., *Schaum's Outline of Biochemistry* (2011)",
        italics="""\
- Biochemical nomenclature, not emphasis: italic locants and stereodescriptors
  as prefixes -- <em>N</em>-acetyl, <em>O</em>-linked, <em>S</em>-adenosyl,
  <em>cis</em>/<em>trans</em>, <em>R</em>/<em>S</em>, <em>sec</em>-, <em>tert</em>-,
  <em>p</em>-nitrophenol, <em>sn</em>-glycerol; configurational <em>D</em>- and
  <em>L</em>- prefixes (the book sets them as small capitals; italic is the
  nearest match here). Only the prefix letter is italic, never the rest of the
  compound name.
- Kinetic and thermodynamic symbols (Km, Vmax, kcat, Kd, ΔG, pKa) are set in
  LaTeX on these cards; leave them exactly as written and never italicise a
  bare plain-text K, V, k, or G.
- Species italic: <em>E. coli</em>, <em>Saccharomyces cerevisiae</em>; Latin
  phrases italic: <em>in vivo</em>, <em>in vitro</em>.
- Enzyme names, amino acids and their three-letter codes, sugars, nucleotides,
  cofactors (NAD+, FAD, CoA), Greek letters (α-helix, β-sheet), and acronyms
  stay roman.""",
        diagram_focus="""\
- Typical graphs: enzyme-catalysed conversions (substrate -> product with the
  enzyme in the edge label, or as a protein node when it is regulated),
  allosteric activation / feedback inhibition, pathway branch points,
  protein folding / structural hierarchy (primary -> secondary -> tertiary ->
  quaternary), buffer and equilibrium relationships, titration / binding
  sequences. Cofactors and coenzymes are metabolite nodes; a quantitative
  relationship from the answer (a K_m, a ΔG, a Henderson-Hasselbalch form)
  goes in a node's `math` field rather than a label.""",
    ),
}


def _profile_for(deck_prefix: str) -> BookProfile:
    key = deck_prefix.split("::")[-1].split("_CH")[0]
    assert key in PROFILES, f"no book profile for {key!r}; add one to PROFILES"
    return PROFILES[key]


_ACTIVE: BookProfile | None = None


def _active() -> BookProfile:
    assert _ACTIVE is not None, "_resolve() must run before any LLM call"
    return _ACTIVE


def _resolve(args: argparse.Namespace) -> tuple[BookProfile, Path]:
    """Pick the book profile from the deck prefix; default ledger beside its data."""
    global _ACTIVE
    _ACTIVE = _profile_for(args.deck_prefix)
    ledger = (
        Path(args.ledger_dir)
        if args.ledger_dir
        else SWANKI_DATA / _ACTIVE.key / "card_enrichment"
    )
    return _ACTIVE, ledger


def style_system(p: BookProfile) -> str:
    """Styling instructions for one book."""
    return f"""\
You add inline emphasis to flashcards from {p.source}. Return the SAME text
with only <strong> and <em> tags added.

Hard rules:
- Do not add, remove, reorder, or respell a single character of the text,
  including the leading "@citation: " prefix, LaTeX (\\( ... \\)), punctuation,
  and existing tags. Only insert <strong>...</strong> and <em>...</em>.
- Never put a tag inside LaTeX or across a LaTeX boundary.

Bold (answer only, 1-2 phrases): the phrase(s) a reader must retain to have the
answer -- the mechanism, the named component, the decisive condition. Prefer a
short noun phrase (2-6 words) over a whole clause. If the input already has
<strong>, or the instructions say bolding is disabled, add no bold at all.

Italic (question and answer) is NOMENCLATURE ONLY, never emphasis. Italicise
exactly the categories below and nothing else; if a sentence contains none of
them, return it unchanged. Never italicise ordinary English words, phrases, or
whole clauses, however important they are -- importance is what bold is for.
{p.italics}
- If a term is already inside <em>, leave it.
"""


def diagram_system(p: BookProfile) -> str:
    """Diagram classification + graph instructions for one book.

    Shares the pipeline stage's prompt ([[swanki.pipeline.concept_diagrams]])
    so post-hoc and in-pipeline diagrams speak the same v2 grammar.
    """
    return SYSTEM_PROMPT.format(
        source=p.source,
        selectivity=SELECTIVITY["balanced"],
        focus=f"\nDomain guidance:\n{p.diagram_focus}\n",
    )


@dataclass
class NoteRecord:
    """Ledger entry for one note."""

    note_id: int
    deck: str
    uuid: str
    original: dict[str, str]
    new: dict[str, str] = field(default_factory=dict)
    styled: bool = False
    bold_phrases: list[str] = field(default_factory=list)
    style_error: str | None = None
    had_image: bool = False
    diagram_applicable: bool | None = None
    diagram_reason: str | None = None
    diagram_error: str | None = None
    graph: dict[str, Any] | None = None
    mermaid: str | None = None
    png: str | None = None
    media_name: str | None = None
    applied: bool = False
    usage: dict[str, int] = field(default_factory=dict)


def media_name_for(uuid: str) -> str:
    """Collection-media filename for a card's concept diagram.

    Anki silently truncates media filenames to 120 characters on store. The
    first naming scheme (``<content_key>_<uuid>_concept.png``) ran to 125+ for
    most chapters, so the stored file and the ``<img src>`` disagreed and the
    card showed a broken image. The uuid alone is globally unique.
    """
    return f"concept_{uuid}.png"


def _ledger_path(ledger_dir: Path, deck: str, note_id: int) -> Path:
    return ledger_dir / deck.replace("::", "__") / f"{note_id}.json"


def _split_field(value: str) -> tuple[str, str | None, list[str]]:
    """Field -> (prose body, img tag or None, sound tags)."""
    body, sounds = strip_sound_tags(value)
    imgs = _IMG_RE.findall(body)
    assert len(imgs) <= 1, f"more than one <img> in field: {imgs}"
    img = imgs[0].strip() if imgs else None
    body = _IMG_RE.sub("", body).strip()
    return body, img, sounds


def _join_field(body: str, img: str | None, sounds: list[str]) -> str:
    out = body
    if img:
        out += "\n" + img
    if sounds:
        out += "\n\n" + "\n".join(sounds)
    return out


def _uuid_of(note: dict[str, Any]) -> str:
    front = note["fields"]["Front"]["value"]
    m = _UUID_RE.search(front)
    return m.group(1) if m else str(note["noteId"])


_EM_RE = re.compile(r"<em>(.*?)</em>", re.DOTALL)
MAX_ITALIC_WORDS = 3  # binomials and Latin phrases are 1-3 words; prose is longer


def _long_italics(html: str) -> set[str]:
    """Italic spans too long to be nomenclature -- the emphasis-abuse signature."""
    return {
        m.strip() for m in _EM_RE.findall(html) if len(m.split()) > MAX_ITALIC_WORDS
    }


def _accumulate(rec: NoteRecord, usage: Any) -> None:
    rec.usage["input_tokens"] = rec.usage.get("input_tokens", 0) + usage.input_tokens
    rec.usage["output_tokens"] = rec.usage.get("output_tokens", 0) + usage.output_tokens


async def _style(
    rec: NoteRecord, front_body: str, back_body: str, model: str
) -> tuple[str, str]:
    allow_bold = "<strong>" not in back_body
    prompt = (
        f"Bolding: {'enabled' if allow_bold else 'DISABLED (already bold)'}.\n\n"
        f"QUESTION:\n{front_body}\n\nANSWER:\n{back_body}"
    )
    history = None
    for attempt in range(3):
        result = await card_styling_agent.run(
            prompt,
            model=model,
            instructions=style_system(_active()),
            message_history=history,
        )
        _accumulate(rec, result.usage())
        out: StyledCardText = result.output
        front = normalize_style_tags(out.front_html)
        back = normalize_style_tags(out.back_html)
        try:
            verify_styled(front_body, front)
            verify_styled(back_body, back)
        except ValueError as exc:
            rec.style_error = str(exc)
            history = result.all_messages()
            prompt = f"Rejected: {exc}\nReturn the exact original text with tags only."
            continue
        if (
            not allow_bold
            and "<strong>" in back.replace(back_body, "")
            and back.count("<strong>") > back_body.count("<strong>")
        ):
            rec.style_error = "added bold to an already-bold answer"
            history = result.all_messages()
            prompt = "Rejected: bolding is disabled for this card. Italics only."
            continue
        if "<strong>" in front:
            rec.style_error = "bolded the question"
            history = result.all_messages()
            prompt = "Rejected: never bold the question. Italics only on the question."
            continue
        long_em = _long_italics(front + back) - _long_italics(front_body + back_body)
        if long_em:
            rec.style_error = f"italicised prose for emphasis: {sorted(long_em)}"
            history = result.all_messages()
            prompt = (
                f"Rejected: {sorted(long_em)} are ordinary prose, not nomenclature. "
                "Italics are for species, gene, and Latin terms only. Remove them."
            )
            continue
        rec.style_error = None
        rec.styled = (front, back) != (front_body, back_body)
        rec.bold_phrases = out.bold_phrases
        return front, back
    return front_body, back_body


async def _diagram(
    rec: NoteRecord, front_body: str, back_body: str, model: str, png_dir: Path
) -> None:
    prompt = f"QUESTION:\n{front_body}\n\nANSWER:\n{back_body}"
    result = await concept_diagram_agent.run(
        prompt, model=model, instructions=diagram_system(_active())
    )
    _accumulate(rec, result.usage())
    decision: CardDiagramDecision = result.output
    rec.diagram_applicable = decision.applicable
    rec.diagram_reason = decision.reason
    if not decision.applicable or decision.graph is None:
        return
    rec.media_name = media_name_for(rec.uuid)
    png = png_dir / rec.media_name
    rec.graph = decision.graph.model_dump()
    rec.mermaid = await asyncio.to_thread(render_concept_graph, decision.graph, png)
    rec.png = str(png)


async def _process_note(
    note: dict[str, Any],
    deck: str,
    *,
    model: str,
    ledger_dir: Path,
    diagrams: bool,
    sem: asyncio.Semaphore,
) -> NoteRecord:
    fields = {k: v["value"] for k, v in note["fields"].items()}
    rec = NoteRecord(
        note_id=note["noteId"], deck=deck, uuid=_uuid_of(note), original=fields
    )
    front_body, front_img, front_sounds = _split_field(fields["Front"])
    back_body, back_img, back_sounds = _split_field(fields["Back"])
    rec.had_image = bool(front_img or back_img)

    async with sem:
        new_front, new_back = await _style(rec, front_body, back_body, model)
        if diagrams and not rec.had_image:
            try:
                await _diagram(rec, front_body, back_body, model, ledger_dir / "png")
            except Exception as exc:  # noqa: BLE001 -- one bad card must not sink the run
                rec.diagram_error = f"{type(exc).__name__}: {exc}"

    if rec.media_name:
        back_img = f'<img src="{rec.media_name}" style="max-width:100%">'
    rec.new = {
        "Front": _join_field(new_front, front_img, front_sounds),
        "Back": _join_field(new_back, back_img, back_sounds),
        "Feedback": fields["Feedback"],
    }
    return rec


def _apply(rec: NoteRecord, url: str) -> None:
    if rec.new == rec.original:
        return
    if rec.png:
        ankiconnect_call(
            url,
            "storeMediaFile",
            {
                "filename": rec.media_name,
                "data": base64.b64encode(Path(rec.png).read_bytes()).decode("ascii"),
            },
        )
    ankiconnect_call(
        url, "updateNoteFields", {"note": {"id": rec.note_id, "fields": rec.new}}
    )
    tags = [TAG_STYLED] + ([TAG_DIAGRAM] if rec.png else [])
    ankiconnect_call(url, "addTags", {"notes": [rec.note_id], "tags": " ".join(tags)})
    rec.applied = True


def _save(rec: NoteRecord, ledger_dir: Path) -> None:
    path = _ledger_path(ledger_dir, rec.deck, rec.note_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(asdict(rec), f, indent=2, ensure_ascii=False)


def _fetch(url: str, deck_prefix: str) -> dict[str, list[dict[str, Any]]]:
    decks = sorted(
        d for d in ankiconnect_call(url, "deckNames") if d.startswith(deck_prefix)
    )
    assert decks, f"no decks start with {deck_prefix!r}"
    out = {}
    for d in decks:
        nids = ankiconnect_call(url, "findNotes", {"query": f'deck:"{d}"'})
        notes = ankiconnect_call(url, "notesInfo", {"notes": nids})
        for n in notes:
            assert set(n["fields"]) == {"Front", "Back", "Feedback"}, (
                f"unexpected model {n['modelName']} on note {n['noteId']}"
            )
        out[d] = notes
    return out


async def _run(args: argparse.Namespace) -> None:
    url = default_ankiconnect_url()
    _profile, ledger_dir = _resolve(args)
    by_deck = _fetch(url, args.deck_prefix)
    sem = asyncio.Semaphore(args.concurrency)

    todo: list[tuple[dict[str, Any], str]] = []
    skipped = 0
    for deck, notes in by_deck.items():
        for n in notes:
            prior = _ledger_path(ledger_dir, deck, n["noteId"])
            if (
                prior.exists()
                and not args.force
                and json.loads(prior.read_text())["applied"]
            ):
                skipped += 1
                continue
            todo.append((n, deck))
    if args.limit:
        todo = todo[: args.limit]
    print(
        f"{sum(len(v) for v in by_deck.values())} notes, {skipped} already applied, "
        f"{len(todo)} to process, dry_run={args.dry_run}"
    )

    recs = await asyncio.gather(
        *(
            _process_note(
                n,
                deck,
                model=args.model,
                ledger_dir=ledger_dir,
                diagrams=not args.no_diagrams,
                sem=sem,
            )
            for n, deck in todo
        )
    )

    n_styled = n_diag = n_err = 0
    tok_in = tok_out = 0
    for rec in recs:
        tok_in += rec.usage.get("input_tokens", 0)
        tok_out += rec.usage.get("output_tokens", 0)
        n_styled += rec.styled
        n_diag += rec.png is not None
        n_err += bool(rec.style_error or rec.diagram_error)
        if not args.dry_run:
            _apply(rec, url)
        _save(rec, ledger_dir)
    if not args.dry_run and recs:
        ankiconnect_call(url, "sync")
    print(
        f"styled={n_styled} diagrams={n_diag} errors={n_err} "
        f"tokens_in={tok_in} tokens_out={tok_out} synced={not args.dry_run and bool(recs)}"
    )
    for rec in recs:
        if rec.style_error or rec.diagram_error:
            print(
                f"  note {rec.note_id}: style={rec.style_error} diagram={rec.diagram_error}"
            )


_MATH_SMELL = re.compile(r"[_^\\$<>=⁻⁺]|\b[A-Z]\b|[α-ωΔ]")


def _needs_math_pass(rec: dict[str, Any]) -> bool:
    """Diagram whose labels carry symbols, or whose card has LaTeX it ignored."""
    g = rec.get("graph")
    if not rec.get("png") or not g:
        return False
    labels = [n["label"] for n in g["nodes"]] + [
        e.get("label") or "" for e in g["edges"]
    ]
    if any(_MATH_SMELL.search(lb) for lb in labels):
        return True
    has_math = any(n.get("math") for n in g["nodes"]) or any(
        e.get("math") for e in g["edges"]
    )
    return "\\(" in rec["original"]["Back"] and not has_math


async def _remath(
    rec: dict[str, Any], *, model: str, sem: asyncio.Semaphore, dry_run: bool
) -> bool:
    """Re-emit one graph with symbols moved into `math`; re-render in place."""
    front_body, _, _ = _split_field(rec["original"]["Front"])
    back_body, _, _ = _split_field(rec["original"]["Back"])
    prompt = (
        f"QUESTION:\n{front_body}\n\nANSWER:\n{back_body}\n\n"
        f"PREVIOUS GRAPH (JSON):\n{json.dumps(rec['graph'], ensure_ascii=False)}\n\n"
        "Re-emit this graph. Keep its nodes, edges, kinds and topology unless "
        "something is wrong. Move every symbol, variable, constant, subscript, "
        "superscript, Greek letter, equation or inequality out of `label` into "
        "the node's or edge's `math` field as LaTeX; labels must be words only. "
        "Where the answer states an equation or constant the previous graph "
        "omitted, attach it as `math` to the node or edge it belongs to."
    )
    async with sem:
        result = await concept_diagram_agent.run(
            prompt, model=model, instructions=diagram_system(_active())
        )
    decision: CardDiagramDecision = result.output
    usage = rec.setdefault("usage", {})
    usage["input_tokens"] = usage.get("input_tokens", 0) + result.usage().input_tokens
    usage["output_tokens"] = (
        usage.get("output_tokens", 0) + result.usage().output_tokens
    )
    if not decision.applicable or decision.graph is None:
        return False
    png = Path(rec["png"])
    if dry_run:
        png = png.with_name(png.stem + "_mathpass.png")
    rec["mermaid"] = await asyncio.to_thread(render_concept_graph, decision.graph, png)
    rec["graph"] = decision.graph.model_dump()
    rec["math_pass"] = True
    return True


def _rename_media(args: argparse.Namespace) -> None:
    """Repair: move every diagram to the short media name and fix the notes.

    Re-stores the PNG under ``media_name_for(uuid)``, rewrites the live Back
    field's ``<img src>`` (all three fields sent, Feedback read back live),
    deletes the old (possibly truncated) media entry, updates the ledger, and
    syncs once.
    """
    url = default_ankiconnect_url()
    _profile, ledger_dir = _resolve(args)
    existing = set(
        ankiconnect_call(url, "getMediaFilesNames", {"pattern": "*concept*.png"})
    )
    fixed = 0
    for p in sorted(ledger_dir.glob("*/*.json")):
        if not p.parent.name.replace("__", "::").startswith(args.deck_prefix):
            continue
        rec = json.loads(p.read_text())
        if not rec.get("png") or not rec.get("applied"):
            continue
        old_name = rec["media_name"]
        new_name = media_name_for(rec["uuid"])
        if old_name == new_name:
            continue
        old_png = Path(rec["png"])
        new_png = old_png.with_name(new_name)
        if old_png.exists():
            old_png.rename(new_png)
        assert new_png.exists(), f"png missing: {new_png}"
        info = ankiconnect_call(url, "notesInfo", {"notes": [rec["note_id"]]})
        assert len(info) == 1, f"notesInfo returned {len(info)} for {rec['note_id']}"
        fields = {k: v["value"] for k, v in info[0]["fields"].items()}
        assert old_name in fields["Back"], f"note {rec['note_id']} lacks {old_name}"
        fields["Back"] = fields["Back"].replace(old_name, new_name)
        fixed += 1
        if args.dry_run:
            continue
        ankiconnect_call(
            url,
            "storeMediaFile",
            {
                "filename": new_name,
                "data": base64.b64encode(new_png.read_bytes()).decode("ascii"),
            },
        )
        ankiconnect_call(
            url, "updateNoteFields", {"note": {"id": rec["note_id"], "fields": fields}}
        )
        for stale in (old_name, old_name[:120]):
            if stale in existing:
                ankiconnect_call(url, "deleteMediaFile", {"filename": stale})
        rec["media_name"] = new_name
        rec["png"] = str(new_png)
        rec["new"]["Back"] = rec["new"]["Back"].replace(old_name, new_name)
        p.write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    if not args.dry_run and fixed:
        ankiconnect_call(url, "sync")
    print(f"renamed={fixed} synced={not args.dry_run and bool(fixed)}")


def _rerender(args: argparse.Namespace) -> None:
    """Re-render every stored graph with the current emitter; push what changed.

    No LLM involved: this picks up emitter improvements (KaTeX safety net,
    Greek/comparison sanitising) across diagrams already on the server.
    """
    from swanki.diagrams.concept_graph import ConceptGraph

    url = default_ankiconnect_url()
    _profile, ledger_dir = _resolve(args)
    paths = [
        p
        for p in sorted(ledger_dir.glob("*/*.json"))
        if p.parent.name.replace("__", "::").startswith(args.deck_prefix)
    ]
    if args.limit:
        paths = paths[: args.limit]
    changed = 0
    for p in paths:
        rec = json.loads(p.read_text())
        if not rec.get("png") or not rec.get("graph"):
            continue
        graph = ConceptGraph.model_validate(rec["graph"])
        png = Path(rec["png"])
        if args.dry_run:
            png = png.with_name(png.stem + "_rerender.png")
        try:
            mermaid = render_concept_graph(graph, png)
        except RuntimeError as exc:  # one unrenderable graph must not sink the run
            print(f"  RENDER FAILED {p.name}: {str(exc).splitlines()[0]}")
            continue
        if mermaid == rec["mermaid"] and not args.force:
            continue
        changed += 1
        if args.dry_run:
            print(f"  changed: {png}")
            continue
        rec["mermaid"] = mermaid
        ankiconnect_call(
            url,
            "storeMediaFile",
            {
                "filename": rec["media_name"],
                "data": base64.b64encode(png.read_bytes()).decode("ascii"),
            },
        )
        p.write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    if not args.dry_run and changed:
        ankiconnect_call(url, "sync")
    print(
        f"{len(paths)} ledger entries, re-rendered={changed} "
        f"synced={not args.dry_run and bool(changed)}"
    )


async def _math_pass(args: argparse.Namespace) -> None:
    """Second pass over rendered diagrams: force LaTeX for every symbol."""
    url = default_ankiconnect_url()
    _profile, ledger_dir = _resolve(args)
    paths = [
        p
        for p in sorted(ledger_dir.glob("*/*.json"))
        if p.parent.name.replace("__", "::").startswith(args.deck_prefix)
    ]
    todo = [
        (p, rec)
        for p in paths
        if _needs_math_pass(rec := json.loads(p.read_text()))
        and not (rec.get("math_pass") and not args.force)
    ]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(paths)} ledger entries, {len(todo)} diagrams need the math pass")
    sem = asyncio.Semaphore(args.concurrency)
    changed = await asyncio.gather(
        *(
            _remath(rec, model=args.model, sem=sem, dry_run=args.dry_run)
            for _p, rec in todo
        )
    )
    n = 0
    for (p, rec), did in zip(todo, changed):
        if not did:
            continue
        n += 1
        if not args.dry_run:
            ankiconnect_call(
                url,
                "storeMediaFile",
                {
                    "filename": rec["media_name"],
                    "data": base64.b64encode(Path(rec["png"]).read_bytes()).decode(
                        "ascii"
                    ),
                },
            )
            p.write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    if not args.dry_run and n:
        ankiconnect_call(url, "sync")
    print(f"re-rendered={n} synced={not args.dry_run and bool(n)}")


def _revert(args: argparse.Namespace) -> None:
    url = default_ankiconnect_url()
    _profile, ledger_dir = _resolve(args)
    n = 0
    for path in sorted(ledger_dir.glob("*/*.json")):
        rec = json.loads(path.read_text())
        if not rec["applied"] or not rec["deck"].startswith(args.deck_prefix):
            continue
        ankiconnect_call(
            url,
            "updateNoteFields",
            {"note": {"id": rec["note_id"], "fields": rec["original"]}},
        )
        ankiconnect_call(
            url,
            "removeTags",
            {"notes": [rec["note_id"]], "tags": f"{TAG_STYLED} {TAG_DIAGRAM}"},
        )
        rec["applied"] = False
        path.write_text(json.dumps(rec, indent=2, ensure_ascii=False))
        n += 1
    if n:
        ankiconnect_call(url, "sync")
    print(f"reverted {n} notes, synced={bool(n)}")


def main() -> None:
    """CLI entry point."""
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    ap.add_argument("--deck-prefix", required=True, help='e.g. "AAA::feldmann"')
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument(
        "--ledger-dir",
        default=None,
        help="default: <Swanki_Data>/<book key>/card_enrichment",
    )
    ap.add_argument("--limit", type=int, default=0, help="process at most N notes")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--no-diagrams", action="store_true", help="styling pass only")
    ap.add_argument(
        "--dry-run", action="store_true", help="LLM + render, no Anki writes"
    )
    ap.add_argument(
        "--force", action="store_true", help="reprocess notes already applied"
    )
    ap.add_argument(
        "--revert", action="store_true", help="restore originals from the ledger"
    )
    ap.add_argument(
        "--math-pass",
        action="store_true",
        help="re-emit rendered diagrams whose labels hold symbols, forcing LaTeX",
    )
    ap.add_argument(
        "--rerender",
        action="store_true",
        help="no LLM: re-render stored graphs with the current emitter, push changes",
    )
    ap.add_argument(
        "--rename-media",
        action="store_true",
        help="repair: move diagrams to the short media name and fix <img> refs",
    )
    args = ap.parse_args()
    if args.revert:
        _revert(args)
        return
    if args.math_pass:
        asyncio.run(_math_pass(args))
        return
    if args.rerender:
        _rerender(args)
        return
    if args.rename_media:
        _rename_media(args)
        return
    asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())

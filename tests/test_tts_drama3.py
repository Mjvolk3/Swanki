"""
tests/test_tts_drama3.py
[[tests.test_tts_drama3]]
https://github.com/Mjvolk3/Swanki/tree/main/tests/test_tts_drama3.py
Test file: tests/test_tts_drama3.py

Tests for the Drama 3 (SGLang-Omni) request path of the Fish TTS backend.
"""

import io

from pydub import AudioSegment
from pydub.generators import Sine

from swanki.audio._common import (
    _fish_request,
    cap_silences,
    drama3_truncation,
    split_sentences,
    strip_bracket_tags,
    transcript_match,
)


def test_strip_bracket_tags_removes_pacing_tags_and_flattens_lines():
    text = "First point. [pause] Second point. [short pause]\n\n[long pause]\n\nThird [emphasis] point ."
    assert strip_bracket_tags(text) == "First point. Second point. Third point."


def test_strip_bracket_tags_keeps_bracketed_numbers():
    assert (
        strip_bracket_tags("as shown [3] and [12, 14]") == "as shown [3] and [12, 14]"
    )


def test_fish_request_s2_pro_uses_registered_reference():
    path, body = _fish_request(
        "fish", "Hi. [pause]", "british-prof", "", "", 0.8, "mp3"
    )
    assert path == "/v1/tts"
    assert body["reference_id"] == "british-prof" and body["text"] == "Hi. [pause]"


def test_fish_request_drama3_sends_reference_inline_without_tags():
    path, body = _fish_request(
        "sglang_omni",
        "Hi. [pause] There.",
        "british-prof",
        "/r/s.wav",
        "ref words",
        0.8,
        "mp3",
    )
    assert path == "/v1/audio/speech"
    assert body["input"] == "Hi. There." and body["response_format"] == "mp3"
    assert body["references"] == [{"audio_path": "/r/s.wav", "text": "ref words"}]
    assert "reference_id" not in body


def test_cap_silences_shortens_only_long_runs():
    tone = Sine(220).to_audio_segment(duration=1000).apply_gain(-10)
    seg = tone + AudioSegment.silent(5000) + tone + AudioSegment.silent(400) + tone
    buf = io.BytesIO()
    seg.export(buf, format="wav")
    out = AudioSegment.from_file(
        io.BytesIO(cap_silences(buf.getvalue(), "wav", 1200)), format="wav"
    )
    assert abs(len(out) - (1000 + 1200 + 1000 + 400 + 1000)) < 60


def test_truncated_take_is_flagged_by_speaking_rate():
    def wav(ms: int) -> bytes:
        buf = io.BytesIO()
        Sine(220).to_audio_segment(duration=ms).export(buf, format="wav")
        return buf.getvalue()

    text = "word " * 60  # 300 chars: ~23 s at 13 chars/s
    assert drama3_truncation(text, wav(20000), "wav") == ""
    assert "truncated take" in drama3_truncation(text, wav(5000), "wav")
    assert "padded take" in drama3_truncation(text, wav(45000), "wav")
    assert drama3_truncation("Short.", wav(200), "wav") == ""


def test_transcript_match_ignores_case_and_punctuation():
    assert transcript_match("Hello, World. It works!", "hello world it works") == 1.0
    assert transcript_match("The quick brown fox jumps over it.", "2004") == 0.0


def test_split_sentences_groups_whole_sentences():
    text = "One two three. Four five six. Seven eight nine."
    assert split_sentences(text, 30) == [
        "One two three. Four five six.",
        "Seven eight nine.",
    ]
    assert split_sentences(text, 500) == [text]


def test_verified_render_falls_back_to_sentence_pieces(monkeypatch):
    from swanki.audio import _common as c

    def wav(ms: int) -> bytes:
        buf = io.BytesIO()
        Sine(220).to_audio_segment(duration=ms).export(buf, format="wav")
        return buf.getvalue()

    text = "First sentence here. Second sentence here."
    calls: list[str] = []

    def best_take(url, endpoint, payload, fmt):
        calls.append(payload["input"])
        return (0.2, wav(500)) if payload["input"] == text else (0.95, wav(700))

    monkeypatch.setattr(c, "_DRAMA3_SPLIT_CHARS", 25)
    monkeypatch.setattr(c, "_drama3_best_take", best_take)
    monkeypatch.setattr(c, "_take_match", lambda t, d, f: 0.9)
    out = c._drama3_verified("u", "/e", {"input": text}, "wav")
    assert calls == [text, "First sentence here.", "Second sentence here."]
    assert abs(len(AudioSegment.from_file(io.BytesIO(out), format="wav")) - 2000) < 50


from swanki.audio import _common as c  # noqa: E402


def test_verify_words_joins_letter_spelled_initialisms_and_drops_tags():
    assert c._verify_words("[pause] The R-D-M-E step") == ["the", "rdme", "step"]
    assert c.transcript_match("the R-D-M-E step", "The RDME step.") == 1.0


def test_spoken_through_finds_where_a_take_stopped():
    text = (
        "Execute the reaction diffusion step. Update the rates from the outputs. "
        "Store system statistics and trajectory data. End the procedure here."
    )
    assert c.spoken_through(text, text) == 1.0
    cut = "Execute the reaction diffusion step. Update the rates from the outputs."
    assert c.spoken_through(text, cut) < 0.6
    # Too short to judge.
    assert c.spoken_through("Halophiles", "hollow files") == 1.0


def test_take_that_stops_early_is_never_accepted(monkeypatch):
    text = "one two three four five six seven eight nine ten eleven twelve"

    class R:
        stdout = "one two three four five six seven eight"

    monkeypatch.setattr(c, "_TTS_VERIFY_CMD", "true")
    monkeypatch.setattr(c.subprocess, "run", lambda *a, **k: R())
    assert (
        c._take_match(text, b"x", "mp3")
        <= c._TRUNCATED_SCORE_CAP
        < c._DRAMA3_ACCEPT_MATCH
    )

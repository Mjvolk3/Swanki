"""
scripts/tts_verify_asr.py
[[scripts.tts_verify_asr]]
https://github.com/Mjvolk3/Swanki/tree/main/scripts/tts_verify_asr.py

Print the transcript of one audio file (faster-whisper base.en, CPU).

Run by the Drama 3 TTS path through ``SWANKI_TTS_VERIFY_CMD`` to check that a
take actually says its text. It lives outside the swanki env on purpose: it is
invoked with the interpreter of the env that has faster-whisper (the
sglang-omni env on gilahyper), and decodes through the ``ffmpeg`` on PATH so
it does not depend on PyAV matching faster-whisper.

    ~/miniconda3/envs/sglang-omni/bin/python scripts/tts_verify_asr.py take.mp3
"""

import subprocess
import sys

import numpy as np
from faster_whisper import WhisperModel


def main() -> None:
    """Transcribe ``sys.argv[1]`` to stdout."""
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            sys.argv[1],
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    model = WhisperModel("base.en", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(audio)
    print(" ".join(s.text.strip() for s in segments))


if __name__ == "__main__":
    main()

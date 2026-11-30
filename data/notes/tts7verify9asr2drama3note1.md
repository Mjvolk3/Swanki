
## 2026.11.17 - ASR transcript for TTS take verification

Prints the faster-whisper (`base.en`, CPU) transcript of one audio file. It is
the command behind `SWANKI_TTS_VERIFY_CMD`, run from the `sglang-omni` env
because that env already has faster-whisper; the swanki env does not. Audio is
decoded with ffmpeg to a numpy array, since faster-whisper's PyAV path is
incompatible with the installed PyAV. See [[swanki.audio._common]].


## 2026.03.12 - Add strict model config

Added `model_config = ConfigDict(extra="forbid")` to `AudioTranscript` so unexpected fields raise validation errors instead of being silently ignored. Also applied ruff formatting and Google-style docstring headers.

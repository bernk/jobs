"""Turn a recorded audio file into text.

Pluggable backend selected by TRANSCRIBER:
  * "openai" (default): OpenAI Whisper API. Accurate, cheap, needs OPENAI_API_KEY.
  * "local": faster-whisper running on your machine. No API key, but you must
    `pip install faster-whisper` and the first run downloads a model.

Adding another backend (Deepgram, AssemblyAI, ...) is a small function plus a
branch in `transcribe()`.
"""
from __future__ import annotations

from pathlib import Path

from config import Config


class TranscriptionError(RuntimeError):
    pass


def transcribe(cfg: Config, audio_path: Path) -> str:
    backend = cfg.transcriber
    if backend == "openai":
        return _transcribe_openai(cfg, audio_path)
    if backend == "local":
        return _transcribe_local(cfg, audio_path)
    raise TranscriptionError(f"Unknown TRANSCRIBER={backend!r} (use 'openai' or 'local').")


def _transcribe_openai(cfg: Config, audio_path: Path) -> str:
    if not cfg.openai_api_key:
        raise TranscriptionError("OPENAI_API_KEY is not set.")
    from openai import OpenAI

    # `prompt` biases Whisper toward expected vocabulary/phrasing (~224 tokens);
    # `language` avoids misdetection. Both are optional per-call hints.
    extra: dict = {}
    if cfg.transcribe_language:
        extra["language"] = cfg.transcribe_language
    if cfg.transcribe_prompt:
        extra["prompt"] = cfg.transcribe_prompt

    client = OpenAI(api_key=cfg.openai_api_key)
    with open(audio_path, "rb") as fh:
        result = client.audio.transcriptions.create(
            model=cfg.openai_transcribe_model,
            file=fh,
            **extra,
        )
    return (result.text or "").strip()


def _transcribe_local(cfg: Config, audio_path: Path) -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise TranscriptionError(
            "TRANSCRIBER=local requires faster-whisper: pip install faster-whisper"
        ) from exc

    model = WhisperModel(cfg.local_whisper_model, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        str(audio_path),
        language=cfg.transcribe_language or None,
        initial_prompt=cfg.transcribe_prompt or None,
    )
    return " ".join(seg.text.strip() for seg in segments).strip()

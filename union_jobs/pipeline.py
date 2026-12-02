"""Orchestrate one run: call -> record -> transcribe -> detect -> notify.

This is the heart of the app. `run_once()` does the whole thing; the dry-run
parameters let you exercise detection/notification without placing a real call.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import config as config_module
from config import Config

from . import balance, caller, detector, notifier, state, transcriber


@dataclass
class RunResult:
    status: str                 # available | none | unclear | error
    reason: str
    method: str = ""
    transcript: str = ""
    audio_path: Optional[str] = None
    notified: bool = False
    error: Optional[str] = None


def _log(msg: str) -> None:
    print(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  {msg}")


def run_once(
    cfg: Config,
    *,
    transcript_override: Optional[str] = None,
    audio_override: Optional[Path] = None,
    force_notify: bool = False,
) -> RunResult:
    """Run the full pipeline once.

    transcript_override: skip calling + transcription, classify this text.
    audio_override: skip calling, transcribe this existing audio file.
    force_notify: send the notification even if we already notified today.
    """
    data_dir = config_module.DATA_DIR
    audio_path: Optional[Path] = None

    try:
        # 1 + 2. Get a transcript — from an override, an audio file, or a real call.
        if transcript_override is not None:
            transcript = transcript_override
            _log("Using provided transcript (no call placed).")
        else:
            if audio_override is not None:
                audio_path = audio_override
                _log(f"Using provided audio file: {audio_path}")
            else:
                _log(f"Placing call to {cfg.hotline_number} ...")
                audio_path = caller.place_call_and_record(cfg, config_module.RECORDINGS_DIR)
                _log(f"Recorded audio: {audio_path}")

            _log(f"Transcribing with '{cfg.transcriber}' backend ...")
            transcript = transcriber.transcribe(cfg, audio_path)
            _save_transcript(audio_path, transcript)
        _log(f"Transcript ({len(transcript)} chars): {transcript[:200]!r}")

        # 3. Classify: is work available?
        det = detector.detect_work_available(
            transcript,
            anthropic_api_key=cfg.anthropic_api_key,
            model=cfg.detector_model,
        )
        _log(f"Detection [{det.method}]: {det.status} — {det.reason}")

        # 4. Notify if appropriate.
        notified = _maybe_notify(cfg, det, data_dir, force_notify)

        result = RunResult(
            status=det.status,
            reason=det.reason,
            method=det.method,
            transcript=transcript,
            audio_path=str(audio_path) if audio_path else None,
            notified=notified,
        )
    except Exception as exc:
        _log(f"ERROR: {exc}")
        result = RunResult(
            status="error",
            reason=str(exc),
            audio_path=str(audio_path) if audio_path else None,
            error=str(exc),
        )

    # Fetch account balance(s) for the status page (best-effort; never fatal).
    try:
        balances = balance.fetch_all(cfg)
    except Exception as exc:
        _log(f"Could not fetch balances: {exc}")
        balances = []
    if balances:
        _log("Balances: " + ", ".join(
            f"{b['provider']} {b['balance']} {b['currency']}" for b in balances
        ))

    state.record_run(
        data_dir,
        {
            "status": result.status,
            "reason": result.reason,
            "method": result.method,
            "notified": result.notified,
            "transcript": result.transcript[:1000],
            "audio_path": result.audio_path,
            "error": result.error,
            "balances": balances,
        },
    )
    return result


def _maybe_notify(cfg: Config, det: detector.Detection, data_dir: Path, force: bool) -> bool:
    should = (
        cfg.notify_always
        or det.status == "available"
        or (cfg.notify_on_unclear and det.status == "unclear")
    )
    if not should:
        return False
    # The daily de-dup guards against re-runs double-notifying the same result.
    # Skip it when notify_always is on: each scheduled run should confirm it ran.
    if not force and not cfg.notify_always and state.already_notified_today(data_dir, det.status):
        _log("Already notified for this result today; skipping duplicate.")
        return False

    if det.status == "available":
        subject = "Union job board: WORK IS AVAILABLE"
    elif det.status == "none":
        subject = "Union job board: no work"
    else:
        subject = "Union job board: result UNCLEAR — check manually"
    body = det.reason

    _log(f"Sending notification via '{cfg.notifier}': {subject} — {body}")
    try:
        notifier.notify(cfg, body, subject=subject)
    except Exception as exc:
        # A notification failure must not discard the detection result — the
        # call and transcription succeeded; only the alert didn't go out.
        _log(f"WARNING: notification failed ({exc}). Detection result is kept.")
        return False
    state.mark_notified(data_dir, det.status)
    return True


def _save_transcript(audio_path: Path, transcript: str) -> None:
    config_module.TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    dest = config_module.TRANSCRIPTS_DIR / (audio_path.stem + ".txt")
    dest.write_text(transcript)

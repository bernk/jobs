"""Place the outbound call to the hotline and download the recorded audio.

Uses Twilio Programmable Voice: we dial the hotline, stay on the line for a
fixed number of seconds while Twilio records the whole call, then download
the recording as an MP3.
"""
from __future__ import annotations

import time
from pathlib import Path

import requests

from config import Config


class CallError(RuntimeError):
    """Raised when the call could not be placed or produced no recording."""


def _twiml(record_seconds: int) -> str:
    # Stay on the line long enough to capture the announcement, then hang up.
    # `record=True` on the call itself records everything we hear.
    return f"<Response><Pause length=\"{record_seconds}\"/><Hangup/></Response>"


def place_call_and_record(cfg: Config, out_dir: Path) -> Path:
    """Call the hotline, record it, and return the path to the downloaded MP3."""
    from twilio.rest import Client

    client = Client(cfg.twilio_account_sid, cfg.twilio_auth_token)
    out_dir.mkdir(parents=True, exist_ok=True)

    create_kwargs = dict(
        to=cfg.hotline_number,
        from_=cfg.twilio_from_number,
        twiml=_twiml(cfg.record_seconds),
        record=True,
        # Trim leading/trailing silence from the recording, so the long dead air
        # after the announcement's beep isn't saved or transcribed.
        trim="trim-silence",
        # Hard ceiling on call length. Kept just above the recording window and
        # under 60s, so a call can never be billed more than one minute (Twilio
        # rounds call time up to the next whole minute).
        time_limit=cfg.record_seconds + 3,
    )
    if cfg.send_digits:
        # Digits to dial once the call connects (e.g. to reach a menu option).
        create_kwargs["send_digits"] = cfg.send_digits

    call = client.calls.create(**create_kwargs)

    # Wait for the call to finish.
    status = _wait_for_call(client, call.sid, timeout=cfg.record_seconds + 60)
    if status not in ("completed",):
        raise CallError(f"Call did not complete (status={status!r}).")

    recording = _wait_for_recording(client, call.sid, timeout=120)
    if recording is None:
        raise CallError("Call completed but no recording was produced.")

    return _download_recording(cfg, recording.sid, out_dir)


def _wait_for_call(client, call_sid: str, timeout: int) -> str:
    terminal = {"completed", "busy", "failed", "no-answer", "canceled"}
    deadline = time.time() + timeout
    status = "queued"
    while time.time() < deadline:
        call = client.calls(call_sid).fetch()
        status = call.status
        if status in terminal:
            return status
        time.sleep(3)
    return status


def _wait_for_recording(client, call_sid: str, timeout: int):
    # A recording appears in the list while it's still being processed; its
    # .mp3 media 404s until the status is "completed". Wait for completed.
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        recordings = client.recordings.list(call_sid=call_sid, limit=1)
        if recordings:
            last = recordings[0]
            if last.status == "completed":
                return last
        time.sleep(3)
    return last  # best effort if it never reports completed; download retries


def _download_recording(
    cfg: Config, recording_sid: str, out_dir: Path, attempts: int = 6, delay: int = 5
) -> Path:
    url = (
        f"https://api.twilio.com/2010-04-01/Accounts/"
        f"{cfg.twilio_account_sid}/Recordings/{recording_sid}.mp3"
    )
    for attempt in range(attempts):
        resp = requests.get(
            url,
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
            timeout=60,
        )
        # The media can still 404 briefly even after the recording "completes"
        # (Twilio eventual consistency). Retry a few times before giving up.
        if resp.status_code == 404 and attempt < attempts - 1:
            time.sleep(delay)
            continue
        resp.raise_for_status()
        dest = out_dir / f"{recording_sid}.mp3"
        dest.write_bytes(resp.content)
        return dest
    raise CallError(f"Recording media never became available: {recording_sid}")

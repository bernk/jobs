"""Central configuration for the union job board monitor.

Everything configurable lives here and is read from environment variables
(loaded from a local `.env` file if present). Change behavior by editing
`.env` — never by editing code elsewhere.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the project root, if it exists.
PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

# Where recordings, transcripts and run history are written.
DATA_DIR = PROJECT_ROOT / "data"
RECORDINGS_DIR = DATA_DIR / "recordings"
TRANSCRIPTS_DIR = DATA_DIR / "transcripts"

# Default hint passed to Whisper to bias it toward the hotline's vocabulary.
# Override with TRANSCRIBE_PROMPT (e.g. add your local's name and common terms).
_DEFAULT_TRANSCRIBE_PROMPT = (
    "Recorded announcement from a labor union hall's job dispatch hotline about "
    "whether work is available: job calls, dispatches, openings, classifications, "
    "and reporting to the hall."
)


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _get_bool(name: str, default: bool = False) -> bool:
    val = _get(name).lower()
    if not val:
        return default
    return val in ("1", "true", "yes", "y", "on")


def _get_int(name: str, default: int) -> int:
    val = _get(name)
    try:
        return int(val) if val else default
    except ValueError:
        return default


@dataclass
class Config:
    # The number to call and how long to listen.
    hotline_number: str
    record_seconds: int
    send_digits: str

    # Twilio.
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_from_number: str

    # Transcription.
    transcriber: str
    openai_api_key: str
    openai_transcribe_model: str
    transcribe_prompt: str
    transcribe_language: str
    local_whisper_model: str

    # Detection (reuses the OpenAI key above).
    detector_model: str

    # Notification.
    notifier: str
    notify_on_unclear: bool
    notify_always: bool
    # Email (SMTP) backend.
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_use_tls: bool
    notify_email_from: str
    notify_email_to: str
    # SMS (Twilio) backend.
    notify_to_number: str

    @classmethod
    def load(cls) -> "Config":
        return cls(
            hotline_number=_get("UNION_HOTLINE_NUMBER"),
            record_seconds=_get_int("RECORD_SECONDS", 90),
            send_digits=_get("SEND_DIGITS"),
            twilio_account_sid=_get("TWILIO_ACCOUNT_SID"),
            twilio_auth_token=_get("TWILIO_AUTH_TOKEN"),
            twilio_from_number=_get("TWILIO_FROM_NUMBER"),
            transcriber=_get("TRANSCRIBER", "openai").lower(),
            openai_api_key=_get("OPENAI_API_KEY"),
            openai_transcribe_model=_get("OPENAI_TRANSCRIBE_MODEL", "whisper-1"),
            transcribe_prompt=_get("TRANSCRIBE_PROMPT") or _DEFAULT_TRANSCRIBE_PROMPT,
            transcribe_language=_get("TRANSCRIBE_LANGUAGE", "en"),
            local_whisper_model=_get("LOCAL_WHISPER_MODEL", "base"),
            detector_model=_get("DETECTOR_MODEL", "gpt-4o-mini"),
            notifier=_get("NOTIFIER", "email").lower(),
            notify_on_unclear=_get_bool("NOTIFY_ON_UNCLEAR", True),
            notify_always=_get_bool("NOTIFY_ALWAYS", False),
            smtp_host=_get("SMTP_HOST"),
            smtp_port=_get_int("SMTP_PORT", 587),
            smtp_username=_get("SMTP_USERNAME"),
            smtp_password=_get("SMTP_PASSWORD"),
            smtp_use_tls=_get_bool("SMTP_USE_TLS", True),
            notify_email_from=_get("NOTIFY_EMAIL_FROM"),
            notify_email_to=_get("NOTIFY_EMAIL_TO"),
            notify_to_number=_get("NOTIFY_TO_NUMBER"),
        )

    def validate_for_call(self) -> list[str]:
        """Return a list of problems that would stop a real (non-dry-run) call."""
        problems = []
        if not self.hotline_number:
            problems.append("UNION_HOTLINE_NUMBER is not set")
        if not self.twilio_account_sid:
            problems.append("TWILIO_ACCOUNT_SID is not set")
        if not self.twilio_auth_token:
            problems.append("TWILIO_AUTH_TOKEN is not set")
        if not self.twilio_from_number:
            problems.append("TWILIO_FROM_NUMBER is not set")
        if self.transcriber == "openai" and not self.openai_api_key:
            problems.append("TRANSCRIBER=openai but OPENAI_API_KEY is not set")
        if self.notifier == "email":
            if not self.smtp_host:
                problems.append("NOTIFIER=email but SMTP_HOST is not set")
            if not self.notify_email_from:
                problems.append("NOTIFIER=email but NOTIFY_EMAIL_FROM is not set")
            if not self.notify_email_to:
                problems.append("NOTIFIER=email but NOTIFY_EMAIL_TO is not set")
        if self.notifier == "sms" and not self.notify_to_number:
            problems.append("NOTIFIER=sms but NOTIFY_TO_NUMBER is not set")
        return problems

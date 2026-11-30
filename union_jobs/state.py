"""Lightweight run history and once-per-day notification de-duplication.

Keeps a JSON-lines log of every run and remembers the last notification so a
re-run on the same day doesn't text you twice for the same result.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path


def record_run(data_dir: Path, entry: dict) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **entry}
    with open(data_dir / "runs.jsonl", "a") as fh:
        fh.write(json.dumps(entry) + "\n")
    (data_dir / "last_run.json").write_text(json.dumps(entry, indent=2))


def already_notified_today(data_dir: Path, status: str) -> bool:
    """True if we already sent a notification for this status earlier today."""
    marker = data_dir / "last_notification.json"
    if not marker.exists():
        return False
    try:
        data = json.loads(marker.read_text())
    except (json.JSONDecodeError, OSError):
        return False
    return data.get("date") == date.today().isoformat() and data.get("status") == status


def mark_notified(data_dir: Path, status: str) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "last_notification.json").write_text(
        json.dumps({"date": date.today().isoformat(), "status": status})
    )

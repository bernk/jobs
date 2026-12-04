"""Lightweight run history.

Keeps a JSON-lines log of every run plus the latest run, which the status page
reads.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def record_run(data_dir: Path, entry: dict) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **entry}
    with open(data_dir / "runs.jsonl", "a") as fh:
        fh.write(json.dumps(entry) + "\n")
    (data_dir / "last_run.json").write_text(json.dumps(entry, indent=2))

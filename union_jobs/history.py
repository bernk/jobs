"""Append-only log of call results, persisted as a small CSV file.

Each row is: an ISO-8601 UTC timestamp and the detected status. The file is
committed back to the repo by the workflow so the record survives across runs
(GitHub Actions runners are wiped between runs). The status page reads it to
show a simple history list.

CLI:
    python -m union_jobs.history append data/last_run.json history.csv
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

_HEADER = ["timestamp_utc", "status"]


def append(history_path: Path, timestamp: str, status: str) -> None:
    history_path = Path(history_path)
    new_file = not history_path.exists() or history_path.stat().st_size == 0
    with open(history_path, "a", newline="") as fh:
        writer = csv.writer(fh)
        if new_file:
            writer.writerow(_HEADER)
        writer.writerow([timestamp, status])


def read(history_path: Path, limit: int | None = None) -> list[dict]:
    """Return rows as dicts, newest first."""
    path = Path(history_path)
    if not path.exists():
        return []
    rows: list[dict] = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            ts = (row.get("timestamp_utc") or "").strip()
            status = (row.get("status") or "").strip()
            if ts:
                rows.append({"timestamp": ts, "status": status})
    rows.reverse()  # newest first
    return rows[:limit] if limit else rows


def _append_from_last_run(last_run_path: Path, history_path: Path) -> int:
    try:
        data = json.loads(Path(last_run_path).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"No run to record ({exc}); skipping history append.")
        return 0
    ts = data.get("timestamp")
    status = data.get("status") or "unknown"
    if not ts:
        print("Run has no timestamp; skipping history append.")
        return 0
    append(Path(history_path), ts, status)
    print(f"Recorded {status} @ {ts} in {history_path}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "append":
        return _append_from_last_run(Path(argv[1]), Path(argv[2]))
    print("usage: python -m union_jobs.history append <last_run.json> <history.csv>", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

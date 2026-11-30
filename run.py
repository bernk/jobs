#!/usr/bin/env python3
"""Run the union job board check once. This is what the daily schedule calls.

Examples:
    python run.py                         # real run: call, transcribe, detect, notify
    python run.py --transcript "no work today"   # test detection on text, no call
    python run.py --audio data/sample.mp3        # test on an existing recording
    python run.py --dry-run               # like a real run but never sends a notification
    python run.py --check                 # just report config problems and exit
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from config import Config
from union_jobs import pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the union hall job board once.")
    parser.add_argument("--transcript", help="Classify this text instead of placing a call.")
    parser.add_argument("--audio", help="Transcribe this audio file instead of placing a call.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run normally but route notifications to the console instead of sending.",
    )
    parser.add_argument(
        "--force-notify",
        action="store_true",
        help="Send the notification even if one was already sent today.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report configuration problems and exit without doing anything.",
    )
    args = parser.parse_args()

    cfg = Config.load()

    if args.check:
        problems = cfg.validate_for_call()
        if problems:
            print("Configuration problems:")
            for p in problems:
                print(f"  - {p}")
            return 1
        print("Configuration looks OK for a real run.")
        return 0

    if args.dry_run:
        cfg.notifier = "console"

    # If we're going to place a real call, make sure config is sufficient.
    placing_real_call = args.transcript is None and args.audio is None
    if placing_real_call:
        problems = cfg.validate_for_call()
        if problems:
            print("Cannot place a call — fix configuration (or use --transcript/--audio):")
            for p in problems:
                print(f"  - {p}")
            return 1

    result = pipeline.run_once(
        cfg,
        transcript_override=args.transcript,
        audio_override=Path(args.audio) if args.audio else None,
        force_notify=args.force_notify,
    )

    print(f"\nResult: {result.status.upper()} ({result.method or 'n/a'})")
    print(f"Reason: {result.reason}")
    print(f"Notified: {result.notified}")
    return 0 if result.status != "error" else 2


if __name__ == "__main__":
    sys.exit(main())

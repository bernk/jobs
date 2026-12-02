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
    parser.add_argument(
        "--test-notification",
        action="store_true",
        help="Send a test notification and exit (no call, transcription, or detection).",
    )
    parser.add_argument(
        "--site",
        metavar="DIR",
        help="After the run, write a status page to DIR/index.html.",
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

    if args.test_notification:
        from union_jobs import notifier
        msg = (
            "This is a test notification from the union job board monitor. "
            "If you received this, your notification settings are working."
        )
        try:
            notifier.notify(cfg, msg, subject="Union job board: test notification")
        except Exception as exc:
            print(f"Test notification FAILED via '{cfg.notifier}': {exc}")
            return 1
        print(f"Test notification sent via '{cfg.notifier}'. Check your inbox.")
        return 0

    # If we're going to place a real call, make sure config is sufficient.
    placing_real_call = args.transcript is None and args.audio is None
    if placing_real_call:
        problems = cfg.validate_for_call()
        if problems:
            print("Cannot place a call — fix configuration (or use --transcript/--audio):")
            for p in problems:
                print(f"  - {p}")
            # Record an error run so the status page shows a meaningful message
            # instead of a blank "No data yet". Keep the public reason generic;
            # the specific missing settings are in the log above, not on the page.
            from union_jobs import state
            import config as config_module
            state.record_run(
                config_module.DATA_DIR,
                {
                    "status": "error",
                    "reason": "Setup isn't complete yet — the check hasn't run.",
                    "method": "",
                    "notified": False,
                    "transcript": "",
                    "audio_path": None,
                    "error": "Configuration incomplete.",
                },
            )
            return 1

    result = pipeline.run_once(
        cfg,
        transcript_override=args.transcript,
        audio_override=Path(args.audio) if args.audio else None,
        force_notify=args.force_notify,
    )

    if args.site:
        from union_jobs import site
        import config as config_module
        out = Path(args.site) / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        history_path = config_module.PROJECT_ROOT / "history.csv"
        out.write_text(site.render_from_last_run(
            config_module.DATA_DIR / "last_run.json",
            history_path if history_path.exists() else None,
        ))
        print(f"Wrote status page: {out}")

    print(f"\nResult: {result.status.upper()} ({result.method or 'n/a'})")
    print(f"Reason: {result.reason}")
    print(f"Notified: {result.notified}")
    return 0 if result.status != "error" else 2


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Optional long-running scheduler.

Cron (see crontab.example) is the recommended way to run this once each
morning. Use this script instead only if you prefer a single always-on
process. It runs `run_once` every day at RUN_AT in TIMEZONE.

    python scheduler.py
"""
from __future__ import annotations

import time
from datetime import datetime
from zoneinfo import ZoneInfo

import schedule

from config import Config
from union_jobs import pipeline


def _job() -> None:
    cfg = Config.load()  # reload each run so .env edits take effect without restart
    print(f"\n=== Scheduled run at {datetime.now().isoformat()} ===")
    problems = cfg.validate_for_call()
    if problems:
        print("Skipping run — configuration problems:")
        for p in problems:
            print(f"  - {p}")
        return
    pipeline.run_once(cfg)


def main() -> None:
    cfg = Config.load()
    tz = ZoneInfo(cfg.timezone)
    now = datetime.now(tz)
    print(f"Scheduler started. Will run daily at {cfg.run_at} {cfg.timezone}.")
    print(f"Current time in {cfg.timezone}: {now.strftime('%Y-%m-%d %H:%M')}")

    # `schedule` uses the system clock. We assume the host is set to, or close
    # to, the configured timezone; cron with CRON_TZ is more precise.
    schedule.every().day.at(cfg.run_at).do(_job)

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()

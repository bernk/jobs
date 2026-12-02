#!/usr/bin/env python3
"""Local preview server for the status page.

Writes sample data (once), renders the page, serves it on localhost, and
re-renders whenever you edit the page code or the sample data — so you see
changes just by refreshing the browser.

    python preview.py              # serve sample data at http://localhost:8000
    python preview.py --port 9000  # different port
    python preview.py --real       # use real ./data/last_run.json + ./history.csv

It writes only to ./dev/ (gitignored) and never touches your real data/ or
history.csv.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEV_DIR = ROOT / "dev"
SITE_DIR = DEV_DIR / "site"

SAMPLE_LAST_RUN = """{
  "timestamp": "2026-12-02T18:52:00+00:00",
  "status": "available",
  "reason": "Openings listed; report to the hall.",
  "method": "claude",
  "transcript": "The following calls are available today. We need three journeyman electricians at the downtown site \\u2014 report to the hall at 6 AM with your dispatch slip.",
  "notified": true,
  "error": null,
  "balances": [{"provider": "Twilio", "balance": "18.74", "currency": "USD"}]
}
"""

SAMPLE_HISTORY = """timestamp_utc,status
2026-12-01T15:09:05+00:00,none
2026-12-01T21:09:04+00:00,available
2026-12-02T15:09:03+00:00,none
2026-12-02T18:52:00+00:00,available
"""


def write_samples() -> tuple[Path, Path]:
    """Create sample data if missing (your edits to it are preserved)."""
    DEV_DIR.mkdir(exist_ok=True)
    last_run = DEV_DIR / "sample_last_run.json"
    history = DEV_DIR / "sample_history.csv"
    if not last_run.exists():
        last_run.write_text(SAMPLE_LAST_RUN)
    if not history.exists():
        history.write_text(SAMPLE_HISTORY)
    return last_run, history


def render(last_run: Path, history: Path) -> None:
    # Run as a subprocess so each render picks up the latest site.py code.
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    out = SITE_DIR / "index.html"
    result = subprocess.run(
        [sys.executable, "-m", "union_jobs.site", str(last_run), str(out), str(history)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        print("  render error:\n" + (result.stderr or result.stdout).rstrip())
    else:
        print(f"  rendered {out.relative_to(ROOT)}")


def serve(port: int) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE_DIR))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


def _mtimes(paths: list[Path]) -> dict:
    out = {}
    for p in paths:
        try:
            out[p] = p.stat().st_mtime
        except OSError:
            out[p] = None
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview the status page locally.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--real",
        action="store_true",
        help="Use real ./data/last_run.json and ./history.csv instead of samples.",
    )
    args = parser.parse_args()

    if args.real:
        last_run = ROOT / "data" / "last_run.json"
        history = ROOT / "history.csv"
        if not last_run.exists():
            print(f"--real: {last_run.relative_to(ROOT)} not found; using sample data instead.")
            last_run, history = write_samples()
    else:
        last_run, history = write_samples()

    watched = [
        ROOT / "union_jobs" / "site.py",
        ROOT / "union_jobs" / "history.py",
        last_run,
        history,
    ]

    render(last_run, history)
    try:
        serve(args.port)
    except OSError as exc:
        print(f"Could not start server on port {args.port}: {exc}")
        print("Try a different port with --port.")
        return 1

    print(f"\nPreview at http://localhost:{args.port}")
    print(f"  page code:   union_jobs/site.py")
    print(f"  sample data: {last_run.relative_to(ROOT)}  (change \"status\" to available/none/unclear/error)")
    print("Auto-re-renders on change — refresh the browser to see it. Ctrl+C to stop.\n")

    last = _mtimes(watched)
    try:
        while True:
            time.sleep(1)
            now = _mtimes(watched)
            if now != last:
                last = now
                print(f"change detected @ {time.strftime('%H:%M:%S')} — re-rendering")
                render(last_run, history)
    except KeyboardInterrupt:
        print("\nstopped.")
        return 0


if __name__ == "__main__":
    sys.exit(main())

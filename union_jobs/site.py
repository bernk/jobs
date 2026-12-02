"""Render a simple one-page status site from the latest run.

Reads data/last_run.json (written by state.record_run on every run) and
produces a self-contained index.html showing the latest status and the
transcribed announcement.

Usage:
    python -m union_jobs.site data/last_run.json site/index.html
"""
from __future__ import annotations

import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# How run times are displayed on the page. British Columbia stayed on
# permanent Pacific Daylight Time (UTC-7, no seasonal change), so a fixed
# offset is used rather than a DST-observing zone. Override via env vars
# DISPLAY_UTC_OFFSET_HOURS (default -7) and DISPLAY_TZ_LABEL (default "PDT").
_DEFAULT_OFFSET_HOURS = -7.0
_DEFAULT_LABEL = "PDT"

# status -> (label, CSS accent color)
_STATUS = {
    "available": ("Work Available", "#1a7f37"),   # green
    "none": ("No Work", "#6e7781"),                # grey
    "unclear": ("Unclear — check manually", "#9a6700"),  # amber
    "error": ("Check Failed", "#cf222e"),          # red
}


def _display_tz() -> timezone:
    try:
        hours = float(os.environ.get("DISPLAY_UTC_OFFSET_HOURS", "").strip() or _DEFAULT_OFFSET_HOURS)
    except ValueError:
        hours = _DEFAULT_OFFSET_HOURS
    label = os.environ.get("DISPLAY_TZ_LABEL", "").strip() or _DEFAULT_LABEL
    return timezone(timedelta(hours=hours), name=label)


def _format_timestamp(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(_display_tz())
        # e.g. "Tuesday, 02 December 2026 at 3:31 AM PST" (no leading zero on hour)
        hm = dt.strftime("%I:%M %p").lstrip("0")
        return dt.strftime("%A, %d %B %Y at ") + hm + dt.strftime(" %Z")
    except (ValueError, AttributeError):
        return ts or "unknown"


def render(result: dict) -> str:
    status = str(result.get("status", "")).lower()
    label, color = _STATUS.get(status, ("No data yet", "#6e7781"))
    when = _format_timestamp(result.get("timestamp", ""))
    reason = result.get("reason") or ""
    method = result.get("method") or ""
    transcript = (result.get("transcript") or "").strip()
    error = result.get("error") or ""

    # Everything below is escaped — the transcript is machine-generated text
    # from a phone line and must never be injected into the page as raw HTML.
    label_h = html.escape(label)
    when_h = html.escape(when)
    reason_h = html.escape(reason)
    method_h = html.escape(method)

    if transcript:
        body_block = (
            '<h2>Transcribed announcement</h2>'
            f'<pre class="transcript">{html.escape(transcript)}</pre>'
        )
    else:
        note = html.escape(error) if error else "No transcript was recorded for this run."
        body_block = f'<p class="muted">{note}</p>'

    method_note = f' · detected via {method_h}' if method_h else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Union Job Board — Latest Check</title>
<style>
  :root {{
    --bg: #ffffff; --fg: #1f2328; --muted: #6e7781;
    --card: #f6f8fa; --border: #d0d7de; --accent: {color};
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0d1117; --fg: #e6edf3; --muted: #9198a1;
      --card: #161b22; --border: #30363d;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: var(--bg); color: var(--fg);
    font: 16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    display: flex; justify-content: center; padding: 24px 16px;
  }}
  main {{ width: 100%; max-width: 640px; }}
  h1 {{ font-size: 1.15rem; font-weight: 600; margin: 0 0 1.25rem; color: var(--muted); }}
  .badge {{
    display: inline-block; background: var(--accent); color: #fff;
    font-size: 1.5rem; font-weight: 700; padding: 0.5rem 1rem;
    border-radius: 10px; margin-bottom: 0.75rem;
  }}
  .when {{ color: var(--muted); margin: 0 0 1.5rem; }}
  h2 {{ font-size: 0.95rem; text-transform: uppercase; letter-spacing: 0.04em;
        color: var(--muted); margin: 1.5rem 0 0.5rem; }}
  .reason {{ margin: 0 0 0.5rem; }}
  .transcript {{
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 1rem; white-space: pre-wrap; word-wrap: break-word;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 0.95rem;
  }}
  .muted {{ color: var(--muted); }}
  footer {{ margin-top: 2rem; color: var(--muted); font-size: 0.85rem;
            border-top: 1px solid var(--border); padding-top: 1rem; }}
</style>
</head>
<body>
<main>
  <h1>Union Job Board — Latest Check</h1>
  <div class="badge">{label_h}</div>
  <p class="when">{when_h}{method_note}</p>
  <p class="reason">{reason_h}</p>
  {body_block}
  <footer>Updated automatically after each morning's call.</footer>
</main>
</body>
</html>
"""


def render_from_last_run(path: Path) -> str:
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        data = {"status": "", "reason": "No check has run yet.", "transcript": ""}
    return render(data)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m union_jobs.site <last_run.json> <out.html>", file=sys.stderr)
        return 1
    src, dest = Path(argv[0]), Path(argv[1])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render_from_last_run(src))
    print(f"Wrote {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

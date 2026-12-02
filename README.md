# Union Job Board Monitor

Calls your union hall's job board hotline once each morning, records the
announcement, transcribes it to text, and figures out **whether work is
available**. If it is, you get an email.

It's intentionally simple: it only answers *"is there work or not?"* — it does
**not** try to extract individual job details. Everything is configured in one
file (`.env`) so it's easy to change later.

## How it works

```
 ┌─ cron (once a morning) ─┐
 │                         ▼
 │   run.py  ──►  1. Call the hotline & record      (Twilio)
 │                2. Transcribe the recording        (Whisper)
 │                3. "Is work available?" yes/no      (Claude, or keywords)
 │                4. Email you if yes                 (SMTP)
 └─────────────────────────────────────────────────┘
```

Each step is a small, swappable module in `union_jobs/`.

## Setup

1. **Install** (Python 3.9+):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure**:
   ```bash
   cp .env.example .env
   # then edit .env — see the comments in that file for every setting
   ```
   At minimum you need:
   - A [Twilio](https://www.twilio.com) account + a voice-capable phone number
     (places the call and records the announcement).
   - The union hotline number to call.
   - Email (SMTP) settings to be notified at — your mail provider's SMTP host,
     a username/password (for Gmail, an [App Password](https://support.google.com/accounts/answer/185833)),
     and the From/To addresses. *(Prefer a text instead? Set `NOTIFIER=sms` and
     `NOTIFY_TO_NUMBER`.)*
   - A transcription backend: an [OpenAI](https://platform.openai.com) key
     (default), **or** set `TRANSCRIBER=local` and `pip install faster-whisper`
     to transcribe on your own machine with no extra key.
   - *(Optional)* an `ANTHROPIC_API_KEY` so Claude does the "is there work?"
     decision. Without it, the app automatically uses simple keyword matching.

3. **Check your config**:
   ```bash
   python run.py --check
   ```

## Try it without spending a real phone call

```bash
# Classify a line of text (uses keyword matching if no Anthropic key):
python run.py --transcript "Work is available, report to the hall at 6am."
python run.py --transcript "There is no work today, check back tomorrow."

# Transcribe + classify an existing recording, but don't notify:
python run.py --audio data/some_recording.mp3 --dry-run
```

`--dry-run` sends notifications to the console instead of your phone.

## Run it for real, once

```bash
python run.py
```

This places the call, records, transcribes, decides, and emails you if there's
work. Recordings and transcripts are saved under `data/`, and every run is
logged to `data/runs.jsonl`.

## Schedule it (once each morning)

**Recommended: cron.** See [`crontab.example`](crontab.example). The short
version — run `crontab -e` and add:

```cron
CRON_TZ=America/New_York
0 7 * * *  cd /path/to/jobs && /path/to/jobs/.venv/bin/python run.py >> /path/to/jobs/data/cron.log 2>&1
```

Change the time by editing `0 7 * * *` (`minute hour * * *`). For example
`30 6 * * 1-5` is 6:30 AM on weekdays only.

**Alternative: a long-running process.** If you'd rather not use cron:
```bash
python scheduler.py   # runs daily at RUN_AT / TIMEZONE from your .env
```

## Run it for free on GitHub Actions (no computer of your own)

Because the check is a short daily task, it can run on GitHub's servers for
free — no laptop that has to be awake, no `.env` file. The workflow lives in
[`.github/workflows/job-board-check.yml`](.github/workflows/job-board-check.yml).

**1. Add your settings as repository secrets.** In the repo on GitHub:
*Settings → Secrets and variables → Actions → New repository secret.* Add:

| Secret | Value |
| --- | --- |
| `UNION_HOTLINE_NUMBER` | the hotline to call (E.164, e.g. `+1555…`) |
| `TWILIO_ACCOUNT_SID` | from your Twilio console |
| `TWILIO_AUTH_TOKEN` | from your Twilio console |
| `TWILIO_FROM_NUMBER` | your Twilio number (E.164) |
| `OPENAI_API_KEY` | for transcription |
| `SMTP_HOST` | e.g. `smtp.gmail.com` |
| `SMTP_USERNAME` | your email login |
| `SMTP_PASSWORD` | SMTP / app password |
| `NOTIFY_EMAIL_FROM` | from address |
| `NOTIFY_EMAIL_TO` | where to send the alert |
| `ANTHROPIC_API_KEY` | *(optional)* enables Claude detection; omit for keyword matching |

The workflow is set to `NOTIFIER: "email"`. `TWILIO_FROM_NUMBER` must be a
number allowed to place the call — either a Twilio number or your own number
added as a **Verified Caller ID** in the Twilio console (free; no purchase
needed). (SMS notifications are possible via `NOTIFIER: "sms"` + a
`NOTIFY_TO_NUMBER` secret, but texting Canadian/US mobiles requires a
purchased, verified toll-free number — email avoids all of that.)

Non-secret settings (record length, models, schedule) are plain values near the
top of the workflow file — edit them there.

**2. Set the time.** The `cron:` lines in the workflow are in **UTC** (GitHub
doesn't support timezones). It's set to run **twice daily, at 08:00 and 14:00
Pacific** (`0 15` and `0 21` UTC). Vancouver is permanently on PDT (UTC−7), so
**Pacific + 7 = UTC** with no seasonal drift — to change a time, convert your
Pacific time to UTC and edit the matching line. Scheduled runs are best-effort
and may fire a few minutes late.

**3. Test it without waiting for morning.** On the repo's **Actions** tab,
choose *Union job board check → Run workflow*. Leave "dry run" checked and type
a line into "transcript" (e.g. `work is available`) to exercise detection with
no real call. Uncheck "dry run" and leave transcript blank to do a full live
run on demand.

To test **email only** (no call, no transcript, no detection), check the
**"Test email only"** box when running the workflow — it sends a single test
message to `NOTIFY_EMAIL_TO` and the run goes red if the send fails, so it's a
clean pass/fail check of your SMTP settings. Locally the equivalent is
`python run.py --test-notification`.

**Keep in mind:**
- GitHub **auto-disables scheduled workflows after 60 days with no repo
  activity** — push an occasional commit (or re-enable it in the Actions tab) to
  keep it alive.
- Each run is isolated: recordings/transcripts don't persist between runs, but
  they're uploaded as a downloadable **artifact** on each run for debugging.

## Status page (GitHub Pages)

Each run also publishes a one-page site showing the latest status and the
transcribed announcement. The page is built by `union_jobs/site.py` from the
most recent run and deployed to GitHub Pages by the `publish` job in the
workflow.

**Enable it once:** in the repo, go to **Settings → Pages**, and under "Build
and deployment" set **Source: GitHub Actions**. The next scheduled (or manual
non-dry) run will publish to `https://<your-username>.github.io/jobs/`.

⚠️ **The page is public** — anyone with the URL can read the transcript. Don't
point this at a line whose content must stay private. (Truly private Pages
requires a GitHub Enterprise plan.)

The page also shows your **Twilio account balance**, refreshed after every run
(fetched from Twilio's Balance API; best-effort, so it's simply omitted if the
lookup fails). OpenAI has no supported API to read a remaining credit balance
with a normal API key, so it isn't shown.

The page shows the **latest** result (status + transcript) and a **"Recent
checks" list** — date, time (Pacific), and status for past runs. That history
is stored in `history.csv` at the repo root and committed back by the workflow
after each real run, so it survives between runs. (Those small
`github-actions[bot]` commits also keep the repo active, avoiding the 60-day
auto-disable.)

Notes:
- Dry-run test runs build the page but **don't** publish it or record history,
  so testing never overwrites the live page or pollutes the log.
- If a morning's call or transcription fails, the page still updates and shows
  the error status rather than going stale silently.

Preview locally without deploying:
```bash
python run.py --transcript "work is available" --dry-run --site site
open site/index.html
```

## Making changes later

Everything you'd want to tweak lives in `.env` — no code changes needed:

| Want to… | Change |
| --- | --- |
| Call a different number | `UNION_HOTLINE_NUMBER` |
| Record longer/shorter | `RECORD_SECONDS` |
| Press menu keys after connecting | `SEND_DIGITS` (e.g. `1`) |
| Use a cheaper/faster classifier | `DETECTOR_MODEL=claude-haiku-5-5` |
| Transcribe without an OpenAI key | `TRANSCRIBER=local` |
| Not be notified on ambiguous results | `NOTIFY_ON_UNCLEAR=false` |
| Get a text instead of email | `NOTIFIER=sms` + `NOTIFY_TO_NUMBER` |
| Change the time of day | the cron line, or `RUN_AT`/`TIMEZONE` |

Swapping a whole step (e.g. push/Slack instead of email, or Deepgram instead of
Whisper) is a small function plus one branch in the matching module
(`notifier.py` / `transcriber.py`).

## What it decides

The classifier returns one of three results:

- **available** — the announcement says there's work → you get notified.
- **none** — the announcement says there's no work → no notification.
- **unclear** — empty/garbled/ambiguous → you get notified *by default*
  (`NOTIFY_ON_UNCLEAR=true`), because it's safer to check manually than to miss
  a dispatch. Turn this off in `.env` if you prefer.

To avoid double-notifying, it won't send the same result twice in one day (use
`--force-notify` to override).

## Costs (rough)

- Twilio: a per-minute charge for the outbound call (email notifications are
  free; only `NOTIFIER=sms` adds a few cents per text).
- OpenAI Whisper: a fraction of a cent per short recording (skip entirely with
  `TRANSCRIBER=local`).
- Claude: a tiny fraction of a cent per run; `claude-haiku-5-5` is cheapest and
  plenty for a yes/no check. Skip entirely by leaving `ANTHROPIC_API_KEY` unset
  (keyword matching is used instead).

## Tests

```bash
python -m pytest
```

Covers the keyword-matching detector, which runs with no API keys or network.

## Project layout

```
run.py            One-shot entrypoint (what cron calls). Has test flags.
scheduler.py      Optional always-on daily scheduler.
config.py         All settings, loaded from .env.
crontab.example   Copy/paste cron schedule.
union_jobs/
  caller.py       Place the call + download the recording (Twilio).
  transcriber.py  Audio → text (OpenAI Whisper, or local).
  detector.py     Transcript → available / none / unclear (Claude or keywords).
  notifier.py     Send the alert (email/SMTP, Twilio SMS, or console).
  pipeline.py     Ties the steps together into one run.
  state.py        Run history + once-a-day de-duplication.
tests/            Detector tests.
```

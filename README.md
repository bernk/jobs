# Union Job Board Monitor

Calls a union hall's job-board hotline on a schedule, records the announcement,
transcribes it, and decides **whether work is available**. If the answer is yes
(or unclear), you get an **email**. Every run also updates a simple **status
page** with the latest result and a history of recent checks.

It only answers *"is there work or not?"* — it does **not** extract individual
job details.

**Live setup:** runs free on **GitHub Actions**, triggered by **cron-job.org**
at **10:00, 13:00, and 15:00 Pacific** (the union's posting times). Default
branch is `main`.

## How it works

```
 cron-job.org  ──POST /dispatches──►  GitHub Actions workflow
 (10/13/15 PT)                              │
                                            ▼
      1. Call the hotline & record            (Twilio)
      2. Transcribe the recording             (OpenAI Whisper, or local)
      3. "Is work available?"  yes/no/unclear (Claude, or keyword fallback)
      4. Email the result                     (SMTP)
      5. Publish status + history page        (GitHub Pages)
```

Each step is a small, swappable module in `union_jobs/`.

## Services & dependencies

This project stitches together several external services. Each is swappable,
but this is what the live setup uses:

| Service | Role | What it needs |
| --- | --- | --- |
| **Twilio** | Places the outbound call, records the announcement, and provides the account balance shown on the page. | Account SID + Auth Token, and a "from" number — a Twilio number **or** your own number added as a free **Verified Caller ID** (no purchase needed). |
| **OpenAI** | Whisper speech-to-text (transcription). | API key. *(Alternative: local Whisper — free, no account — via `TRANSCRIBER=local` + `pip install faster-whisper`.)* |
| **Anthropic (Claude)** | Classifies the transcript as work / no-work / unclear. | API key. **Optional** — without it, a built-in keyword matcher is used. |
| **Email / SMTP** | Sends the notification. | SMTP host + login (e.g. Gmail with an [App Password](https://support.google.com/accounts/answer/185833)) and from/to addresses. |
| **GitHub** | Hosts the code, runs the pipeline (**Actions**), serves the status page (**Pages**), and stores the history log. | A repo, Pages enabled, and a **fine-grained PAT** (Contents: read & write) for the external trigger. |
| **cron-job.org** | The **scheduler** — fires the GitHub workflow on a cron. (GitHub's own scheduler doesn't work here — see [below](#why-an-external-scheduler).) | Free account + the GitHub PAT above. |

**Runtime:** Python 3.9+ (3.12 on the GitHub runners).

**Python packages** (`requirements.txt`): `twilio`, `anthropic`, `openai`,
`python-dotenv`, `schedule`. Optional: `faster-whisper` (only for
`TRANSCRIBER=local`).

Configuration is read from environment variables — a local `.env` file (see
[`.env.example`](.env.example)) when running by hand, or GitHub **Actions
secrets** + the `env:` block in the workflow when running in the cloud.

## How it's deployed

The workflow is [`.github/workflows/job-board-check.yml`](.github/workflows/job-board-check.yml).
It has **no `schedule:` trigger** (that doesn't work — see below); it runs on
`repository_dispatch` (fired by cron-job.org) and `workflow_dispatch` (the
manual "Run workflow" button).

### 1. Repository secrets
*Settings → Secrets and variables → Actions → New repository secret:*

| Secret | Value |
| --- | --- |
| `UNION_HOTLINE_NUMBER` | the hotline to call (E.164, e.g. `+1555…`) |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` | from the Twilio console |
| `TWILIO_FROM_NUMBER` | a Twilio number **or** your verified caller ID (E.164) |
| `OPENAI_API_KEY` | for Whisper transcription |
| `SMTP_HOST` / `SMTP_USERNAME` / `SMTP_PASSWORD` | your mail server + login |
| `NOTIFY_EMAIL_FROM` / `NOTIFY_EMAIL_TO` | from / to addresses |
| `ANTHROPIC_API_KEY` | *(optional)* enables Claude detection |

Non-secret settings (record length, models, notifier) are plain values near the
top of the workflow file.

### 2. GitHub Pages (status page)
*Settings → Pages → Build and deployment → Source: **GitHub Actions**.* The page
publishes to `https://<username>.github.io/jobs/`.
*(If a deploy ever fails with "Branch 'main' is not allowed to deploy to
github-pages," allow `main` under Settings → Environments → github-pages →
Deployment branches.)*

### 3. The scheduler (cron-job.org)
GitHub's native cron doesn't fire for this repo, so an external cron drives it.
In [cron-job.org](https://cron-job.org), create a job (free account):

- **URL:** `POST https://api.github.com/repos/bernk/jobs/dispatches`
- **Headers:** `Authorization: Bearer <PAT>` and `Accept: application/vnd.github+json`
  — the PAT is a GitHub **fine-grained token** scoped to this repo with
  **Contents: Read and write**.
- **Body:** `{"event_type":"scheduled-run"}` (matches the workflow's `repository_dispatch` type)
- **Schedule:** **10:00, 13:00, 15:00 Pacific** = **17:00, 20:00, 22:00 UTC**
  (Vancouver is permanently UTC−7). Set the times here, not in the repo.

Each fire triggers the workflow exactly like a scheduled run.

## The status page

Built by `union_jobs/site.py` and deployed to GitHub Pages on every run. It
shows:

- The **latest result** — status badge + the transcribed announcement.
- Your **Twilio account balance** (best-effort; omitted if the lookup fails).
  *(OpenAI has no supported API to read a credit balance, so it isn't shown.)*
- A **"Recent checks" list** — date, time (Pacific), status — from `history.csv`
  at the repo root, which the workflow commits back after each run so it survives
  the ephemeral runners. (Those small `github-actions[bot]` commits also keep the
  repo active.)

⚠️ **The page is public** (anyone with the URL can read the transcript). Times
are shown in fixed Pacific (UTC−7); BC no longer observes seasonal time changes.

If a call or transcription fails, the page still updates with an **error** status
instead of going stale. Dry-run tests build the page but don't publish it or
record history.

## Configuration — making changes later

Almost everything is a setting (env var in `.env`, or a value in the workflow's
`env:` block) — no code changes:

| Want to… | Change |
| --- | --- |
| Call a different number | `UNION_HOTLINE_NUMBER` |
| Record longer/shorter | `RECORD_SECONDS` (currently 55; hard call cap is this + 3, kept < 60s so a call is never billed over 1 minute) |
| Press menu keys after connecting | `SEND_DIGITS` (e.g. `1`) |
| Transcribe for free (no OpenAI key) | `TRANSCRIBER=local` |
| Use a cheaper classifier | `DETECTOR_MODEL=claude-haiku-5-5` |
| Email **only** when there's work | `NOTIFY_ALWAYS=false` (see below) |
| Stop notifying on ambiguous results | `NOTIFY_ON_UNCLEAR=false` |
| Change **when** it runs | the cron times in **cron-job.org** (not the repo) |

Swapping a whole step (e.g. Slack instead of email, Deepgram instead of Whisper)
is a small function plus one branch in the relevant module.

## What it decides & when it notifies

The classifier returns one of:

- **available** — there's work → you're notified.
- **none** — no work.
- **unclear** — empty/garbled/ambiguous.

Notification behavior is currently **`NOTIFY_ALWAYS=true`**, so you get an email
on **every run** (including "no work") — a heartbeat confirming the check ran.
Set `NOTIFY_ALWAYS=false` to be emailed only on **available** (and **unclear**,
unless you also set `NOTIFY_ON_UNCLEAR=false`).

## Costs (rough, at 3 runs/day)

- **GitHub Actions + Pages:** free. **cron-job.org:** free.
- **Twilio:** the hotline's machine hangs up a few seconds after its beep, and
  we cap the call under 60s, so each call is **1 billed minute** (~1.4¢). The
  recording's trailing silence is trimmed. ≈ **$1–1.50/month** for 3 calls/day.
- **OpenAI Whisper:** ~$0.006 per short call (trimmed) → well under $1/month.
  Free with `TRANSCRIBER=local`.
- **Claude:** a tiny fraction of a cent per run; free if `ANTHROPIC_API_KEY` is
  unset (keyword matching).
- **Email:** free.

## Why an external scheduler?

GitHub Actions has a native `schedule:` (cron) trigger, and this project started
with it. **It never once fired for this repo.** Across several days and ~19
scheduled slots — plus an 8-hour test with a throwaway probe workflow firing
every 30 minutes on off-peak minutes — **zero** scheduled runs executed, while
manual and API-triggered runs worked every time.

Ruled out (none were the cause):

- Workflow not on the default branch — it was on it.
- Repo inactive / 60-day auto-disable of schedules — repo was active.
- A fork (schedules are off in forks) — not a fork.
- Invalid or too-frequent cron — valid, off-peak minutes.
- Workflow manually disabled — it was `active`.
- Top-of-the-hour congestion — tested off-peak (`:07`, `:37`, …).
- A GitHub-wide incident — none at the time.

**Conclusion:** GitHub silently does not run *scheduled* Actions for this repo.
The most likely reason is a platform/account-side restriction — GitHub suppresses
scheduled Actions for new/low-reputation/unverified accounts as an anti-abuse
measure. Manual (`workflow_dispatch`) and API (`repository_dispatch`) triggers
are unaffected, which is why everything else works.

**The fix:** drive the schedule from cron-job.org, which POSTs to the repo's
dispatch endpoint and fires the `repository_dispatch` trigger — bypassing
GitHub's scheduler entirely.

*If you ever want native scheduling back:* it may start working once the GitHub
account is established (2FA on, verified email, some age/activity). Re-add a
`schedule:` block to the workflow and watch whether runs appear; if they do, you
can retire the cron-job.org job.

## Local development & testing

Run and test by hand without touching the live setup:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env         # fill in your values
python run.py --check        # report any config problems

# Exercise detection with no real call (uses keywords if no Anthropic key):
python run.py --transcript "Work is available, report to the hall." --dry-run

# Send a test notification only (no call/transcription):
python run.py --test-notification --dry-run

# A full real run on demand (places a real call, emails you):
python run.py
```

`--dry-run` prints the notification instead of sending it. You can also trigger
runs from the repo's **Actions → Run workflow** (with a "dry run" and a
"test email only" option).

**Preview the status page** with a live-reloading dev server:

```bash
python preview.py            # http://localhost:8000 (writes sample data to ./dev/)
python preview.py --real     # use the real ./data/last_run.json + ./history.csv
```

Edit `dev/sample_last_run.json` (change `"status"` to
`available`/`none`/`unclear`/`error`) to preview each state; `dev/` is gitignored
and your real data is never touched.

## Tests

```bash
python -m pytest
```

Covers the keyword detector, which runs with no API keys or network.

## Project layout

```
run.py            Entry point for one check. Flags: --transcript / --audio /
                  --dry-run / --check / --test-notification / --site.
preview.py        Local live-reloading dev server for the status page.
config.py         All settings, loaded from .env / environment.
history.csv       Persistent log of (timestamp, status); shown on the page.
requirements.txt  Python dependencies.
.env.example      Template for local configuration.
.github/workflows/job-board-check.yml   The GitHub Actions workflow.
union_jobs/
  caller.py       Place the call + download the recording (Twilio).
  transcriber.py  Audio → text (OpenAI Whisper, or local faster-whisper).
  detector.py     Transcript → available / none / unclear (Claude or keywords).
  notifier.py     Send the alert (email/SMTP; also SMS or console).
  balance.py      Fetch the Twilio account balance for the page.
  site.py         Render the status + history page.
  history.py      Append-only call-log read/write.
  pipeline.py     Ties the steps together into one run.
  state.py        Last-run record + de-duplication.
tests/            Detector tests.
```

*(`scheduler.py` and `crontab.example` are also included as a local-cron
alternative to the GitHub Actions + cron-job.org deployment, but aren't used in
the live setup.)*

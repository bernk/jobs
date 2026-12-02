"""Fetch remaining account balance(s) to show on the status page.

Only Twilio is supported: it exposes a Balance API that works with the
credentials we already have. OpenAI has no supported endpoint to read a
remaining credit balance with a normal API key, so it is not included.

All fetches are best-effort: any failure returns None so a balance lookup
never breaks a run.
"""
from __future__ import annotations

import requests

from config import Config


def fetch_twilio(cfg: Config) -> dict | None:
    if not (cfg.twilio_account_sid and cfg.twilio_auth_token):
        return None
    url = (
        f"https://api.twilio.com/2010-04-01/Accounts/"
        f"{cfg.twilio_account_sid}/Balance.json"
    )
    try:
        resp = requests.get(
            url,
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None
    return {
        "provider": "Twilio",
        "balance": data.get("balance"),
        "currency": data.get("currency", "USD"),
    }


def fetch_all(cfg: Config) -> list[dict]:
    """Return a list of balance dicts (currently just Twilio), skipping failures."""
    balances = []
    twilio = fetch_twilio(cfg)
    if twilio:
        balances.append(twilio)
    return balances

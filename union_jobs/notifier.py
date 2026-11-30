"""Send the "work is available" notification.

Backend selected by NOTIFIER:
  * "sms" (default): text message via Twilio (reuses your Twilio account).
  * "console": just print it — useful for testing and dry runs.

To add email/push/Slack later, write a function and add a branch in `notify()`.
"""
from __future__ import annotations

from config import Config


class NotifyError(RuntimeError):
    pass


def notify(cfg: Config, message: str) -> None:
    backend = cfg.notifier
    if backend == "console":
        print(f"[notification] {message}")
        return
    if backend == "sms":
        _notify_sms(cfg, message)
        return
    raise NotifyError(f"Unknown NOTIFIER={backend!r} (use 'sms' or 'console').")


def _notify_sms(cfg: Config, message: str) -> None:
    if not cfg.notify_to_number:
        raise NotifyError("NOTIFY_TO_NUMBER is not set.")
    from twilio.rest import Client

    client = Client(cfg.twilio_account_sid, cfg.twilio_auth_token)
    client.messages.create(
        to=cfg.notify_to_number,
        from_=cfg.twilio_from_number,
        body=message,
    )

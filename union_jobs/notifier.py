"""Send the "work is available" notification.

Backend selected by NOTIFIER:
  * "email" (default): email via SMTP.
  * "sms": text message via Twilio (reuses your Twilio account).
  * "console": just print it — useful for testing and dry runs.

To add push/Slack later, write a function and add a branch in `notify()`.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from config import Config


class NotifyError(RuntimeError):
    pass


def notify(cfg: Config, body: str, subject: str = "Union job board") -> None:
    backend = cfg.notifier
    if backend == "console":
        print(f"[notification] {subject}: {body}")
        return
    if backend == "email":
        _notify_email(cfg, subject, body)
        return
    if backend == "sms":
        _notify_sms(cfg, f"{subject}: {body}")
        return
    raise NotifyError(f"Unknown NOTIFIER={backend!r} (use 'email', 'sms' or 'console').")


def _notify_email(cfg: Config, subject: str, body: str) -> None:
    if not cfg.smtp_host:
        raise NotifyError("SMTP_HOST is not set.")
    if not cfg.notify_email_to:
        raise NotifyError("NOTIFY_EMAIL_TO is not set.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.notify_email_from or cfg.smtp_username
    msg["To"] = cfg.notify_email_to
    msg.set_content(body)

    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30) as server:
        if cfg.smtp_use_tls:
            server.starttls()
        if cfg.smtp_username:
            server.login(cfg.smtp_username, cfg.smtp_password)
        server.send_message(msg)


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

"""Send the notification.

Backend selected by NOTIFIER:
  * "email" (default): email via SMTP.
  * "sms": text message via Twilio (reuses your Twilio account).
  * "console": just print it — useful for testing and dry runs.

When `call_number` is given (we do this when there's work), the email includes
a tappable "Call the union hall" tel: link, so it's sent as HTML.

To add push/Slack later, write a function and add a branch in `notify()`.
"""
from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage

from config import Config


class NotifyError(RuntimeError):
    pass


def notify(
    cfg: Config, body: str, subject: str = "Union job board", call_number: str = ""
) -> None:
    backend = cfg.notifier
    if backend == "console":
        extra = f"\n[call link] tel:{call_number}" if call_number else ""
        print(f"[notification] {subject}: {body}{extra}")
        return
    if backend == "email":
        _notify_email(cfg, subject, body, call_number)
        return
    if backend == "sms":
        text = f"{subject}: {body}"
        if call_number:
            text += f"\nCall the union hall: {call_number}"
        _notify_sms(cfg, text)
        return
    raise NotifyError(f"Unknown NOTIFIER={backend!r} (use 'email', 'sms' or 'console').")


def _html_body(body: str, call_number: str) -> str:
    """HTML email body: the message, then a tappable call button."""
    message = html.escape(body)
    tel = html.escape(call_number)
    return (
        '<!doctype html><html><body style="font-family:-apple-system,BlinkMacSystemFont,'
        "'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1f2328;\">"
        '<pre style="white-space:pre-wrap;word-wrap:break-word;font-family:ui-monospace,'
        'SFMono-Regular,Menlo,Consolas,monospace;font-size:14px;margin:0 0 20px;">'
        f"{message}</pre>"
        f'<a href="tel:{tel}" style="display:inline-block;padding:12px 20px;'
        "background:#1a7f37;color:#ffffff;text-decoration:none;border-radius:6px;"
        'font-weight:600;font-size:15px;">&#128222; Call the union hall</a>'
        f'<div style="font-size:12px;color:#6e7781;margin-top:8px;">{tel}</div>'
        "</body></html>"
    )


def _notify_email(cfg: Config, subject: str, body: str, call_number: str = "") -> None:
    if not cfg.smtp_host:
        raise NotifyError("SMTP_HOST is not set.")
    if not cfg.notify_email_to:
        raise NotifyError("NOTIFY_EMAIL_TO is not set.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.notify_email_from or cfg.smtp_username
    msg["To"] = cfg.notify_email_to

    if call_number:
        # Plain-text fallback keeps the number (mobile clients linkify it), and
        # the HTML alternative adds the clickable call button.
        msg.set_content(f"{body}\n\nCall the union hall: {call_number}")
        msg.add_alternative(_html_body(body, call_number), subtype="html")
    else:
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

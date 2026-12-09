"""Sending email through the SMTP account in the settings (a Gmail app password)."""

import asyncio
import smtplib
from email.message import EmailMessage

import sentry_sdk

from .helpers import is_test_mode
from .settings import SETTINGS


async def send_email(to: str, subject: str, text: str) -> bool:
    if not (SETTINGS.smtp_user and SETTINGS.smtp_password):
        if is_test_mode():
            print(f"📧 [test] Email to {to}: {subject}\n{text}", flush=True)
            return True
        return False
    message = EmailMessage()
    message["From"] = f"{SETTINGS.name} <{SETTINGS.smtp_user}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    def send() -> None:
        with smtplib.SMTP(SETTINGS.smtp_host, int(SETTINGS.smtp_port), timeout=20) as s:
            s.starttls()
            s.login(SETTINGS.smtp_user, SETTINGS.smtp_password)
            s.send_message(message)

    try:
        await asyncio.to_thread(send)
        return True
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return False

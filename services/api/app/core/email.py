"""Envio de e-mails transacionais. Local: Mailpit (http://localhost:8025)."""

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from functools import lru_cache
from typing import Protocol

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    def send(self, message: OutgoingEmail) -> None: ...


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self._s = settings

    def send(self, message: OutgoingEmail) -> None:
        msg = EmailMessage()
        msg["From"] = self._s.email_from
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.text)
        with smtplib.SMTP(self._s.smtp_host, self._s.smtp_port, timeout=10) as smtp:
            if self._s.smtp_use_tls:
                smtp.starttls()
            if self._s.smtp_user and self._s.smtp_password:
                smtp.login(self._s.smtp_user, self._s.smtp_password.get_secret_value())
            smtp.send_message(msg)


def send_safely(sender: EmailSender, message: OutgoingEmail) -> None:
    """Falha de e-mail não derruba a requisição; o erro é logado sem o endereço."""
    try:
        sender.send(message)
    except Exception as exc:  # e-mail é melhor esforço; o usuário pode pedir reenvio
        log.error("email_send_failed", subject=message.subject, error=type(exc).__name__)


@lru_cache
def get_email_sender() -> EmailSender:
    return SmtpEmailSender(get_settings())

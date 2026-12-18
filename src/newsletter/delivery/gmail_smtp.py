"""Canal de entrega gratuito vía Gmail SMTP con Contraseña de Aplicación (App Password)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from newsletter.delivery.base import DeliveryChannel, DeliveryResult
from newsletter.models import NewsletterIssue

logger = logging.getLogger(__name__)

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 465


class GmailSMTPChannel(DeliveryChannel):
    """Envía la newsletter HTML + texto plano usando Gmail SMTP sobre SSL."""

    name = "gmail_smtp"

    def __init__(
        self,
        gmail_user: str,
        gmail_app_password: str,
        recipient_email: str,
        sender_name: str = "Radar Semanal IA",
    ) -> None:
        missing = [
            key
            for key, value in (
                ("GMAIL_USER", gmail_user),
                ("GMAIL_APP_PASSWORD", gmail_app_password),
                ("RECIPIENT_EMAIL", recipient_email),
            )
            if not value
        ]
        if missing:
            raise ValueError(
                f"Faltan variables para enviar vía Gmail SMTP: {', '.join(missing)}"
            )

        self.gmail_user = gmail_user
        self.gmail_app_password = gmail_app_password.replace(" ", "")
        self.recipient_email = recipient_email
        self.sender_name = sender_name

    def send(
        self,
        issue: NewsletterIssue,
        html_body: str,
        text_body: str,
    ) -> DeliveryResult:
        msg = EmailMessage()
        msg["Subject"] = issue.subject
        msg["From"] = formataddr((self.sender_name, self.gmail_user))
        msg["To"] = self.recipient_email

        msg.set_content(text_body, subtype="plain", charset="utf-8")
        msg.add_alternative(html_body, subtype="html", charset="utf-8")

        logger.info(
            "Enviando newsletter '%s' vía Gmail SMTP...",
            issue.subject,
        )
        with smtplib.SMTP_SSL(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=30) as smtp:
            smtp.login(self.gmail_user, self.gmail_app_password)
            smtp.send_message(msg)

        return DeliveryResult(
            channel=self.name,
            should_record_history=True,
            detail="Correo enviado exitosamente vía Gmail SMTP.",
        )

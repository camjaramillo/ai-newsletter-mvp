"""Interfaz común para canales de entrega (Gmail SMTP, vista previa local, Beehiiv, etc.)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from newsletter.models import NewsletterIssue


@dataclass(frozen=True)
class DeliveryResult:
    """Resultado de una operación de entrega."""

    channel: str
    should_record_history: bool
    detail: str


class DeliveryChannel(ABC):
    """Contrato común que cualquier canal de salida debe implementar.

    Para migrar en el futuro a Beehiiv, MailerLite u otro servicio, solo basta
    implementar esta interfaz y registrarla en `newsletter.delivery.create_delivery_channel`.
    """

    name: str = "base"

    @abstractmethod
    def send(
        self,
        issue: NewsletterIssue,
        html_body: str,
        text_body: str,
    ) -> DeliveryResult:
        """Entrega (o previsualiza) la edición renderizada."""

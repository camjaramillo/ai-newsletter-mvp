"""Fábrica de canales de entrega desacoplados."""

from __future__ import annotations

from newsletter.config import Settings
from newsletter.delivery.base import DeliveryChannel
from newsletter.delivery.beehiiv import BeehiivChannel
from newsletter.delivery.gmail_smtp import GmailSMTPChannel
from newsletter.delivery.preview import PreviewChannel


def create_delivery_channel(
    settings: Settings,
    channel_override: str | None = None,
    open_browser: bool = False,
) -> DeliveryChannel:
    """Instancia el canal de salida seleccionado sin acoplar el core."""
    channel_name = (channel_override or settings.delivery_channel).strip().lower()

    if channel_name == "preview":
        return PreviewChannel(
            output_dir=settings.output_dir,
            open_browser=open_browser,
        )

    if channel_name == "gmail_smtp":
        return GmailSMTPChannel(
            gmail_user=settings.gmail_user,
            gmail_app_password=settings.gmail_app_password,
            recipient_email=settings.recipient_email,
            sender_name=settings.sender_name,
        )

    if channel_name == "beehiiv":
        return BeehiivChannel(
            api_key=settings.beehiiv_api_key,
            publication_id=settings.beehiiv_publication_id,
        )

    raise ValueError(
        f"Canal de entrega no soportado: '{channel_name}'. "
        "Opciones válidas: preview, gmail_smtp, beehiiv."
    )

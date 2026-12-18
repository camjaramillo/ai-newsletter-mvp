"""Adaptador preparado para una futura migración hacia Beehiiv API."""

from __future__ import annotations

from newsletter.delivery.base import DeliveryChannel, DeliveryResult
from newsletter.models import NewsletterIssue


class BeehiivChannel(DeliveryChannel):
    """Esqueleto listo para conectar con Beehiiv sin modificar el pipeline principal.

    Cuando decidas abrir la newsletter al público en Beehiiv:
    1. Configura BEEHIIV_API_KEY y BEEHIIV_PUBLICATION_ID en tus secretos.
    2. Implementa el POST al endpoint `/v2/publications/{publication_id}/posts`
       con `httpx` enviando `title=issue.subject`, `subtitle=issue.preheader` y `body_content=html_body`.
    3. Cambia `DELIVERY_CHANNEL=beehiiv`.
    """

    name = "beehiiv"

    def __init__(self, api_key: str, publication_id: str) -> None:
        if not api_key or not publication_id:
            raise ValueError(
                "Para usar Beehiiv debes configurar BEEHIIV_API_KEY y BEEHIIV_PUBLICATION_ID."
            )
        self.api_key = api_key
        self.publication_id = publication_id

    def send(
        self,
        issue: NewsletterIssue,
        html_body: str,
        text_body: str,
    ) -> DeliveryResult:
        raise NotImplementedError(
            "El canal Beehiiv está dejado como punto de extensión para la fase pública. "
            "Usa DELIVERY_CHANNEL=gmail_smtp o DELIVERY_CHANNEL=preview por ahora."
        )

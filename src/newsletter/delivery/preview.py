"""Canal de vista previa local: guarda HTML/TXT sin enviar correos ni alterar el historial."""

from __future__ import annotations

import logging
import webbrowser
from pathlib import Path

from newsletter.delivery.base import DeliveryChannel, DeliveryResult
from newsletter.models import NewsletterIssue

logger = logging.getLogger(__name__)


class PreviewChannel(DeliveryChannel):
    """Guarda la newsletter en disco para revisarla en el navegador en pruebas locales."""

    name = "preview"

    def __init__(self, output_dir: Path, open_browser: bool = False) -> None:
        self.output_dir = output_dir
        self.open_browser = open_browser

    def send(
        self,
        issue: NewsletterIssue,
        html_body: str,
        text_body: str,
    ) -> DeliveryResult:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        html_path = self.output_dir / "preview.html"
        text_path = self.output_dir / "preview.txt"

        html_path.write_text(html_body, encoding="utf-8")
        text_path.write_text(text_body, encoding="utf-8")

        logger.info("Vista previa HTML guardada en: %s", html_path)
        logger.info("Vista previa texto guardada en: %s", text_path)

        if self.open_browser:
            webbrowser.open(html_path.resolve().as_uri())

        return DeliveryResult(
            channel=self.name,
            should_record_history=False,
            detail=f"Vista previa guardada en {html_path} (no se envió correo ni se alteró el historial).",
        )

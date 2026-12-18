"""Carga y validación de configuración desde variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    """Configuración central de la aplicación."""

    gemini_api_key: str
    gemini_model: str
    delivery_channel: str
    gmail_user: str
    gmail_app_password: str
    recipient_email: str
    sender_name: str
    lookback_days: int
    max_articles_for_curation: int
    newsletter_title: str
    sources_path: Path
    history_path: Path
    templates_dir: Path
    output_dir: Path
    beehiiv_api_key: str = ""
    beehiiv_publication_id: str = ""

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Settings":
        """Carga variables desde .env (si existe) y el entorno del sistema."""
        dotenv_path = env_file or (PROJECT_ROOT / ".env")
        if dotenv_path.exists():
            load_dotenv(dotenv_path=dotenv_path, override=False)

        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
            or "gemini-3.5-flash-lite",
            delivery_channel=os.getenv("DELIVERY_CHANNEL", "preview").strip().lower()
            or "preview",
            gmail_user=os.getenv("GMAIL_USER", "").strip(),
            gmail_app_password=os.getenv("GMAIL_APP_PASSWORD", "").strip(),
            recipient_email=os.getenv("RECIPIENT_EMAIL", "").strip(),
            sender_name=os.getenv("SENDER_NAME", "Radar Semanal IA").strip()
            or "Radar Semanal IA",
            lookback_days=int(os.getenv("LOOKBACK_DAYS", "7")),
            max_articles_for_curation=int(os.getenv("MAX_ARTICLES_FOR_CURATION", "35")),
            newsletter_title=os.getenv("NEWSLETTER_TITLE", "Radar Semanal de IA").strip()
            or "Radar Semanal de IA",
            sources_path=Path(
                os.getenv("SOURCES_PATH", str(PROJECT_ROOT / "config" / "sources.yaml"))
            ),
            history_path=Path(
                os.getenv("HISTORY_PATH", str(PROJECT_ROOT / "data" / "history.json"))
            ),
            templates_dir=Path(
                os.getenv("TEMPLATES_DIR", str(PROJECT_ROOT / "templates"))
            ),
            output_dir=Path(os.getenv("OUTPUT_DIR", str(PROJECT_ROOT / "output"))),
            beehiiv_api_key=os.getenv("BEEHIIV_API_KEY", "").strip(),
            beehiiv_publication_id=os.getenv("BEEHIIV_PUBLICATION_ID", "").strip(),
        )

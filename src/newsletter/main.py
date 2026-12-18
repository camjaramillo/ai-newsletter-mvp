"""Punto de entrada CLI para ejecutar o previsualizar la newsletter semanal de IA."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Sequence

from newsletter.config import Settings
from newsletter.curator import GeminiCurator
from newsletter.delivery import create_delivery_channel
from newsletter.fetcher import fetch_recent_articles, load_sources
from newsletter.renderer import NewsletterRenderer
from newsletter.storage import HistoryStore

logger = logging.getLogger("newsletter")


def configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # Reduce ruido de librerías HTTP en logs normales.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-newsletter",
        description="Genera y envía (o previsualiza en local) una newsletter semanal sobre IA.",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Modo seguro local: genera output/preview.html sin enviar correo ni modificar data/history.json.",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Abre automáticamente output/preview.html en el navegador (solo en modo preview).",
    )
    parser.add_argument(
        "--channel",
        choices=["preview", "gmail_smtp", "beehiiv"],
        default=None,
        help="Sobrescribe DELIVERY_CHANNEL para esta ejecución.",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Sobrescribe la ventana de días recientes a consultar (por defecto LOOKBACK_DAYS=7).",
    )
    parser.add_argument(
        "--list-articles",
        action="store_true",
        help="Solo consulta las fuentes RSS y lista los artículos nuevos encontrados (sin llamar a Gemini).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Muestra logs detallados de depuración.",
    )
    return parser


def run_pipeline(args: argparse.Namespace, settings: Settings) -> int:
    lookback_days = args.days if args.days is not None else settings.lookback_days
    channel_override = "preview" if args.preview else args.channel

    sources = load_sources(settings.sources_path)
    if not sources:
        logger.error("No hay fuentes habilitadas en %s.", settings.sources_path)
        return 1

    history = HistoryStore(settings.history_path)
    logger.info(
        "Consultando %d fuentes habilitadas (últimos %d días; %d URLs en historial)...",
        len(sources),
        lookback_days,
        history.sent_count,
    )

    articles = fetch_recent_articles(
        sources=sources,
        history=history,
        lookback_days=lookback_days,
        max_total_articles=settings.max_articles_for_curation,
    )

    if not articles:
        logger.warning(
            "No se encontraron artículos nuevos en los últimos %d días. Se omite el envío.",
            lookback_days,
        )
        return 0

    if args.list_articles:
        print(f"\nArtículos nuevos encontrados ({len(articles)}):\n")
        for art in articles:
            date_str = art.published_at.strftime("%Y-%m-%d")
            print(f"[{art.id}] ({date_str}) {art.source_name}: {art.title}")
            print(f"     {art.url}")
        return 0

    if len(articles) < 3:
        logger.warning(
            "Solo se encontraron %d artículos nuevos (mínimo recomendado: 3). "
            "Prueba ampliando --days o revisando tus fuentes en %s.",
            len(articles),
            settings.sources_path,
        )
        return 0

    # Valida la configuración del canal ANTES de gastar cuota de Gemini.
    delivery_channel = create_delivery_channel(
        settings=settings,
        channel_override=channel_override,
        open_browser=args.open,
    )

    curator = GeminiCurator(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
    )
    issue = curator.curate(
        articles=articles,
        newsletter_title=settings.newsletter_title,
        lookback_days=lookback_days,
    )

    renderer = NewsletterRenderer(templates_dir=settings.templates_dir)
    html_body = renderer.render_html(issue)
    text_body = renderer.render_plain_text(issue)

    result = delivery_channel.send(
        issue=issue,
        html_body=html_body,
        text_body=text_body,
    )
    logger.info("[%s] %s", result.channel, result.detail)

    if result.should_record_history and not args.preview:
        history.record_issue(issue)
        history.save()
        logger.info(
            "Historial actualizado en %s (%d URLs registradas en esta edición).",
            settings.history_path,
            len(issue.used_articles),
        )
    else:
        logger.info("Historial sin cambios (modo vista previa / sin envío real).")

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    configure_logging(verbose=args.verbose)
    settings = Settings.from_env()

    try:
        return run_pipeline(args=args, settings=settings)
    except Exception as exc:
        logger.error("Error durante la ejecución: %s", exc)
        if args.verbose:
            logger.exception("Detalle del error:")
        return 1


if __name__ == "__main__":
    sys.exit(main())

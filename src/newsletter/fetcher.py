"""Ingesta de feeds RSS/Atom confiables con filtrado por fecha y deduplicación."""

from __future__ import annotations

import calendar
import html
import logging
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

import feedparser
import httpx
import yaml

from newsletter.models import Article, SourceConfig
from newsletter.storage import HistoryStore, normalize_url

logger = logging.getLogger(__name__)

USER_AGENT = "ai-newsletter-mvp/0.1 (+https://github.com/ai-newsletter-mvp)"
MAX_SUMMARY_CHARS = 650


class _HTMLTextExtractor(HTMLParser):
    """Extrae texto plano de fragmentos HTML presentes en feeds RSS."""

    _BLOCK_TAGS = frozenset(
        {"p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "blockquote"}
    )

    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._chunks.append(" ")

    def handle_data(self, data: str) -> None:
        self._chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        cleaned = re.sub(r"\s+", " ", html.unescape(raw)).strip()
        return cleaned


def clean_html_summary(raw_html: str, max_chars: int = MAX_SUMMARY_CHARS) -> str:
    """Limpia etiquetas HTML de resúmenes RSS y los trunca de forma segura."""
    if not raw_html:
        return ""
    parser = _HTMLTextExtractor()
    parser.feed(raw_html)
    text = parser.get_text()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def load_sources(sources_path: Path) -> list[SourceConfig]:
    """Carga las fuentes habilitadas desde config/sources.yaml."""
    if not sources_path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de fuentes: {sources_path}")

    with sources_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    sources_raw = raw.get("sources", [])
    sources = [SourceConfig.model_validate(item) for item in sources_raw]
    return [source for source in sources if source.enabled]


def _extract_published_at(entry: dict) -> datetime | None:
    """Convierte las fechas estructuradas de feedparser a datetime UTC."""
    for field in ("published_parsed", "updated_parsed", "created_parsed"):
        struct_time = entry.get(field)
        if struct_time is not None:
            timestamp = calendar.timegm(struct_time)
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)
    return None


def _extract_entry_summary(entry: dict) -> str:
    """Obtiene el mejor resumen disponible en una entrada RSS/Atom."""
    summary = entry.get("summary") or entry.get("description") or ""
    if not summary and entry.get("content"):
        first_content = entry["content"][0]
        if isinstance(first_content, dict):
            summary = first_content.get("value", "")
    return clean_html_summary(str(summary))


def _balance_articles_by_source(
    articles: list[Article], max_total: int
) -> list[Article]:
    """Intercala artículos por fuente (round-robin) para asegurar diversidad."""
    grouped: dict[str, list[Article]] = defaultdict(list)
    for article in sorted(articles, key=lambda a: a.published_at, reverse=True):
        grouped[article.source_name].append(article)

    # Ordena las fuentes por su artículo más reciente.
    source_order = sorted(
        grouped.keys(),
        key=lambda name: grouped[name][0].published_at,
        reverse=True,
    )

    balanced: list[Article] = []
    while len(balanced) < max_total:
        added_in_round = False
        for source_name in source_order:
            bucket = grouped[source_name]
            if bucket:
                balanced.append(bucket.pop(0))
                added_in_round = True
                if len(balanced) >= max_total:
                    break
        if not added_in_round:
            break

    return balanced


def fetch_recent_articles(
    sources: Iterable[SourceConfig],
    history: HistoryStore,
    lookback_days: int = 7,
    max_total_articles: int = 35,
    timeout_seconds: float = 15.0,
    now: datetime | None = None,
) -> list[Article]:
    """Consulta los feeds configurados y devuelve artículos recientes no enviados."""
    reference_now = now or datetime.now(timezone.utc)
    cutoff = reference_now - timedelta(days=lookback_days)
    seen_canonical: set[str] = set()
    collected: list[Article] = []

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    }

    with httpx.Client(
        headers=headers,
        timeout=timeout_seconds,
        follow_redirects=True,
    ) as client:
        for source in sources:
            try:
                response = client.get(source.url)
                response.raise_for_status()
            except Exception as exc:
                logger.warning(
                    "No se pudo consultar la fuente '%s' (%s): %s",
                    source.name,
                    source.url,
                    exc,
                )
                continue

            parsed = feedparser.parse(response.content)
            if parsed.bozo and not parsed.entries:
                logger.warning(
                    "Feed inválido o vacío para '%s' (%s): %s",
                    source.name,
                    source.url,
                    parsed.bozo_exception,
                )
                continue

            added_for_source = 0
            for entry in parsed.entries:
                if added_for_source >= source.max_items:
                    break

                url = str(entry.get("link", "")).strip()
                title = clean_html_summary(str(entry.get("title", "")).strip(), max_chars=240)
                if not url or not title:
                    continue

                published_at = _extract_published_at(entry)
                if published_at is None:
                    continue
                if published_at < cutoff:
                    continue

                canonical = normalize_url(url)
                if not canonical or canonical in seen_canonical:
                    continue
                if history.has_been_sent(canonical):
                    continue

                seen_canonical.add(canonical)
                collected.append(
                    Article(
                        source_name=source.name,
                        category=source.category,
                        title=title,
                        url=url,
                        canonical_url=canonical,
                        published_at=published_at,
                        summary=_extract_entry_summary(entry),
                    )
                )
                added_for_source += 1

            logger.info(
                "Fuente '%s': %d artículos nuevos dentro de los últimos %d días.",
                source.name,
                added_for_source,
                lookback_days,
            )

    balanced = _balance_articles_by_source(collected, max_total=max_total_articles)

    # Asigna IDs deterministas (A1, A2, ...) que Gemini usará como única referencia.
    for index, article in enumerate(balanced, start=1):
        article.id = f"A{index}"

    return balanced

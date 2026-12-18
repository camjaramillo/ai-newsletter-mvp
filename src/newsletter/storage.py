"""Persistencia ligera del historial para evitar repetir noticias entre semanas."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from newsletter.models import NewsletterIssue

TRACKING_QUERY_PREFIXES = ("utm_",)
TRACKING_QUERY_KEYS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
    "s",
}


def normalize_url(url: str) -> str:
    """Normaliza una URL eliminando parámetros de seguimiento y barras finales."""
    raw = url.strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower() or "https"
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parts.path.rstrip("/") or "/"
    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not any(k.lower().startswith(p) for p in TRACKING_QUERY_PREFIXES)
        and k.lower() not in TRACKING_QUERY_KEYS
    ]
    filtered_query.sort()
    query = urlencode(filtered_query)
    return urlunsplit((scheme, netloc, path, query, ""))


class HistoryStore:
    """Gestiona data/history.json para deduplicar artículos ya enviados."""

    def __init__(self, path: Path, max_sent_urls: int = 1000) -> None:
        self.path = path
        self.max_sent_urls = max_sent_urls
        self._data: dict[str, Any] = {"sent_urls": {}, "issues": []}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            self._data["sent_urls"] = dict(loaded.get("sent_urls", {}))
            self._data["issues"] = list(loaded.get("issues", []))

    def has_been_sent(self, url: str) -> bool:
        """Indica si una URL (normalizada) ya fue enviada en una edición previa."""
        canonical = normalize_url(url)
        return canonical in self._data["sent_urls"]

    @property
    def sent_count(self) -> int:
        return len(self._data["sent_urls"])

    def record_issue(self, issue: NewsletterIssue) -> None:
        """Registra en memoria los artículos enviados de una edición."""
        now_iso = datetime.now(timezone.utc).isoformat()
        sent_urls: dict[str, Any] = self._data["sent_urls"]

        for ref in issue.used_articles:
            canonical = normalize_url(ref.url)
            if canonical:
                sent_urls[canonical] = {
                    "url": ref.url,
                    "title": ref.title,
                    "source_name": ref.source_name,
                    "sent_at": now_iso,
                }

        # Recorta entradas más antiguas si se excede el límite configurado.
        if len(sent_urls) > self.max_sent_urls:
            ordered = sorted(
                sent_urls.items(),
                key=lambda item: item[1].get("sent_at", ""),
            )
            self._data["sent_urls"] = dict(ordered[-self.max_sent_urls :])

        self._data["issues"].append(
            {
                "issue_date": issue.issue_date,
                "subject": issue.subject,
                "sent_at": now_iso,
                "article_count": len(issue.used_articles),
            }
        )
        # Mantiene registro compacto de las últimas 200 ediciones.
        self._data["issues"] = self._data["issues"][-200:]

    def save(self) -> None:
        """Guarda el historial en disco de forma ordenada y legible."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2, sort_keys=False)
            fh.write("\n")

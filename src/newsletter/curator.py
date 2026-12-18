"""Curaduría editorial con Google Gemini (SDK google-genai) y verificación factual estricta."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from newsletter.models import (
    Article,
    CuratedNewsletterDraft,
    HighlightItem,
    MainTopic,
    NewsletterIssue,
    SourceReference,
)

logger = logging.getLogger(__name__)

SPANISH_MONTHS = {
    1: "enero",
    2: "febrero",
    3: "marzo",
    4: "abril",
    5: "mayo",
    6: "junio",
    7: "julio",
    8: "agosto",
    9: "septiembre",
    10: "octubre",
    11: "noviembre",
    12: "diciembre",
}

SYSTEM_INSTRUCTION = """Eres el editor de una newsletter semanal de inteligencia artificial en español pensada para aprendizaje personal y criterio práctico (~3 minutos de lectura).

Reglas editoriales y de rigor factual (OBLIGATORIAS):
1. Escribe siempre en español claro, directo y educativo. Evita el humo, el clickbait y las exageraciones.
2. RIGOR FACTUAL ABSOLUTO: Utiliza ÚNICAMENTE información, hechos, cifras y lanzamientos presentes en los artículos suministrados. No inventes datos, benchmarks, precios, fechas ni nombres que no aparezcan en el material entregado.
3. NUNCA escribas ni inventes URLs. Referencia las fuentes EXCLUSIVAMENTE mediante sus IDs exactos (por ejemplo: A1, A4).
4. Elige 1 tema principal con mayor impacto técnico o práctico real (puede apoyarse en 1 a 3 artículos relacionados) y explícalo en tres bloques concretos:
   - what_happened: qué ocurrió exactamente.
   - why_it_matters: por qué es relevante para quienes construyen o trabajan con IA.
   - how_to_apply: cómo aprovecharlo o qué criterio práctico llevarse esta semana.
5. Selecciona entre 2 y 4 enlaces adicionales (highlights) que NO repitan los IDs del tema principal y prioricen variedad de fuentes y temas (lanzamientos, herramientas open source, investigaciones aplicadas, guías).
6. Si un artículo trae un resumen breve, sé prudente: resume solo lo confirmado y no extrapoles detalles no mencionados.
"""


def format_spanish_date(dt: datetime) -> str:
    """Formatea una fecha legible en español, ej: '17 de diciembre de 2026'."""
    month_name = SPANISH_MONTHS[dt.month]
    return f"{dt.day} de {month_name} de {dt.year}"


def build_curation_prompt(articles: list[Article], lookback_days: int) -> str:
    """Construye el catálogo numerado de fuentes reales para Gemini."""
    lines = [
        f"A continuación tienes {len(articles)} artículos reales publicados en los últimos {lookback_days} días.",
        "Selecciona lo más valioso para una lectura semanal de ~3 minutos y responde estrictamente con el esquema JSON solicitado.",
        "",
        "=== ARTÍCULOS DISPONIBLES ===",
    ]
    for article in articles:
        date_str = article.published_at.strftime("%Y-%m-%d")
        summary_text = article.summary or "(Sin extracto en el feed; apóyate solo en el titular y la fuente)."
        lines.append(
            f"[{article.id}] Fuente: {article.source_name} | Categoría: {article.category} | Fecha: {date_str}\n"
            f"Título: {article.title}\n"
            f"Extracto: {summary_text}\n"
        )
    return "\n".join(lines)


def resolve_verified_issue(
    draft: CuratedNewsletterDraft,
    articles: list[Article],
    newsletter_title: str,
    issue_datetime: datetime | None = None,
) -> NewsletterIssue:
    """Convierte el borrador de Gemini en una edición verificada con URLs 100% reales.

    Cualquier ID inexistente es rechazado o descartado para impedir enlaces inventados.
    """
    articles_by_id = {article.id: article for article in articles}
    used_articles_by_id: dict[str, SourceReference] = {}

    def to_ref(article: Article) -> SourceReference:
        ref = SourceReference(
            title=article.title,
            url=article.url,
            source_name=article.source_name,
            published_at=article.published_at,
        )
        used_articles_by_id[article.id] = ref
        return ref

    # 1. Resolver fuentes del tema principal (solo IDs reales y sin duplicados).
    main_sources: list[SourceReference] = []
    seen_main_ids: set[str] = set()
    for raw_id in draft.main_topic.source_ids:
        clean_id = raw_id.strip().upper()
        if clean_id in seen_main_ids:
            continue
        article = articles_by_id.get(clean_id)
        if article is None:
            logger.warning(
                "Gemini devolvió un source_id inexistente en el tema principal: %r (ignorado)",
                raw_id,
            )
            continue
        seen_main_ids.add(clean_id)
        main_sources.append(to_ref(article))

    if not main_sources:
        raise ValueError(
            "La respuesta de Gemini no referenció ningún ID de artículo válido para el tema principal."
        )

    # 2. Resolver enlaces comentados (solo IDs reales, sin repetir IDs ya usados).
    verified_highlights: list[HighlightItem] = []
    seen_highlight_ids: set[str] = set(seen_main_ids)
    for item in draft.highlights:
        clean_id = item.source_id.strip().upper()
        if clean_id in seen_highlight_ids:
            logger.warning(
                "Highlight duplicado o ya usado en el tema principal (%s); omitido.",
                clean_id,
            )
            continue
        article = articles_by_id.get(clean_id)
        if article is None:
            logger.warning(
                "Gemini devolvió un source_id inexistente en highlights: %r (ignorado)",
                item.source_id,
            )
            continue
        seen_highlight_ids.add(clean_id)
        verified_highlights.append(
            HighlightItem(
                tag=item.tag.strip(),
                headline=item.headline.strip(),
                commentary=item.commentary.strip(),
                source=to_ref(article),
            )
        )

    if not verified_highlights:
        raise ValueError(
            "La respuesta de Gemini no referenció ningún ID de artículo válido para los enlaces destacados."
        )

    dt = issue_datetime or datetime.now(timezone.utc)
    return NewsletterIssue(
        newsletter_title=newsletter_title,
        issue_date=format_spanish_date(dt),
        reading_time_minutes=3,
        subject=draft.subject.strip(),
        preheader=draft.preheader.strip(),
        intro=draft.intro.strip(),
        main_topic=MainTopic(
            title=draft.main_topic.title.strip(),
            what_happened=draft.main_topic.what_happened.strip(),
            why_it_matters=draft.main_topic.why_it_matters.strip(),
            how_to_apply=draft.main_topic.how_to_apply.strip(),
            sources=main_sources,
        ),
        highlights=verified_highlights,
        closing_thought=draft.closing_thought.strip(),
        used_articles=list(used_articles_by_id.values()),
        total_candidates_reviewed=len(articles),
    )


class GeminiCurator:
    """Genera la edición semanal usando el SDK oficial google-genai."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise ValueError(
                "Falta GEMINI_API_KEY. Configúrala en .env (local) o en GitHub Secrets."
            )
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.max_retries = max_retries

    def curate(
        self,
        articles: list[Article],
        newsletter_title: str,
        lookback_days: int = 7,
    ) -> NewsletterIssue:
        """Envía los artículos reales a Gemini y devuelve una edición verificada."""
        if len(articles) < 3:
            raise ValueError(
                f"Se requieren al menos 3 artículos recientes para curar una edición (disponibles: {len(articles)})."
            )

        prompt = build_curation_prompt(articles, lookback_days=lookback_days)
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                logger.info(
                    "Consultando Gemini (%s) con %d artículos candidatos (intento %d/%d)...",
                    self.model,
                    len(articles),
                    attempt,
                    self.max_retries,
                )
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        temperature=0.3,
                        response_mime_type="application/json",
                        response_schema=CuratedNewsletterDraft,
                    ),
                )

                if response.parsed is not None and isinstance(
                    response.parsed, CuratedNewsletterDraft
                ):
                    draft = response.parsed
                elif response.text:
                    draft = CuratedNewsletterDraft.model_validate_json(response.text)
                else:
                    raise RuntimeError("Gemini devolvió una respuesta vacía.")

                return resolve_verified_issue(
                    draft=draft,
                    articles=articles,
                    newsletter_title=newsletter_title,
                )

            except genai_errors.ClientError as exc:
                # 429 (rate limit) sí merece reintento; otros 4xx (ej. 404 modelo inválido o 401/403) fallan de inmediato.
                last_error = exc
                status_code = getattr(exc, "code", None)
                if status_code == 429 and attempt < self.max_retries:
                    wait_seconds = 2**attempt
                    logger.warning(
                        "Límite de tasa en Gemini (intento %d/%d): %s. Reintentando en %ds...",
                        attempt,
                        self.max_retries,
                        exc,
                        wait_seconds,
                    )
                    time.sleep(wait_seconds)
                else:
                    break
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    wait_seconds = 2**attempt
                    logger.warning(
                        "Error al consultar Gemini (intento %d/%d): %s. Reintentando en %ds...",
                        attempt,
                        self.max_retries,
                        exc,
                        wait_seconds,
                    )
                    time.sleep(wait_seconds)
                else:
                    break

        raise RuntimeError(
            f"No se pudo generar la newsletter tras {self.max_retries} intentos: {last_error}"
        ) from last_error

"""Pruebas unitarias para el pipeline de la newsletter (rigor factual, historial, renderizado y preview)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from newsletter.curator import resolve_verified_issue
from newsletter.delivery.preview import PreviewChannel
from newsletter.fetcher import clean_html_summary
from newsletter.models import (
    Article,
    CuratedNewsletterDraft,
    HighlightDraft,
    MainTopicDraft,
)
from newsletter.renderer import NewsletterRenderer
from newsletter.storage import HistoryStore, normalize_url


def _sample_articles() -> list[Article]:
    now = datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)
    return [
        Article(
            id="A1",
            source_name="OpenAI News",
            category="Laboratorios",
            title="Nuevo avance en razonamiento eficiente",
            url="https://openai.com/news/reasoning-efficiency/?utm_source=rss",
            canonical_url="https://openai.com/news/reasoning-efficiency",
            published_at=now,
            summary="Resumen verificado del anuncio de OpenAI.",
        ),
        Article(
            id="A2",
            source_name="Hugging Face Blog",
            category="Open Source",
            title="Guía práctica de evaluación de agentes abiertos",
            url="https://huggingface.co/blog/agent-evals",
            canonical_url="https://huggingface.co/blog/agent-evals",
            published_at=now,
            summary="Metodología reproducible para evaluar agentes.",
        ),
        Article(
            id="A3",
            source_name="Simon Willison's Weblog",
            category="Ingeniería y Práctica",
            title="Patrones útiles para salidas estructuradas con LLMs",
            url="https://simonwillison.net/2026/Dec/14/structured-outputs/",
            canonical_url="https://simonwillison.net/2026/Dec/14/structured-outputs",
            published_at=now,
            summary="Notas técnicas sobre validación con Pydantic.",
        ),
    ]


def test_normalize_url_strips_tracking_and_trailing_slash() -> None:
    url1 = "https://www.Example.com/post/ai/?utm_source=rss&utm_medium=feed&id=42/"
    url2 = "https://example.com/post/ai?id=42/"
    assert normalize_url(url1) == normalize_url(url2)
    assert "utm_source" not in normalize_url(url1)


def test_clean_html_summary_removes_tags_and_entities() -> None:
    raw = "<p>Hola &amp; <strong>mundo</strong> de <em>IA</em>.</p>"
    assert clean_html_summary(raw) == "Hola & mundo de IA."


def test_resolve_verified_issue_blocks_hallucinated_ids_and_preserves_real_urls() -> None:
    articles = _sample_articles()
    draft = CuratedNewsletterDraft(
        subject="Razonamiento eficiente y evaluación de agentes",
        preheader="Lo más práctico de esta semana en IA.",
        intro="Esta semana el foco estuvo en eficiencia y evaluación reproducible.",
        main_topic=MainTopicDraft(
            title="Razonamiento más eficiente en modelos modernos",
            source_ids=["A1", "A999"],  # A999 es inexistente y debe ser descartado
            what_happened="Se publicó una mejora orientada a eficiencia de razonamiento.",
            why_it_matters="Reduce costo y latencia en flujos complejos.",
            how_to_apply="Evalúa tareas de varios pasos midiendo costo por resultado.",
        ),
        highlights=[
            HighlightDraft(
                source_id="A2",
                tag="Open Source",
                headline="Evaluación reproducible de agentes",
                commentary="Presenta métricas claras para comparar agentes reales.",
            ),
            HighlightDraft(
                source_id="A3",
                tag="Ingeniería",
                headline="Salidas estructuradas fiables",
                commentary="Explica cómo validar respuestas con esquemas estrictos.",
            ),
            HighlightDraft(
                source_id="A404",  # Inexistente: debe ignorarse sin romper
                tag="Inventado",
                headline="Enlace alucinado",
                commentary="No debería aparecer en la edición final.",
            ),
        ],
        closing_thought="Mide antes de automatizar: una buena evaluación ahorra semanas.",
    )

    issue = resolve_verified_issue(
        draft=draft,
        articles=articles,
        newsletter_title="Radar Semanal de IA",
        issue_datetime=datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc),
    )

    assert len(issue.main_topic.sources) == 1
    assert issue.main_topic.sources[0].url == articles[0].url
    assert len(issue.highlights) == 2
    assert {h.source.url for h in issue.highlights} == {articles[1].url, articles[2].url}
    assert issue.issue_date == "17 de diciembre de 2026"


def test_resolve_verified_issue_raises_when_main_topic_has_no_valid_source() -> None:
    articles = _sample_articles()
    draft = CuratedNewsletterDraft(
        subject="Prueba",
        preheader="Preheader",
        intro="Intro",
        main_topic=MainTopicDraft(
            title="Tema",
            source_ids=["A999"],
            what_happened="A",
            why_it_matters="B",
            how_to_apply="C",
        ),
        highlights=[
            HighlightDraft(source_id="A2", tag="Tag", headline="H1", commentary="C1"),
            HighlightDraft(source_id="A3", tag="Tag", headline="H2", commentary="C2"),
        ],
        closing_thought="Cierre",
    )

    with pytest.raises(ValueError, match="tema principal"):
        resolve_verified_issue(draft=draft, articles=articles, newsletter_title="Test")


def test_history_store_deduplicates_across_runs(tmp_path: Path) -> None:
    history_file = tmp_path / "history.json"
    store = HistoryStore(history_file)
    articles = _sample_articles()

    draft = CuratedNewsletterDraft(
        subject="Edición de prueba",
        preheader="Resumen",
        intro="Intro",
        main_topic=MainTopicDraft(
            title="Tema",
            source_ids=["A1"],
            what_happened="A",
            why_it_matters="B",
            how_to_apply="C",
        ),
        highlights=[
            HighlightDraft(source_id="A2", tag="Open Source", headline="H1", commentary="C1"),
            HighlightDraft(source_id="A3", tag="Práctica", headline="H2", commentary="C2"),
        ],
        closing_thought="Cierre",
    )
    issue = resolve_verified_issue(draft, articles, "Radar Semanal de IA")

    assert not store.has_been_sent(articles[0].url)
    store.record_issue(issue)
    store.save()

    reloaded = HistoryStore(history_file)
    assert reloaded.has_been_sent("https://openai.com/news/reasoning-efficiency/")
    assert reloaded.has_been_sent("https://huggingface.co/blog/agent-evals?utm_source=test")
    assert not reloaded.has_been_sent("https://example.com/otra-noticia")


def test_renderer_and_preview_channel_do_not_require_history_write(tmp_path: Path) -> None:
    templates_dir = Path(__file__).resolve().parents[1] / "templates"
    renderer = NewsletterRenderer(templates_dir=templates_dir)
    articles = _sample_articles()

    draft = CuratedNewsletterDraft(
        subject="Edición de vista previa",
        preheader="Vista previa limpia",
        intro="Resumen breve de prueba.",
        main_topic=MainTopicDraft(
            title="Tema principal de prueba",
            source_ids=["A1"],
            what_happened="Hecho concreto.",
            why_it_matters="Importancia clara.",
            how_to_apply="Aplicación directa.",
        ),
        highlights=[
            HighlightDraft(source_id="A2", tag="Open Source", headline="Recurso 1", commentary="Comentario 1."),
            HighlightDraft(source_id="A3", tag="Guía", headline="Recurso 2", commentary="Comentario 2."),
        ],
        closing_thought="Reflexión final.",
    )
    issue = resolve_verified_issue(draft, articles, "Radar Semanal de IA")

    html = renderer.render_html(issue)
    text = renderer.render_plain_text(issue)

    assert "Tema principal de prueba" in html
    assert articles[0].url in html
    assert articles[1].url in html
    assert "Radar Semanal de IA" in html
    assert "TEMA PRINCIPAL: Tema principal de prueba" in text

    preview = PreviewChannel(output_dir=tmp_path / "out", open_browser=False)
    result = preview.send(issue=issue, html_body=html, text_body=text)

    assert result.should_record_history is False
    assert (tmp_path / "out" / "preview.html").exists()
    assert (tmp_path / "out" / "preview.txt").exists()

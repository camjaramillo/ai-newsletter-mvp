"""Modelos de datos y esquemas estructurados para la newsletter."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SourceConfig(BaseModel):
    """Definición de una fuente RSS/Atom editable en config/sources.yaml."""

    name: str
    url: str
    category: str = "General IA"
    enabled: bool = True
    max_items: int = Field(default=6, ge=1, le=25)


class Article(BaseModel):
    """Artículo real extraído de un feed RSS/Atom."""

    id: str = ""
    source_name: str
    category: str
    title: str
    url: str
    canonical_url: str
    published_at: datetime
    summary: str = ""


# --- Esquemas de salida estructurada para Gemini (sin URLs generadas por el modelo) ---


class MainTopicDraft(BaseModel):
    """Borrador del tema principal generado por Gemini, referenciando solo IDs reales."""

    title: str = Field(description="Titular claro, específico y sin exageraciones en español.")
    source_ids: list[str] = Field(
        min_length=1,
        max_length=3,
        description="Lista de IDs exactos (ej. ['A1']) de los artículos fuente usados.",
    )
    what_happened: str = Field(
        description="Qué pasó exactamente, basado únicamente en los hechos de las fuentes (2-4 frases)."
    )
    why_it_matters: str = Field(
        description="Por qué importa en el ecosistema de IA o el trabajo técnico/estratégico (2-4 frases)."
    )
    how_to_apply: str = Field(
        description="Cómo aplicarlo o qué criterio práctico llevarse esta semana (2-3 frases concretas)."
    )


class HighlightDraft(BaseModel):
    """Borrador de un enlace comentado generado por Gemini."""

    source_id: str = Field(
        description="ID exacto de un artículo real (ej. 'A4') distinto al tema principal."
    )
    tag: str = Field(
        description="Etiqueta corta de 1-2 palabras (ej. 'Modelos', 'Open Source', 'Agentes', 'Guía')."
    )
    headline: str = Field(description="Título claro y directo en español.")
    commentary: str = Field(
        description="Resumen práctico en 2-3 frases explicando qué aporta y por qué vale la pena leerlo."
    )


class CuratedNewsletterDraft(BaseModel):
    """Estructura completa que Gemini debe devolver en JSON válido."""

    subject: str = Field(
        description="Asunto de correo atractivo y sobrio en español (máximo 68 caracteres)."
    )
    preheader: str = Field(
        description="Texto breve de vista previa para Gmail (máximo 110 caracteres)."
    )
    intro: str = Field(
        description="Introducción de 2 frases en español con el pulso de la semana."
    )
    main_topic: MainTopicDraft
    highlights: list[HighlightDraft] = Field(
        min_length=2,
        max_length=4,
        description="Entre 2 y 4 enlaces relevantes adicionales comentados.",
    )
    closing_thought: str = Field(
        description="Cierre breve de 1-2 frases con una reflexión práctica para la semana."
    )


# --- Modelos finales verificados (con URLs resueltas exclusivamente desde las fuentes) ---


class SourceReference(BaseModel):
    """Referencia verificada a una fuente real."""

    title: str
    url: str
    source_name: str
    published_at: datetime


class MainTopic(BaseModel):
    """Tema principal listo para renderizar."""

    title: str
    what_happened: str
    why_it_matters: str
    how_to_apply: str
    sources: list[SourceReference]


class HighlightItem(BaseModel):
    """Enlace comentado listo para renderizar."""

    tag: str
    headline: str
    commentary: str
    source: SourceReference


class NewsletterIssue(BaseModel):
    """Edición final verificada lista para renderizar y entregar."""

    newsletter_title: str
    issue_date: str
    reading_time_minutes: int = 3
    subject: str
    preheader: str
    intro: str
    main_topic: MainTopic
    highlights: list[HighlightItem]
    closing_thought: str
    used_articles: list[SourceReference]
    total_candidates_reviewed: Optional[int] = None

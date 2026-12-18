"""Renderizado de la newsletter a HTML (responsive con estilos inline) y texto plano."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from newsletter.models import NewsletterIssue


class NewsletterRenderer:
    """Renderiza una edición verificada en HTML y versión de respaldo en texto plano."""

    def __init__(self, templates_dir: Path) -> None:
        self.env = Environment(
            loader=FileSystemLoader(str(templates_dir)),
            autoescape=select_autoescape(["html", "xml", "j2"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def render_html(self, issue: NewsletterIssue) -> str:
        """Renderiza la plantilla HTML optimizada para Gmail en móvil y escritorio."""
        template = self.env.get_template("newsletter.html.j2")
        return template.render(issue=issue)

    def render_plain_text(self, issue: NewsletterIssue) -> str:
        """Genera una versión en texto plano para clientes de correo sin HTML."""
        lines = [
            f"{issue.newsletter_title.upper()} — {issue.issue_date}",
            f"Lectura estimada: ~{issue.reading_time_minutes} min",
            "",
            issue.intro,
            "",
            "=" * 60,
            f"TEMA PRINCIPAL: {issue.main_topic.title}",
            "=" * 60,
            "",
            f"Qué pasó:\n{issue.main_topic.what_happened}",
            "",
            f"Por qué importa:\n{issue.main_topic.why_it_matters}",
            "",
            f"Cómo se aplica:\n{issue.main_topic.how_to_apply}",
            "",
            "Fuentes:",
        ]
        for ref in issue.main_topic.sources:
            lines.append(f"- {ref.title} ({ref.source_name}): {ref.url}")

        lines.extend(
            [
                "",
                "=" * 60,
                "ENLACES COMENTADOS DE LA SEMANA",
                "=" * 60,
                "",
            ]
        )
        for item in issue.highlights:
            lines.extend(
                [
                    f"[{item.tag}] {item.headline}",
                    item.commentary,
                    f"Fuente ({item.source.source_name}): {item.source.url}",
                    "",
                ]
            )

        lines.extend(
            [
                "-" * 60,
                issue.closing_thought,
                "",
                "Generado automáticamente a partir de fuentes verificadas.",
            ]
        )
        return "\n".join(lines)

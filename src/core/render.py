"""Rendering pipeline from Markdown to HTML/PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from markdown_it import MarkdownIt

from . import config, schema, templating


def _load_css(css_paths: Iterable[str]) -> str:
    styles = []
    for path in css_paths:
        css_path = Path(path)
        if css_path.exists():
            styles.append(css_path.read_text(encoding="utf-8"))
    return "\n".join(styles)


def md_to_html(markdown: str, css_paths: Optional[Iterable[str]] = None) -> str:
    """Convert Markdown to HTML and embed CSS."""
    parser = MarkdownIt("commonmark").enable("table").enable("strikethrough")
    body = parser.render(markdown)
    css = _load_css(css_paths or [])
    html = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        "<meta charset='utf-8'/>",
        "<title>CV Preview</title>",
    ]
    if css:
        html.append("<style>")
        html.append(css)
        html.append("</style>")
    html.extend(
        [
            "</head>",
            "<body>",
            body,
            "</body>",
            "</html>",
        ]
    )
    return "\n".join(html)


def html_to_pdf(
    html: str,
    output_path: str | Path,
    engine: str = "weasyprint",
    stylesheets: Optional[Iterable[str]] = None,
) -> None:
    """Render HTML to PDF using the specified engine."""
    output = Path(output_path)
    engine = engine.lower()
    if engine == "weasyprint":
        try:
            from weasyprint import CSS, HTML
        except ImportError as exc:
            raise RuntimeError(
                "WeasyPrint no está instalado. Instala dependencias del sistema."
            ) from exc
        html_doc = HTML(string=html, base_url=".")
        css_objects = []
        for stylesheet in stylesheets or []:
            path = Path(stylesheet)
            if path.exists():
                css_objects.append(CSS(filename=str(path)))
        html_doc.write_pdf(str(output), stylesheets=css_objects)
    elif engine == "pandoc":
        try:
            import pypandoc
        except ImportError as exc:
            raise RuntimeError(
                "pypandoc no está disponible. Instala pandoc o cambia PDF_ENGINE."
            ) from exc
        pypandoc.convert_text(
            html,
            "pdf",
            format="html",
            outputfile=str(output),
        )
    else:
        raise ValueError(f"Motor PDF no soportado: {engine}")


def render_pdf_from_profile(
    profile: schema.CandidateProfile,
    template_name: str,
    output_pdf_path: str | Path,
    css_paths: Optional[Iterable[str]] = None,
    pdf_engine: Optional[str] = None,
) -> str:
    """Render markdown+PDF for a profile. Returns markdown content."""
    markdown = templating.render_markdown(profile, template_name)
    html = md_to_html(markdown, css_paths=css_paths)
    engine_to_use = pdf_engine or config.get_settings().pdf_engine
    html_to_pdf(
        html,
        output_pdf_path,
        engine=engine_to_use,
        stylesheets=css_paths,
    )
    return markdown

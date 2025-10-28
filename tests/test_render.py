import tempfile
from pathlib import Path

import pytest

from core import render


def test_md_to_html_basic():
    html = render.md_to_html("# Hola", css_paths=[])
    assert "<h1>Hola</h1>" in html


def test_html_to_pdf_with_weasyprint(tmp_path):
    try:
        pytest.importorskip("weasyprint")
    except OSError:
        pytest.skip("WeasyPrint system dependencies not available")
    output_path = tmp_path / "sample.pdf"
    render.html_to_pdf(
        "<p>Hola mundo</p>",
        output_path,
        engine="weasyprint",
        stylesheets=[],
    )
    assert output_path.exists()
    assert output_path.stat().st_size > 0

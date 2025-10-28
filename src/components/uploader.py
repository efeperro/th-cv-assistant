"""Source ingestion uploader component."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Dict, Tuple

import streamlit as st


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    try:
        from pdfminer.high_level import extract_text
    except ImportError:
        st.warning("Instala pdfminer.six para procesar PDFs.")
        return ""

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(file_bytes)
        tmp.flush()
        return extract_text(tmp.name)


def _extract_text_from_docx(file_bytes: bytes) -> str:
    try:
        import docx2txt
    except ImportError:
        st.warning("Instala docx2txt para procesar DOCX.")
        return ""
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
        tmp.write(file_bytes)
        tmp.flush()
        return docx2txt.process(tmp.name)


def _extract_text(uploaded_file) -> Tuple[str, str]:
    file_bytes = uploaded_file.read()
    name = uploaded_file.name
    suffix = Path(name).suffix.lower()
    if suffix in {".txt", ".md"}:
        return name, file_bytes.decode("utf-8", errors="ignore")
    if suffix == ".pdf":
        return name, _extract_text_from_pdf(file_bytes)
    if suffix in {".docx", ".doc"}:
        return name, _extract_text_from_docx(file_bytes)
    # Fallback to binary decode attempt
    return name, file_bytes.decode("utf-8", errors="ignore")


def render_uploader() -> Dict[str, str]:
    """Render file uploader and return dict of source texts."""
    st.subheader("Fuentes del candidato")
    st.caption("Arrastra CVs anteriores, export de LinkedIn, notas o transcripciones.")
    uploaded_files = st.file_uploader(
        "Selecciona archivos",
        type=["pdf", "txt", "md", "doc", "docx"],
        accept_multiple_files=True,
    )
    st.session_state.setdefault("candidate_sources", {})
    sources = st.session_state["candidate_sources"]

    if uploaded_files:
        for uploaded in uploaded_files:
            name, text = _extract_text(uploaded)
            if text.strip():
                sources[name] = text
            else:
                st.warning(f"No se pudo extraer texto de {name}.")
        st.session_state["candidate_sources"] = sources

    notes = st.text_area(
        "Notas rápidas del consultor",
        value=str(st.session_state.get("candidate_notes", "")),
        height=150,
    )
    st.session_state["candidate_notes"] = notes
    if notes.strip():
        sources["consultant_notes.txt"] = notes

    if sources:
        st.success(f"{len(sources)} fuente(s) disponible(s).")
        with st.expander("Previsualizar fuentes", expanded=False):
            for name, text in sources.items():
                st.markdown(f"**{name}**")
                st.code(text[:800] + ("..." if len(text) > 800 else ""))
    else:
        st.info("Sube al menos una fuente para empezar.")

    return sources

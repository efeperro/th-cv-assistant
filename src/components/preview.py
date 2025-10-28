"""HTML preview and PDF download component."""

from __future__ import annotations

from typing import Optional

import streamlit as st
from streamlit.components.v1 import html as html_component


def render_preview(
    html: str,
    pdf_bytes: Optional[bytes],
    pdf_filename: str,
) -> None:
    st.subheader("Previsualización del CV")
    if html:
        html_component(html, height=700, scrolling=True)
    else:
        st.info("Genera Markdown para ver la previsualización.")
    if pdf_bytes:
        st.download_button(
            "Descargar PDF",
            data=pdf_bytes,
            file_name=pdf_filename,
            mime="application/pdf",
            use_container_width=True,
        )

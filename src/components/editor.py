"""Markdown editor component for final adjustments."""

from __future__ import annotations

import streamlit as st

from core import templating


def render_editor() -> str:
    templates = templating.list_templates()
    if not templates:
        st.error("No se encontraron plantillas Markdown.")
        return ""
    st.session_state.setdefault("selected_template", templates[0]["name"])
    st.session_state.setdefault("markdown_editor_content", "")
    st.session_state.setdefault(
        "markdown_editor_textarea",
        st.session_state["markdown_editor_content"],
    )

    editor_value = st.text_area(
        "Markdown final (editable por humano)",
        height=500,
        key="markdown_editor_textarea",
    )
    st.session_state["markdown_editor_content"] = editor_value

    return editor_value

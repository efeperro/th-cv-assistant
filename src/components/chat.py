"""Streamlit chat interface for consultant interaction."""

from __future__ import annotations

from typing import Dict, Optional

import streamlit as st


def _render_history() -> None:
    history = st.session_state.setdefault("chat_history", [])
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])


def render_chat() -> Optional[str]:
    """Render chat interface and return last quick action triggered."""
    st.subheader("Chat con el asistente")
    st.caption(
        "Mantén la conversación sobre el candidato actual. "
        "El asistente no inventará datos; recuerda validar antes de exportar."
    )

    _render_history()

    prompt = st.chat_input("Escribe tu mensaje o pega información relevante")
    if prompt:
        history = st.session_state.setdefault("chat_history", [])
        history.append({"role": "user", "content": prompt})
        # Placeholder assistant response
        assistant_reply = (
            "Mensaje recibido. Usa los botones rápidos para generar o refinar el perfil."
        )
        history.append({"role": "assistant", "content": assistant_reply})
        st.session_state["chat_history"] = history
        with st.chat_message("assistant"):
            st.markdown(assistant_reply)

    col1, col2, col3 = st.columns(3)
    action = None
    if col1.button("Generar perfil preliminar", use_container_width=True):
        action = "generate_profile"
    if col2.button("Refinar summary", use_container_width=True):
        action = "refine_summary"
    if col3.button("Reescribir logros", use_container_width=True):
        action = "rewrite_achievements"

    if action:
        st.session_state["chat_last_action"] = action
    return st.session_state.get("chat_last_action")

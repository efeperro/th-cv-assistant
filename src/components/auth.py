"""Lightweight authentication placeholder for Streamlit UI."""

from __future__ import annotations

import streamlit as st

from core import config, metrics_logger, utils


def ensure_session_defaults() -> None:
    settings = config.get_settings()
    st.session_state.setdefault("org_name", settings.org_name)
    st.session_state.setdefault("user_email", None)
    st.session_state.setdefault("authenticated", False)


def render_sidebar_login() -> str | None:
    """Render login form in the sidebar and return authenticated email."""
    ensure_session_defaults()
    st.sidebar.header("Acceso")

    if st.session_state.get("authenticated"):
        email = st.session_state.get("user_email")
        st.sidebar.success(f"Sesión iniciada como {email}")
        if st.sidebar.button("Cerrar sesión", use_container_width=True):
            st.session_state["authenticated"] = False
            st.session_state["user_email"] = None
        return email

    with st.sidebar.form("login_form", clear_on_submit=False):
        email = st.text_input(
            "Email corporativo",
            value=st.session_state.get("user_email") or "",
            placeholder="consultor@talenthackers.io",
        ).strip()
        submitted = st.form_submit_button("Iniciar sesión", use_container_width=True)
        if submitted:
            if "@" not in email:
                st.sidebar.error("Introduce un email válido.")
            else:
                st.session_state["user_email"] = email.lower()
                st.session_state["authenticated"] = True
                metrics_logger.log_event(
                    consultant_email=utils.hash_identifier(email),
                    candidate_name="N/A",
                    action="login",
                    details={"email_hash": utils.hash_identifier(email)},
                )
                st.rerun()
    return None

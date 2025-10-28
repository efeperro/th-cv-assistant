"""Metrics dashboard component."""

from __future__ import annotations

import streamlit as st

from core import metrics_logger


def render_metrics_panel() -> None:
    st.subheader("Métricas")
    data = metrics_logger.get_dashboard_metrics()

    col1, col2 = st.columns(2)
    col1.metric("CVs generados", data["total_cvs"])
    col2.metric(
        "Tiempo ahorrado (min)",
        f"{data['time_saved_minutes']:.1f}",
    )

    st.markdown("**Plantillas más usadas**")
    if data["top_templates"]:
        for item in data["top_templates"]:
            st.write(f"- {item['template']}: {item['count']} CVs")
    else:
        st.info("Aún no hay CVs generados.")

    st.markdown("**Actividad reciente**")
    for event in data["recent_events"]:
        st.write(
            f"{event['timestamp']} · {event['consultant']} · "
            f"{event['candidate']} → {event['action']}"
        )

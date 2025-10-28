"""Streamlit entrypoint for TH CV Assistant."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List, Optional

import streamlit as st

from components import editor, metrics as metrics_component, uploader
from core import (
    config,
    llm,
    metrics_logger,
    normalize,
    parsing,
    render,
    schema,
    storage,
    templating,
    utils,
)


CSS_PATHS = [
    str(Path(__file__).resolve().parent / "templates" / "style" / "cv_style.css"),
    str(Path(__file__).resolve().parent / "templates" / "style" / "pdf_page.css"),
]


def _get_storage_backend():
    settings = config.get_settings()
    backend_key = f"storage_{settings.storage_backend}"
    if backend_key not in st.session_state:
        if settings.storage_backend == "local":
            st.session_state[backend_key] = storage.create_storage(
                "local", root_path=settings.local_storage_path
            )
        elif settings.storage_backend == "s3":
            st.session_state[backend_key] = storage.create_storage(
                "s3",
                bucket=settings.s3_bucket_name,
                prefix=settings.s3_prefix,
            )
        else:
            raise ValueError("Backend de almacenamiento no soportado.")
    return st.session_state[backend_key]


def _categorize_sources(sources: Dict[str, str]) -> Dict[str, Optional[str]]:
    legacy: Optional[str] = None
    linkedin: Optional[str] = None
    notes_parts: list[str] = []

    for name, text in sources.items():
        lower_name = name.lower()
        if "linkedin" in lower_name:
            linkedin = text
        elif "cv" in lower_name or "curriculum" in lower_name:
            legacy = text
        else:
            notes_parts.append(text)

    manual_notes = st.session_state.get("candidate_notes")
    if manual_notes:
        notes_parts.append(manual_notes)

    combined_notes = "\n\n".join(part.strip() for part in notes_parts if part and part.strip()) or None

    return {
        "legacy_cv": legacy,
        "linkedin_export": linkedin,
        "notes": combined_notes,
    }


def _persist_outputs(
    candidate_slug: str,
    consultant_email: str,
    template_name: str,
    profile: schema.CandidateProfile,
    markdown: str,
    html: str,
    pdf_bytes: bytes,
    sources: Dict[str, str],
    llm_usage: Dict,
    elapsed_seconds: float,
) -> None:
    storage_backend = _get_storage_backend()
    settings = config.get_settings()
    timestamp = utils.timestamp_slug()
    date_prefix = utils.now_utc().strftime("%Y/%m/%d")
    base_path = f"{settings.s3_prefix if settings.storage_backend == 's3' else ''}{date_prefix}/{consultant_email}/{candidate_slug}"
    markdown_path = f"{base_path}/cv_{timestamp}.md"
    pdf_path = f"{base_path}/cv_{timestamp}.pdf"
    metadata_path = f"{base_path}/metadata_{timestamp}.json"
    sources_prefix = f"{base_path}/sources_{timestamp}"

    storage_backend.save_text(markdown_path, markdown)
    storage_backend.save_bytes(pdf_path, pdf_bytes)
    metadata = {
        "template": template_name,
        "timestamp": timestamp,
        "consultant": consultant_email,
        "candidate_slug": candidate_slug,
        "llm_usage": llm_usage,
        "profile": profile.model_dump_public(),
        "elapsed_seconds": elapsed_seconds,
        "pdf_engine": settings.pdf_engine,
    }
    storage_backend.save_text(
        metadata_path, json.dumps(metadata, ensure_ascii=False, indent=2)
    )
    for name, text in sources.items():
        storage_backend.save_text(f"{sources_prefix}/{name}", text)


def _hash_identity(value: str) -> str:
    return utils.hash_identifier(value) if value else "anon"


def _display_privacy_banner():
    st.sidebar.warning(
        "No introducir datos sensibles sin consentimiento del candidato."
    )


def _sidebar_candidate_selector() -> Optional[str]:
    candidates = st.session_state.setdefault("candidates", {})
    current = st.session_state.get("current_candidate")

    st.sidebar.markdown("### Candidato actual")
    options = list(candidates.keys())
    if options:
        selected = st.sidebar.selectbox(
            "Selecciona un candidato",
            options=options,
            index=options.index(current) if current in options else 0,
            format_func=lambda slug: candidates[slug]["name"],
        )
    else:
        selected = None

    with st.sidebar.expander("Nuevo candidato"):
        new_name = st.text_input("Nombre completo", key="new_candidate_name")
        if st.button("Crear candidato", use_container_width=True):
            if not new_name.strip():
                st.warning("Introduce un nombre para crear el candidato.")
            else:
                slug = utils.slugify(new_name)
                empty_profile = schema.empty_profile()
                candidates[slug] = {
                    "name": new_name.strip(),
                    "profile": empty_profile,
                    "profile_json": empty_profile.model_dump_public(),
                    "sources": {},
                    "notes": "",
                    "markdown": "",
                    "html": "",
                    "pdf_bytes": None,
                    "llm_usage": [],
                    "workflow_started": time.time(),
                    "locked_fields": [],
                    "source_diffs": {},
                }
                st.session_state["candidates"] = candidates
                st.session_state["current_candidate"] = slug
                st.session_state["markdown_editor_content"] = ""
                st.session_state["candidate_sources"] = {}
                st.session_state["candidate_notes"] = ""
                metrics_logger.log_event(
                    consultant_email=_hash_identity(
                        st.session_state.get("user_email", "")
                    ),
                    candidate_name=_hash_identity(new_name),
                    action="candidate_created",
                    details={},
                )
                st.rerun()

    if selected:
        st.session_state["current_candidate"] = selected
        return selected
    return None


def _sidebar_template_selector() -> str:
    templates = templating.list_templates()
    if not templates:
        st.sidebar.error("No hay plantillas disponibles.")
        return "classic"
    display_map = {item["display_name"]: item["name"] for item in templates}
    default = st.session_state.get("selected_template", templates[0]["name"])
    reverse_map = {v: k for k, v in display_map.items()}
    default_display = reverse_map.get(default, next(iter(display_map)))
    selected_display = st.sidebar.selectbox(
        "Plantilla",
        options=list(display_map.keys()),
        index=list(display_map.keys()).index(default_display),
    )
    template_name = display_map[selected_display]
    st.session_state["selected_template"] = template_name
    return template_name


def _generate_profile(
    candidate_state: dict,
    template_name: str,
    user_email: str,
) -> None:
    sources = candidate_state.get("sources", {})
    source_bundle = _categorize_sources(sources)
    combined_sources = {
        key: value
        for key, value in source_bundle.items()
        if value and value.strip()
    }

    parsed_profiles: List[schema.CandidateProfile] = []
    usage_records: List[Dict] = []

    def _profile_is_incomplete(agent_profile: schema.CandidateProfile) -> bool:
        return not agent_profile.experience or not agent_profile.education

    try:
        agent_profile, usage_extract = llm.agent_generate_profile(combined_sources)
        if usage_extract:
            usage_extract.setdefault("action", "agent_generate_profile")
            usage_records.append(usage_extract)

        agent_profile, usage_refine = llm.agent_refine_profile(agent_profile, combined_sources)
        if usage_refine:
            usage_refine.setdefault("action", "agent_refine_profile")
            usage_records.append(usage_refine)

        agent_profile = llm.agent_validate_profile(agent_profile, combined_sources)
        parsed_profiles = [agent_profile]

        if _profile_is_incomplete(agent_profile):
            heuristics_profiles, heuristics_usage = parsing.parse_sources(**source_bundle)
            if heuristics_usage:
                usage_records.extend(heuristics_usage)
            if heuristics_profiles:
                parsed_profiles.extend(heuristics_profiles)
    except Exception as exc:  # Fallback to heuristics
        parsed_profiles, parsing_usage = parsing.parse_sources(**source_bundle)
        if parsing_usage:
            usage_records.extend(parsing_usage)
        if not parsed_profiles:
            st.error("No se pudo generar un perfil con la información disponible. Añade más detalles e inténtalo de nuevo.")
            return

    if usage_records:
        candidate_state.setdefault("llm_usage", []).extend(usage_records)

    locked_fields = set(candidate_state.get("locked_fields", []))
    profile, diffs = normalize.merge_sources(
        parsed_profiles,
        existing_profile=candidate_state.get("profile"),
        locked_fields=locked_fields,
    )
    candidate_state["source_diffs"] = diffs
    candidate_state["profile"] = profile
    candidate_state["profile_json"] = profile.model_dump_public()
    metrics_logger.log_event(
        consultant_email=_hash_identity(user_email),
        candidate_name=_hash_identity(candidate_state["name"]),
        action="profile_generated",
        details={
            "sources": [prof.source for prof in parsed_profiles if prof.source],
            "locked_fields": sorted(list(locked_fields)),
        },
    )
    candidate_state["workflow_started"] = time.time()
    markdown = templating.render_markdown(profile, template_name)
    candidate_state["markdown"] = markdown
    st.session_state["markdown_editor_content"] = markdown
    st.session_state["markdown_editor_textarea"] = markdown
    st.session_state["markdown_editor_sync"] = True
    candidate_state["html"] = render.md_to_html(markdown, css_paths=CSS_PATHS)
    candidate_state["pdf_bytes"] = None
    candidate_state["last_template"] = template_name
    st.success("Perfil preliminar generado. Revisa y edita en la pestaña Markdown.")

def main() -> None:
    st.set_page_config(
        page_title="TH CV Assistant",
        page_icon="🧭",
        layout="wide",
    )
    settings = config.get_settings()
    _display_privacy_banner()
    user_email = "agent@talenthackers.io"

    current_candidate_slug = _sidebar_candidate_selector()
    template_name = _sidebar_template_selector()

    if not current_candidate_slug:
        st.info("Crea un candidato desde la barra lateral para comenzar.")
        return

    candidates = st.session_state["candidates"]
    candidate_state = candidates[current_candidate_slug]
    candidate_state.setdefault("llm_usage", [])
    candidate_state.setdefault("locked_fields", [])
    candidate_state.setdefault("source_diffs", {})

    st.title(f"TH CV Assistant · {settings.org_name}")
    st.caption("Asistente conversacional para acelerar la generación de CVs.")

    # Synchronize session state for components
    st.session_state["candidate_sources"] = candidate_state.get("sources", {})
    st.session_state["candidate_notes"] = candidate_state.get("notes", "")

    sync_required = st.session_state.pop("markdown_editor_sync", False)
    prev_candidate = st.session_state.get("markdown_editor_candidate")
    if prev_candidate != current_candidate_slug:
        st.session_state["markdown_editor_candidate"] = current_candidate_slug
        sync_required = True

    current_markdown = candidate_state.get(
        "markdown", st.session_state.get("markdown_editor_content", "")
    )
    st.session_state.setdefault("markdown_editor_content", current_markdown)
    if "markdown_editor_textarea" not in st.session_state:
        st.session_state["markdown_editor_textarea"] = current_markdown

    if sync_required:
        st.session_state["markdown_editor_content"] = current_markdown
        st.session_state["markdown_editor_textarea"] = current_markdown

    (
        tab_sources,
        tab_profile,
        tab_markdown,
        tab_metrics,
    ) = st.tabs(
        [
            "Fuentes",
            "Perfil JSON",
            "Markdown",
            "Métricas",
        ]
    )

    with tab_sources:
        sources = uploader.render_uploader()
        candidate_state["sources"] = sources
        candidate_state["notes"] = st.session_state.get("candidate_notes", "")
        generate_clicked = st.button(
            "Generar perfil preliminar",
            use_container_width=True,
            type="primary",
        )
        if generate_clicked:
            if not sources:
                st.warning("Sube al menos una fuente antes de generar el perfil.")
            else:
                _generate_profile(candidate_state, template_name, user_email)

    # Update JSON view
    with tab_profile:
        st.markdown("### Perfil unificado")
        if candidate_state.get("profile_json"):
            st.json(candidate_state["profile_json"])
        else:
            st.info("Genera el perfil preliminar para ver el JSON.")
        if candidate_state.get("profile"):
            uncertainties = candidate_state["profile"].uncertainties
            if uncertainties:
                st.warning(
                    "Campos a revisar:\n"
                    + "\n".join(f"- {k}: {v}" for k, v in uncertainties.items())
                )

        available_lock_fields = (
            normalize.TOP_LEVEL_FIELDS
            + [f"skills.{field}" for field in normalize.SKILL_FIELDS]
            + ["experience", "education"]
        )
        locked_default = sorted(list(candidate_state.get("locked_fields", [])))
        selected_locks = st.multiselect(
            "Bloquear campos para futuras iteraciones",
            options=available_lock_fields,
            default=locked_default,
        )
        candidate_state["locked_fields"] = list(selected_locks)

        source_diffs = candidate_state.get("source_diffs", {})
        if source_diffs:
            with st.expander("Comparativa de fuentes", expanded=False):
                for field_path, mapping in source_diffs.items():
                    st.markdown(f"**{field_path}**")
                    for source_name, value in mapping.items():
                        display_value = value if value else "—"
                        st.write(f"- {source_name}: {display_value}")

    with tab_markdown:
        markdown_value = editor.render_editor()
        candidate_state["markdown"] = markdown_value

        col_editor, col_preview = st.columns(2, gap="large")

        with col_editor:
            if markdown_value.strip():
                st.download_button(
                    "Exportar Markdown",
                    data=markdown_value.encode("utf-8"),
                    file_name=f"{current_candidate_slug}.md",
                    mime="text/markdown",
                    use_container_width=True,
                )
                st.button(
                    "Exportar a PDF (próximamente)",
                    disabled=True,
                    use_container_width=True,
                )
            else:
                st.info("Genera un perfil preliminar para editar y exportar el Markdown.")

        with col_preview:
            if markdown_value.strip():
                candidate_state["html"] = render.md_to_html(
                    markdown_value, css_paths=CSS_PATHS
                )
                preview_html = candidate_state["html"].replace(
                    "<body>", "<body style='background-color:#ffffff;'>"
                )
                st.markdown("**Vista previa**")
                st.components.v1.html(
                    preview_html,
                    height=720,
                    scrolling=True,
                )
            else:
                st.info("La vista previa aparecerá aquí tras generar contenido.")

    with tab_metrics:
        metrics_component.render_metrics_panel()

    # Update state in session
    candidates[current_candidate_slug] = candidate_state
    st.session_state["candidates"] = candidates


if __name__ == "__main__":
    main()

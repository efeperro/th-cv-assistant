"""Jinja2 template helpers for rendering candidate profiles."""

from __future__ import annotations

from pathlib import Path
import ast
import re
from typing import Dict, List, Optional, Tuple

from jinja2 import Environment, FileSystemLoader, TemplateNotFound

from . import schema, utils


TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def _get_environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["fallback"] = lambda value, default="—": value or default
    return env


def list_templates() -> List[Dict[str, str]]:
    """Return available template names and file paths."""
    templates = []
    for template_path in TEMPLATES_DIR.glob("cv_template_*.md"):
        name = template_path.stem.replace("cv_template_", "")
        templates.append(
            {
                "name": name,
                "path": str(template_path),
                "display_name": name.replace("_", " ").title(),
            }
        )
    templates.sort(key=lambda item: item["name"])
    return templates


LANGUAGE_KEY_PATTERN = re.compile(r"(?:language|idioma)[:=]\s*([^,\}\]]+)", re.IGNORECASE)
LEVEL_KEY_PATTERN = re.compile(r"(?:level|nivel)[:=]\s*([^,\}\]]+)", re.IGNORECASE)


def _translate_language_level(text: str) -> str:
    replacements = {
        "Native": "Nativo",
        "Native or Bilingual": "Nativo o Bilingüe",
        "Full Professional": "Profesional",
        "Professional": "Profesional",
        "Limited Working": "Intermedio",
        "Elementary": "Básico",
        "Fluent": "Fluido",
        "Beginner": "Principiante",
        "Advanced": "Avanzado",
    }
    for eng, esp in replacements.items():
        text = re.sub(fr"\b{eng}\b", esp, text, flags=re.IGNORECASE)
    return text


def _extract_language_pairs(text: str) -> List[Tuple[Optional[str], Optional[str]]]:
    languages = LANGUAGE_KEY_PATTERN.findall(text)
    levels = LEVEL_KEY_PATTERN.findall(text)
    pairs: List[Tuple[Optional[str], Optional[str]]] = []
    if languages:
        for idx, lang in enumerate(languages):
            level = levels[idx] if idx < len(levels) else None
            pairs.append((utils.clean_string(lang), utils.clean_string(level)))
    return pairs


def _format_languages(value) -> str:
    if value is None or value == "—":
        return "—"
    formatted: List[str] = []

    def _append(lang: Optional[str], level: Optional[str]) -> None:
        if not lang:
            return
        entry = lang
        if level:
            entry += f" ({_translate_language_level(level)})"
        formatted.append(entry)

    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                _append(item.get("language") or item.get("idioma"), item.get("level") or item.get("nivel"))
            else:
                pairs = _extract_language_pairs(str(item))
                if pairs:
                    for pair in pairs:
                        _append(*pair)
                else:
                    _append(utils.clean_string(str(item)), None)
    else:
        text = str(value)
        pairs = _extract_language_pairs(text)
        if pairs:
            for pair in pairs:
                _append(*pair)
        else:
            cleaned = text.replace("[", "").replace("]", "").replace("Idioma:", "")
            cleaned = _translate_language_level(cleaned)
            return utils.clean_string(cleaned) or "—"

    if not formatted:
        return "—"
    return ", ".join(dict.fromkeys(formatted))


def _format_value(value):
    if value is None:
        return "—"
    if isinstance(value, list):
        if value and all(isinstance(item, dict) and ("language" in item or "idioma" in item) for item in value):
            return _format_languages(value)
        items = [utils.clean_string(str(item)) or "" for item in value]
        items = [item for item in items if item]
        if not items:
            return "—"
        joined = ", ".join(items)
        return _translate_language_level(joined)
    if isinstance(value, dict):
        parts = []
        for key, val in value.items():
            formatted = _format_value(val)
            if formatted and formatted != "—":
                parts.append(f"{key.replace('_', ' ').title()}: {formatted}")
        return ", ".join(parts) if parts else "—"
    text = utils.normalize_multiline(str(value)) or "—"
    if text.startswith("[") and text.endswith("]"):
        text = text.strip("[]")
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            parsed = ast.literal_eval(stripped)
            return _format_value(parsed)
        except Exception:  # pragma: no cover
            pass
    text = text.replace("'", "")
    return _translate_language_level(text) or "—"


def _profile_to_context(profile: schema.CandidateProfile) -> Dict:
    data = profile.model_dump_public()
    for field in ["name", "location", "phone", "email", "linkedin", "github"]:
        data[field] = _format_value(data.get(field))
    data["summary"] = _format_value(data.get("summary"))
    data["languages_detail"] = _translate_language_level(utils.normalize_multiline(data.get("languages_detail")) or "—")
    data["additional_info"] = _format_value(data.get("additional_info"))
    data["compensation"] = _format_value(data.get("compensation"))
    data["availability"] = _format_value(data.get("availability"))
    data["summary_hints"] = _format_value(data.get("summary_hints"))
    skills = data.get("skills") or {}
    skills["languages"] = _format_languages(profile.skills.languages)
    skills["tools"] = _format_value(profile.skills.tools)
    skills["certifications"] = _format_value(profile.skills.certifications)
    data["skills"] = skills

    info_items: List[Dict[str, str]] = []
    seen: Set[Tuple[str, str]] = set()

    def add_item(label: str, value: Optional[str]) -> None:
        if not value:
            return
        text_value = utils.normalize_multiline(str(value))
        if not text_value:
            return
        text_value = text_value.replace("{", "").replace("}", "").strip()
        if text_value in {"—", "TODO", "TODO: ...", "TODO:"}:
            return
        key = (label, text_value)
        if key in seen:
            return
        seen.add(key)
        info_items.append({"label": label, "value": text_value})

    add_item("Habilidades técnicas", skills.get("tools"))
    add_item("Certificaciones", skills.get("certifications"))
    add_item("Idiomas", skills.get("languages"))
    add_item("Detalle de idiomas", data.get("languages_detail"))

    extra = profile.additional_info
    if isinstance(extra, dict):
        for key, val in extra.items():
            key_lower = key.lower()
            if key_lower in {"skills", "languages", "education", "experience", "compensation", "availability"}:
                continue
            add_item(key.replace("_", " ").title(), _format_value(val))
    elif isinstance(extra, list):
        for entry in extra:
            add_item("Extra", _format_value(entry))
    else:
        extra_text = utils.normalize_multiline(extra) if extra else None
        if extra_text:
            for line in extra_text.splitlines():
                add_item("Extra", line)

    data["additional_info_items"] = info_items
    return data


def render_markdown(
    profile: schema.CandidateProfile, template_name: str
) -> str:
    """Render markdown for a profile using the selected template."""
    env = _get_environment()
    template_filename = f"cv_template_{template_name}.md"
    try:
        template = env.get_template(template_filename)
    except TemplateNotFound as exc:
        raise ValueError(f"Plantilla '{template_name}' no encontrada.") from exc

    context = _profile_to_context(profile)
    markdown = template.render(**context)
    # Remove double blank lines caused by empty loops
    markdown = "\n".join([line.rstrip() for line in markdown.splitlines()])
    while "\n\n\n" in markdown:
        markdown = markdown.replace("\n\n\n", "\n\n")
    return markdown.strip()

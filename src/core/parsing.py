"""Source parsing orchestrated with deterministic preprocessing and LLM extraction."""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Tuple

from pydantic import ValidationError

from . import llm, preprocess, schema, utils


EMAIL_REGEX = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
PHONE_REGEX = re.compile(
    r"(\+?\d{1,3}[\s\-]?)?(\(?\d{2,3}\)?[\s\-]?)?\d{3,4}[\s\-]?\d{3,4}"
)
LINKEDIN_REGEX = re.compile(
    r"(https?://)?(www\.)?linkedin\.com/[^\s]+", re.IGNORECASE
)
GITHUB_REGEX = re.compile(
    r"(https?://)?(www\.)?github\.com/[^\s]+", re.IGNORECASE
)


def _find_span(text: str, value: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
    if not text or not value:
        return None, None
    idx = text.lower().find(value.lower())
    if idx == -1:
        return None, None
    return idx, idx + len(value)


def _add_provenance_entry(
    container: Dict[str, List[schema.FieldProvenance]],
    field_path: str,
    source: str,
    text: str,
    value: Optional[str],
    base_conf: float,
) -> None:
    start, end = _find_span(text, value)
    provenance = schema.FieldProvenance(
        source=source,
        start_char=start,
        end_char=end,
        confidence=base_conf,
    )
    container.setdefault(field_path, []).append(provenance)


def _extract_contact_info(text: str, source: str, base_conf: float) -> Tuple[Dict[str, str], Dict[str, List[schema.FieldProvenance]]]:
    info: Dict[str, str] = {}
    provenance: Dict[str, List[schema.FieldProvenance]] = {}

    match = EMAIL_REGEX.search(text)
    if match:
        value = match.group(0)
        info["email"] = value
        _add_provenance_entry(provenance, "email", source, text, value, base_conf)

    match = PHONE_REGEX.search(text)
    if match:
        value = match.group(0)
        info["phone"] = value
        _add_provenance_entry(provenance, "phone", source, text, value, base_conf)

    match = LINKEDIN_REGEX.search(text)
    if match:
        value = match.group(0)
        info["linkedin"] = value
        _add_provenance_entry(provenance, "linkedin", source, text, value, base_conf)

    match = GITHUB_REGEX.search(text)
    if match:
        value = match.group(0)
        info["github"] = value
        _add_provenance_entry(provenance, "github", source, text, value, base_conf)

    location_match = re.search(
        r"(?:ubicad[oa] en|based in|resid[ea] en)\s+([^\n,]+(?:,[^\n]+)?)",
        text,
        re.IGNORECASE,
    )
    if location_match:
        value = utils.clean_string(location_match.group(1))
        if value:
            info["location"] = value
            _add_provenance_entry(provenance, "location", source, text, value, base_conf)

    return info, provenance


def _parse_experience_block(text: str) -> List[Dict]:
    entries: List[Dict] = []
    chunks = re.split(r"\n{2,}", text.strip())
    for chunk in chunks:
        lines = [line.strip("•- ") for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue
        header = lines[0]
        role = company = None
        if " at " in header.lower():
            parts = re.split(r"\bat\b", header, flags=re.IGNORECASE)
            role = utils.clean_string(parts[0])
            company = utils.clean_string(parts[1]) if len(parts) > 1 else None
        elif " - " in header:
            parts = header.split(" - ", 1)
            role = utils.clean_string(parts[0])
            company = utils.clean_string(parts[1])
        else:
            role = utils.clean_string(header)

        date_match = re.search(
            r"(\w+\s+\d{4}|\d{4})\s*[-–]\s*(Present|\w+\s+\d{4}|\d{4})",
            chunk,
            re.IGNORECASE,
        )
        start_date = end_date = None
        if date_match:
            start_date = utils.parse_date(date_match.group(1))
            end_date = utils.parse_date(date_match.group(2))

        achievements = [
            utils.normalize_multiline(line)
            for line in lines[1:]
            if len(line.split()) > 2
        ]
        achievements = [line for line in achievements if line]

        entries.append(
            {
                "role": role,
                "company": company,
                "start_date": start_date,
                "end_date": end_date,
                "achievements": achievements or ["TODO: Añadir logros medibles."],
            }
        )
    return entries


def _parse_education_block(text: str) -> List[Dict]:
    entries: List[Dict] = []
    chunks = re.split(r"\n{2,}", text.strip())
    for chunk in chunks:
        lines = [line.strip("•- ") for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue
        degree = utils.clean_string(lines[0])
        institution = utils.clean_string(lines[1]) if len(lines) > 1 else None
        description = utils.normalize_multiline(" ".join(lines[2:])) if len(lines) > 2 else None
        start_date = None
        end_year = utils.parse_year(chunk)
        range_match = re.search(
            r"(19|20)\d{2}\s*[-–]\s*(\d{4}|Present|Actual)",
            chunk,
            re.IGNORECASE,
        )
        if range_match:
            parts = re.split(r"[-–]", range_match.group(0))
            if parts:
                start_date = utils.parse_date(parts[0].strip())
            if len(parts) > 1:
                end_year = utils.parse_year(parts[1].strip())
        entries.append(
            {
                "degree": degree,
                "institution": institution,
                "start_date": start_date,
                "description": description,
                "year_end": end_year,
            }
        )
    return entries


def parse_notes(text: str) -> Tuple[Dict, Optional[Dict]]:
    if not text or not text.strip():
        return {"source": "notes", "uncertainties": {"notes": "Notas vacías."}}, None

    result: Dict = {"source": "notes"}
    matches = re.findall(r"^(\w[\w ]+):\s*(.+)$", text, flags=re.MULTILINE)
    summary_hints: List[str] = []
    transcript_insights: List[Dict] = []
    achievements: List[str] = []

    for key, value in matches:
        key_lower = key.lower()
        value_clean = utils.normalize_multiline(value)
        if not value_clean:
            continue
        if "summary" in key_lower or "resumen" in key_lower:
            result.setdefault("summary_hints", "")
            summary_hints.append(value_clean)
        elif "skill" in key_lower or "competencia" in key_lower:
            result.setdefault("skills", {})["tools"] = value_clean
        elif "idioma" in key_lower:
            result["languages_detail"] = value_clean
        elif "compens" in key_lower:
            result["compensation"] = value_clean
        elif "dispon" in key_lower or "availability" in key_lower:
            result["availability"] = value_clean
        else:
            summary_hints.append(value_clean)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        candidate_match = re.match(r"^(candidato|candidate)[^:]*:(.*)$", line, re.IGNORECASE)
        if candidate_match:
            content = utils.normalize_multiline(candidate_match.group(2))
            if content:
                transcript_insights.append({"speaker": "candidate", "detail": content})
                if len(content.split()) > 6:
                    achievements.append(content)
        elif "%" in line or "logr" in line.lower():
            achievements.append(line)

    if achievements:
        result.setdefault("experience", []).append({"achievements": achievements})
    if transcript_insights:
        result["transcript_insights"] = transcript_insights
    if summary_hints and "summary" not in result:
        result["summary_hints"] = utils.normalize_multiline(" ".join(summary_hints))

    return result, None


def _fallback_profile_from_text(source: str, text: str) -> schema.CandidateProfile:
    base_conf = schema.base_confidence_for_source(source)
    result: Dict = {
        "source": source,
        "education": [],
        "experience": [],
        "skills": {},
        "uncertainties": {},
        "provenance": {},
        "confidence": {},
    }

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines:
        result["name"] = utils.clean_string(lines[0])
        if result["name"]:
            _add_provenance_entry(result["provenance"], "name", source, text, result["name"], base_conf)
            result["confidence"]["name"] = base_conf

    contact_info, contact_provenance = _extract_contact_info(text, source, base_conf)
    result.update(contact_info)
    for key, prov in contact_provenance.items():
        result["provenance"][key] = prov
        result["confidence"][key] = base_conf

    sections = re.split(r"\n(?=[A-ZÁÉÍÓÚÜÑ]{3,}[^\n]*\n)", text)
    summary_text = None
    experience_section = None
    education_section = None
    for section in sections:
        lower = section.lower()
        if any(label in lower for label in ["summary", "perfil", "resumen"]):
            summary_text = section
        elif any(label in lower for label in ["experience", "experiencia"]):
            experience_section = section
        elif any(label in lower for label in ["education", "formación", "studies"]):
            education_section = section

    if summary_text:
        summary = utils.normalize_multiline(summary_text)
        result["summary"] = summary
        _add_provenance_entry(result["provenance"], "summary", source, text, summary, base_conf)
        result["confidence"]["summary"] = base_conf

    if experience_section:
        experience_entries = _parse_experience_block(experience_section)
        result["experience"] = experience_entries
        for idx, entry in enumerate(experience_entries):
            for field_key in ["role", "company", "start_date", "end_date"]:
                value = entry.get(field_key)
                field_path = f"experience[{idx}].{field_key}"
                _add_provenance_entry(result["provenance"], field_path, source, text, value, base_conf)
            for ach_idx, achievement in enumerate(entry.get("achievements", [])):
                field_path = f"experience[{idx}].achievements[{ach_idx}]"
                _add_provenance_entry(result["provenance"], field_path, source, text, achievement, base_conf)
        result["confidence"]["experience"] = base_conf
    else:
        result["uncertainties"]["experience"] = "No se detectó experiencia en la fuente."

    if education_section:
        education_entries = _parse_education_block(education_section)
        result["education"] = education_entries
        for idx, entry in enumerate(education_entries):
            for field_key in ["degree", "institution", "description"]:
                value = entry.get(field_key)
                field_path = f"education[{idx}].{field_key}"
                _add_provenance_entry(result["provenance"], field_path, source, text, value, base_conf)
        result["confidence"]["education"] = base_conf
    else:
        result["uncertainties"]["education"] = "No se detectó formación en la fuente."

    skills_match = re.search(r"\bSkills\b(.+)", text, re.IGNORECASE | re.DOTALL)
    if skills_match:
        tools = utils.normalize_multiline(skills_match.group(1))
        if tools:
            result.setdefault("skills", {})["tools"] = tools
            _add_provenance_entry(result["provenance"], "skills.tools", source, text, tools, base_conf)
            result["confidence"]["skills.tools"] = base_conf

    profile = schema.CandidateProfile.model_validate(result)
    profile.ensure_baseline_uncertainties()
    return profile


def _apply_llm_with_repair(
    source_name: str,
    text: str,
) -> Tuple[Optional[schema.CandidateProfile], Optional[Dict]]:
    attempts = 0
    errors: Optional[List[Dict]] = None
    last_usage: Optional[Dict] = None
    while attempts < 2:
        payload, usage = llm.parse_source_text(source_name, text, validation_errors=errors)
        last_usage = usage
        if isinstance(payload, dict) and payload.get("error"):
            return None, usage
        try:
            profile = schema.CandidateProfile.model_validate(payload)
            profile.source = source_name
            profile.ensure_baseline_uncertainties()
            return profile, usage
        except ValidationError as exc:
            errors = exc.errors()
            attempts += 1
    return None, last_usage


def _parse_single_source(source_name: str, raw_text: Optional[str]) -> Tuple[Optional[schema.CandidateProfile], Optional[Dict]]:
    if not raw_text:
        return None, None
    clean_text, _ = preprocess.preprocess_source_text(source_name, raw_text)
    if not clean_text:
        return None, None

    if source_name == "notes":
        notes_payload, _ = parse_notes(clean_text)
        try:
            profile = schema.CandidateProfile.model_validate(notes_payload)
            profile.source = source_name
            return profile, None
        except ValidationError:
            pass

    profile, usage = _apply_llm_with_repair(source_name, clean_text)
    if profile:
        return profile, usage

    fallback_profile = _fallback_profile_from_text(source_name, clean_text)
    return fallback_profile, usage


def parse_sources(
    legacy_cv: str | None = None,
    linkedin_export: str | None = None,
    notes: str | None = None,
) -> Tuple[List[schema.CandidateProfile], List[Dict]]:
    """Parse available sources returning validated profiles plus LLM usage info."""

    parsed_profiles: List[schema.CandidateProfile] = []
    usage_records: List[Dict] = []

    for source_name, text in [
        ("legacy_cv", legacy_cv),
        ("linkedin", linkedin_export),
        ("notes", notes),
    ]:
        profile, usage = _parse_single_source(source_name, text)
        if profile:
            parsed_profiles.append(profile)
        if usage:
            usage_record = dict(usage)
            usage_record["action"] = f"parse_{source_name}"
            usage_records.append(usage_record)

    return parsed_profiles, usage_records

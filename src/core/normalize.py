"""Merge multiple source profiles into a unified candidate record."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import schema, utils


SOURCE_PRIORITY = {
    "legacy_cv": 0,
    "linkedin": 1,
    "notes": 2,
}

TOP_LEVEL_FIELDS = [
    "name",
    "location",
    "phone",
    "email",
    "linkedin",
    "github",
    "summary",
    "languages_detail",
    "additional_info",
    "summary_hints",
    "compensation",
    "availability",
]

SKILL_FIELDS = ["languages", "tools", "certifications"]


def _sort_profiles(profiles: Iterable[schema.CandidateProfile]) -> List[schema.CandidateProfile]:
    return sorted(
        profiles,
        key=lambda item: SOURCE_PRIORITY.get(item.source or "", 99),
    )


def _field_value(profile: schema.CandidateProfile, field: str):
    return getattr(profile, field, None)


def _confidence_from_source(profile: schema.CandidateProfile, field_path: str) -> float:
    if field_path in profile.confidence:
        return profile.confidence[field_path]
    if field_path.split(".")[0] in profile.confidence:
        return profile.confidence[field_path.split(".")[0]]
    return schema.base_confidence_for_source(profile.source)


def _merge_top_level_field(
    field: str,
    profiles: Sequence[schema.CandidateProfile],
    locked_fields: set[str],
    existing_profile: Optional[schema.CandidateProfile],
    diffs: Dict[str, Dict[str, str]],
    provenance: Dict[str, List[schema.FieldProvenance]],
    confidence: Dict[str, float],
) -> Optional[str]:
    field_path = field
    for profile in profiles:
        diffs.setdefault(field_path, {})[profile.source or "desconocido"] = (
            _field_value(profile, field) or ""
        )

    if field_path in locked_fields and existing_profile:
        value = _field_value(existing_profile, field)
        if value:
            provenance[field_path] = existing_profile.provenance.get(field_path, [])
            confidence[field_path] = existing_profile.confidence.get(field_path, 0.5)
        return value

    chosen_value = None
    chosen_profile: Optional[schema.CandidateProfile] = None
    supporting_sources = 0

    for profile in profiles:
        value = _field_value(profile, field)
        if not value:
            continue
        if chosen_value is None:
            chosen_value = value
            chosen_profile = profile
            supporting_sources = 1
        else:
            if utils.clean_string(value) == utils.clean_string(chosen_value):
                supporting_sources += 1
            else:
                # keep first according to priority
                continue

    if not chosen_value:
        return None

    source_conf = _confidence_from_source(chosen_profile, field_path) if chosen_profile else 0.5
    bonus = min(0.1 * (supporting_sources - 1), 0.2)
    confidence[field_path] = min(1.0, source_conf + bonus)
    provenance[field_path] = chosen_profile.provenance.get(field_path, []) if chosen_profile else []
    return chosen_value


def _merge_skills(
    profiles: Sequence[schema.CandidateProfile],
    locked_fields: set[str],
    existing_profile: Optional[schema.CandidateProfile],
    diffs: Dict[str, Dict[str, str]],
    provenance: Dict[str, List[schema.FieldProvenance]],
    confidence: Dict[str, float],
) -> schema.Skills:
    result = schema.Skills()
    for skill_field in SKILL_FIELDS:
        field_path = f"skills.{skill_field}"
        for profile in profiles:
            value = getattr(profile.skills, skill_field, None)
            diffs.setdefault(field_path, {})[profile.source or "desconocido"] = value or ""

        if field_path in locked_fields and existing_profile:
            locked_value = getattr(existing_profile.skills, skill_field, None)
            setattr(result, skill_field, locked_value)
            provenance[field_path] = existing_profile.provenance.get(field_path, [])
            confidence[field_path] = existing_profile.confidence.get(field_path, 0.5)
            continue

        chosen_value = None
        chosen_profile: Optional[schema.CandidateProfile] = None
        supporting_sources = 0

        for profile in profiles:
            value = getattr(profile.skills, skill_field, None)
            if not value:
                continue
            if chosen_value is None:
                chosen_value = value
                chosen_profile = profile
                supporting_sources = 1
            else:
                if utils.clean_string(value) == utils.clean_string(chosen_value):
                    supporting_sources += 1
                else:
                    continue

        setattr(result, skill_field, chosen_value)
        if chosen_profile and chosen_value:
            base_conf = _confidence_from_source(chosen_profile, field_path)
            bonus = min(0.1 * (supporting_sources - 1), 0.2)
            confidence[field_path] = min(1.0, base_conf + bonus)
            provenance[field_path] = chosen_profile.provenance.get(field_path, [])

    return result


def _dedupe_entries(
    profiles: Sequence[schema.CandidateProfile],
    entry_type: str,
) -> Tuple[List[Dict], Dict[str, List[schema.FieldProvenance]], Dict[str, float], Dict[str, Dict[str, str]]]:
    if entry_type == "experience":
        key_fields = ("role", "company", "start_date", "end_date")
        list_field = "achievements"
    else:
        key_fields = ("degree", "institution", "start_date", "year_end")
        list_field = None

    aggregated: Dict[Tuple, Dict] = {}
    order: List[Tuple] = []

    profiles_sorted = _sort_profiles(profiles)

    for profile in profiles_sorted:
        entries = getattr(profile, entry_type)
        for idx, item in enumerate(entries):
            key = tuple(getattr(item, field, None) for field in key_fields)
            record = aggregated.get(key)
            if record is None:
                record = {
                    "data": item.model_dump(exclude_none=True),
                    "provenance": defaultdict(list),
                    "sources": [],
                }
                aggregated[key] = record
                order.append(key)
            else:
                current = item.model_dump(exclude_none=True)
                for field_key, value in current.items():
                    if not value:
                        continue
                    if field_key == list_field and isinstance(value, list):
                        existing = record["data"].get(field_key, [])
                        record["data"][field_key] = utils.unique_everseen(existing + value)
                    else:
                        record["data"].setdefault(field_key, value)

            record["sources"].append(profile.source or "desconocido")

            prefix = f"{entry_type}[{idx}]"
            for field_key, prov_list in profile.provenance.items():
                if not field_key.startswith(prefix):
                    continue
                suffix = field_key[len(prefix) + 1 :]
                record["provenance"][suffix].extend(prov_list)

    final_entries: List[Dict] = []
    provenance: Dict[str, List[schema.FieldProvenance]] = {}
    confidence: Dict[str, float] = {}
    diffs: Dict[str, Dict[str, str]] = {}

    for position, key in enumerate(order):
        record = aggregated[key]
        data = record["data"]
        final_entries.append(data)

        field_prefix = f"{entry_type}[{position}]"
        diffs[field_prefix] = {}
        for source in record["sources"]:
            if entry_type == "experience":
                summary_value = utils.clean_string(
                    f"{data.get('role') or ''} @ {data.get('company') or ''}"
                ) or "(sin experiencia)"
            else:
                summary_value = utils.clean_string(
                    f"{data.get('degree') or ''} · {data.get('institution') or ''}"
                ) or "(sin estudios)"
            diffs[field_prefix][source] = summary_value

        for suffix, prov_list in record["provenance"].items():
            provenance[f"{field_prefix}.{suffix}"] = prov_list

        base_conf = schema.base_confidence_for_source(record["sources"][0] if record["sources"] else None)
        support_bonus = min(0.05 * (len(set(record["sources"])) - 1), 0.15)
        confidence[f"{field_prefix}"] = min(1.0, base_conf + support_bonus)

    return final_entries, provenance, confidence, diffs


def merge_sources(
    parsed_profiles: Iterable[schema.CandidateProfile],
    existing_profile: Optional[schema.CandidateProfile] = None,
    locked_fields: Optional[Iterable[str]] = None,
) -> Tuple[schema.CandidateProfile, Dict[str, Dict[str, str]]]:
    """Merge profiles respecting priority and returning source diffs."""
    profiles_sorted = _sort_profiles(parsed_profiles)
    if not profiles_sorted:
        return existing_profile or schema.empty_profile(), {}

    locked_fields_set = set(locked_fields or [])
    diffs: Dict[str, Dict[str, str]] = {}
    provenance: Dict[str, List[schema.FieldProvenance]] = {}
    confidence: Dict[str, float] = {}

    merged_data: Dict = {
        "education": [],
        "experience": [],
        "skills": schema.Skills(),
        "uncertainties": {},
        "provenance": {},
        "confidence": {},
        "transcript_insights": [],
    }

    for field in TOP_LEVEL_FIELDS:
        value = _merge_top_level_field(
            field,
            profiles_sorted,
            locked_fields_set,
            existing_profile,
            diffs,
            provenance,
            confidence,
        )
        if value:
            merged_data[field] = value

    merged_data["skills"] = _merge_skills(
        profiles_sorted,
        locked_fields_set,
        existing_profile,
        diffs,
        provenance,
        confidence,
    )

    experience_entries, exp_prov, exp_conf, exp_diffs = _dedupe_entries(profiles_sorted, "experience")
    education_entries, edu_prov, edu_conf, edu_diffs = _dedupe_entries(profiles_sorted, "education")

    merged_data["experience"] = experience_entries
    merged_data["education"] = education_entries

    for mapping in (exp_prov, edu_prov):
        for key, value in mapping.items():
            provenance.setdefault(key, []).extend(value)

    confidence.update(exp_conf)
    confidence.update(edu_conf)
    diffs.update(exp_diffs)
    diffs.update(edu_diffs)

    uncertainties: Dict[str, str] = {}
    summary_hints: List[str] = []
    transcript_insights: List[Dict[str, str]] = []
    for profile in profiles_sorted:
        uncertainties.update(profile.uncertainties)
        if profile.summary_hints:
            summary_hints.append(profile.summary_hints)
        if getattr(profile, "transcript_insights", None):
            transcript_insights.extend(profile.transcript_insights)
    merged_data["uncertainties"] = uncertainties
    merged_data["provenance"] = provenance
    merged_data["confidence"] = confidence
    if summary_hints:
        merged_data["summary_hints"] = utils.normalize_multiline(" ".join(summary_hints))
    if transcript_insights:
        merged_data["transcript_insights"] = transcript_insights

    merged_profile = schema.CandidateProfile.model_validate(merged_data)
    merged_profile.ensure_baseline_uncertainties()
    return merged_profile, diffs

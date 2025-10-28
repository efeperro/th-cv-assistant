"""Structured data models for candidate profiles with provenance tracking."""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from pydantic import BaseModel, Field, field_validator

from . import utils


BASE_CONFIDENCE_BY_SOURCE = {
    "legacy_cv": 0.9,
    "linkedin": 0.8,
    "notes": 0.6,
}


class FieldProvenance(BaseModel):
    source: str
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class Skills(BaseModel):
    languages: Optional[str] = None
    tools: Optional[str] = None
    certifications: Optional[str] = None

    @field_validator("languages", "tools", "certifications", mode="before")
    @classmethod
    def _clean_text(cls, value: Optional[str]) -> Optional[str]:
        return utils.clean_string(value)


class EducationEntry(BaseModel):
    degree: Optional[str] = None
    institution: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    year_end: Optional[int] = None
    description: Optional[str] = None

    @field_validator("degree", "institution", "location", mode="before")
    @classmethod
    def _clean_text(cls, value: Optional[str]) -> Optional[str]:
        return utils.clean_string(value)

    @field_validator("description", mode="before")
    @classmethod
    def _normalize_description(cls, value: Optional[str]) -> Optional[str]:
        return utils.normalize_multiline(value)

    @field_validator("start_date", mode="before")
    @classmethod
    def _parse_start_date(cls, value: Optional[str]) -> Optional[str]:
        return utils.parse_date(value)

    @field_validator("year_end", mode="before")
    @classmethod
    def _parse_year(cls, value: Optional[str | int]) -> Optional[int]:
        parsed = utils.parse_year(value)
        if parsed is not None and parsed < 1900:
            return None
        return parsed


class ExperienceEntry(BaseModel):
    role: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    achievements: List[str] = Field(default_factory=list)

    @field_validator("role", "company", "location", mode="before")
    @classmethod
    def _clean_text(cls, value: Optional[str]) -> Optional[str]:
        return utils.clean_string(value)

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def _parse_dates(cls, value: Optional[str]) -> Optional[str]:
        return utils.parse_date(value)

    @field_validator("achievements", mode="before")
    @classmethod
    def _normalize_achievements(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        cleaned = []
        for item in value:
            normalized = utils.normalize_multiline(str(item))
            if normalized:
                cleaned.append(normalized)
        return cleaned


class CandidateProfile(BaseModel):
    source: Optional[str] = None
    name: Optional[str] = None
    location: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    linkedin: Optional[str] = None
    github: Optional[str] = None
    summary: Optional[str] = None
    education: List[EducationEntry] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    skills: Skills = Field(default_factory=Skills)
    languages_detail: Optional[str] = None
    additional_info: Optional[str] = None
    summary_hints: Optional[str] = None
    transcript_insights: List[Dict[str, str]] = Field(default_factory=list)
    compensation: Optional[str] = None
    availability: Optional[str] = None
    uncertainties: Dict[str, str] = Field(default_factory=dict)
    provenance: Dict[str, List[FieldProvenance]] = Field(default_factory=dict)
    confidence: Dict[str, float] = Field(default_factory=dict)

    @field_validator(
        "name",
        "location",
        "phone",
        "email",
        "linkedin",
        "github",
        mode="before",
    )
    @classmethod
    def _clean_identity_fields(cls, value: Optional[str]) -> Optional[str]:
        return utils.clean_string(value)

    @field_validator("summary", "languages_detail", "additional_info", mode="before")
    @classmethod
    def _normalize_text(cls, value: Optional[str]) -> Optional[str]:
        return utils.normalize_multiline(value)

    def ensure_baseline_uncertainties(self) -> None:
        if not self.name:
            self.uncertainties.setdefault(
                "name", "Nombre no identificado. Revisar."
            )
        for idx, exp in enumerate(self.experience):
            if exp.start_date and exp.end_date:
                if exp.start_date != "Present" and exp.end_date != "Present":
                    if exp.start_date > exp.end_date:
                        self.uncertainties.setdefault(
                            f"experience[{idx}].dates",
                            "Fechas inconsistentes. Revisar.",
                        )
            if not exp.achievements:
                self.uncertainties.setdefault(
                    f"experience[{idx}].achievements",
                    "No se encontraron logros, añadir si aplica.",
                )

    def merge_uncertainties(self, other: Dict[str, str]) -> None:
        for key, value in other.items():
            self.uncertainties.setdefault(key, value)

    def update_provenance(
        self, field_path: str, provenance: List[FieldProvenance]
    ) -> None:
        if not provenance:
            return
        existing = self.provenance.setdefault(field_path, [])
        existing.extend(provenance)

    def set_confidence(self, field_path: str, value: float) -> None:
        self.confidence[field_path] = max(0.0, min(1.0, value))

    def model_dump_public(self) -> Dict:
        """Return dict excluding unset optional metadata."""
        return self.model_dump(exclude_none=True)

    @property
    def sources(self) -> Set[str]:
        prov_sources = {prov.source for provs in self.provenance.values() for prov in provs}
        if self.source:
            prov_sources.add(self.source)
        return prov_sources


def base_confidence_for_source(source: Optional[str]) -> float:
    if not source:
        return 0.5
    return BASE_CONFIDENCE_BY_SOURCE.get(source, 0.5)


def empty_profile() -> CandidateProfile:
    profile = CandidateProfile()
    profile.ensure_baseline_uncertainties()
    return profile

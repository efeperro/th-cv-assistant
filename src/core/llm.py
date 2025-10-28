"""LLM wrapper utilities for extracting and enriching candidate profiles."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from tenacity import RetryError, retry, stop_after_attempt, wait_exponential

from . import config, schema
from pydantic import ValidationError

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore


logger = logging.getLogger(__name__)


SYSTEM_PROMPT = (
    "Eres un asistente de Talent Hackers que ayuda a generar CVs. "
    "Responde siempre en español neutro, de forma concisa y profesional. "
    "Traduce al español cualquier contenido que llegue en otro idioma. "
    "Cuando la fuente esté en otro idioma, traduce al español sin perder significado. "
    "No inventes datos: cuando falte información responde con 'TODO: ...'. "
    "Si no puedes extraer información, devuelve el campo como null."
)


MODEL_PRICING_USD = {
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "gpt-4o": {"input": 0.005, "output": 0.015},
    "gpt-4.1-mini": {"input": 0.00015, "output": 0.0006},
}


@dataclass
class LLMCallResult:
    content: str
    tokens_input: Optional[int] = None
    tokens_output: Optional[int] = None
    cost_usd: Optional[float] = None


def _get_pricing(model: str) -> Tuple[float, float]:
    pricing = MODEL_PRICING_USD.get(model)
    if pricing:
        return pricing["input"], pricing["output"]
    return 0.0, 0.0


def _client() -> Optional[OpenAI]:
    settings = config.get_settings()
    if not settings.openai_api_key or OpenAI is None:
        return None
    return OpenAI(api_key=settings.openai_api_key)


def _calculate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    in_price, out_price = _get_pricing(model)
    return (tokens_in / 1000.0) * in_price + (tokens_out / 1000.0) * out_price


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def _call_llm(
    messages: list[dict],
    response_format: Optional[dict] = None,
) -> LLMCallResult:
    client = _client()
    settings = config.get_settings()
    if client is None:
        return LLMCallResult(
            content=json.dumps(
                {"error": "LLM no configurado. Revisa OPENAI_API_KEY."}
            )
        )

    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=messages,
        response_format=response_format,
    )
    content = response.choices[0].message.content or ""
    usage = response.usage
    tokens_in = getattr(usage, "prompt_tokens", None)
    tokens_out = getattr(usage, "completion_tokens", None)
    cost = None
    if tokens_in is not None and tokens_out is not None:
        cost = _calculate_cost(settings.llm_model, tokens_in, tokens_out)
    return LLMCallResult(
        content=content,
        tokens_input=tokens_in,
        tokens_output=tokens_out,
        cost_usd=cost,
    )


def _build_error_payload(message: str) -> Dict:
    logger.warning("LLM call skipped: %s", message)
    return {"error": message, "_usage": {}}


def agent_generate_profile(sources_texts: Dict[str, str]) -> Tuple[schema.CandidateProfile, Optional[Dict]]:
    if not sources_texts:
        raise ValueError("No hay fuentes para procesar")

    schema_hint = {
        "name": "Nombre completo",
        "location": "Ciudad, País",
        "phone": "+34 ...",
        "email": "correo@ejemplo.com",
        "linkedin": "https://linkedin.com/...",
        "github": None,
        "summary": "Resumen profesional en español",
        "education": [
            {
                "degree": "Grado en ...",
                "institution": "Universidad ...",
                "location": "Ciudad, País",
                "start_date": "2015-09",
                "year_end": 2019,
                "description": "Descripción breve"
            }
        ],
        "experience": [
            {
                "role": "Puesto",
                "company": "Empresa",
                "location": "Ciudad, País",
                "start_date": "2021-01",
                "end_date": "Present",
                "achievements": [
                    "Logro 1 cuantificable",
                    "Logro 2",
                    "Logro 3"
                ]
            }
        ],
        "skills": {
            "languages": ["Español (Nativo)", "Inglés (Profesional)"],
            "tools": ["Python", "SQL"],
            "certifications": ["B2"]
        },
        "languages_detail": "Español: nativo; Inglés: profesional",
        "additional_info": "Disponibilidad para viajar",
        "compensation": "TODO",
        "availability": "TODO",
        "summary_hints": "Ideas clave del transcript",
        "transcript_insights": []
    }

    instructions = (
        "Eres un agente que debe extraer información estructurada para generar un CV. "
        "Analiza todas las fuentes y devuelve un JSON que cumpla el esquema CandidateProfile. "
        "Para cada educación indica degree, institution, location, start_date y year_end (usa 'TODO' cuando falte). "
        "Para cada experiencia detalla role, company, location, start_date, end_date y al menos tres logros cuantificables. "
        "Resume habilidades y herramientas agrupadas; no respondas con estructuras de dict dentro de strings. "
        "Genera un resumen profesional breve y factual, integrando la información más relevante. "
        "Incluye también compensation, availability y summary_hints si están en las fuentes. "
        "El JSON debe seguir este ejemplo base:"
    )

    sources_payload = "\n\n".join(
        f"Fuente: {name}\n{text[:8000]}" for name, text in sources_texts.items()
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{instructions}\n\nEsquema JSON:\n{json.dumps(schema_hint, ensure_ascii=False)}\n\n{sourced_payload}" if (sourced_payload := sources_payload) else f"{instructions}\n\nEsquema JSON:\n{json.dumps(schema_hint, ensure_ascii=False)}",
        },
    ]

    attempts = 0
    last_error = None
    usage = None
    while attempts < 3:
        response = _call_llm(messages, response_format={"type": "json_object"})
        payload = json.loads(response.content)
        usage = {
            "tokens_input": response.tokens_input,
            "tokens_output": response.tokens_output,
            "cost_usd": response.cost_usd,
        }
        try:
            profile = schema.CandidateProfile.model_validate(payload)
            profile.source = "agentic"
            if profile.experience and profile.education:
                return profile, usage
            last_error = "Perfil incompleto"
        except ValidationError as exc:
            last_error = str(exc)

        attempts += 1
        messages.append(
            {
                "role": "assistant",
                "content": json.dumps(payload, ensure_ascii=False),
            }
        )
        messages.append(
            {
                "role": "user",
                "content": (
                    "El perfil anterior estaba incompleto. Repite la extracción asegurando que education y experience "
                    "contengan entradas con fechas y logros. Usa 'TODO' sólo cuando no exista información en ninguna fuente."
                ),
            }
        )

    raise RuntimeError(last_error or "El agente no pudo generar el perfil")


def agent_refine_profile(
    profile: schema.CandidateProfile,
    sources_texts: Dict[str, str],
) -> Tuple[schema.CandidateProfile, Optional[Dict]]:
    context = profile.model_dump_public()
    context["sources_summary"] = {k: v[:2000] for k, v in sources_texts.items() if v}

    instructions = (
        "Recibe un perfil y mejora el resumen profesional y los logros clave. "
        "Integra insights relevantes de las fuentes y prioriza métricas. "
        "Devuelve JSON con campos opcionales summary, experience (lista) y additional_info."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{instructions}\n\nPerfil:\n{json.dumps(context, ensure_ascii=False)}",
        },
    ]

    response = _call_llm(messages, response_format={"type": "json_object"})
    payload = json.loads(response.content)
    updated = profile.model_copy(deep=True)

    if isinstance(payload, dict):
        if payload.get("summary"):
            updated.summary = payload["summary"]
        experience_updates = payload.get("experience")
        if isinstance(experience_updates, list):
            for idx, suggestion in enumerate(experience_updates):
                if idx < len(updated.experience) and isinstance(suggestion, dict):
                    achievements = suggestion.get("achievements")
                    if achievements:
                        updated.experience[idx].achievements = achievements
        if payload.get("additional_info"):
            updated.additional_info = payload["additional_info"]

    usage = {
        "tokens_input": response.tokens_input,
        "tokens_output": response.tokens_output,
        "cost_usd": response.cost_usd,
    }
    return updated, usage


def agent_validate_profile(
    profile: schema.CandidateProfile,
    sources_texts: Dict[str, str] | None = None,
) -> schema.CandidateProfile:
    instructions = (
        "Revisa el perfil JSON y verifica que todos los campos necesarios estén completos. "
        "Si hay datos faltantes, reemplázalos por 'TODO: <descripción>'. Conserva los logros existentes. "
        "Devuelve el JSON completo del perfil."
    )
    context = profile.model_dump_public()
    if sources_texts:
        context["sources_summary"] = {k: v[:1000] for k, v in sources_texts.items() if v}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{instructions}\n\nPerfil:\n{json.dumps(context, ensure_ascii=False)}",
        },
    ]

    try:
        response = _call_llm(messages, response_format={"type": "json_object"})
        payload = json.loads(response.content)
        validated = schema.CandidateProfile.model_validate(payload)
        validated.source = profile.source
        return validated
    except Exception:
        return profile
def extract_profile_chunks(sources_texts: Dict[str, str]) -> Dict:
    """Use LLM to extract structured data from provided sources."""
    if not sources_texts:
        return _build_error_payload("No hay fuentes para procesar.")

    instructions = (
        "Analiza los textos recibidos y devuelve un JSON con claves "
        "name, location, phone, email, linkedin, github, summary, "
        "education (lista), experience (lista), skills, languages_detail, "
        "additional_info, uncertainties. No inventes información."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{instructions}\n\nFuentes:\n"
            + "\n".join(
                f"{name}:\n{text[:4000]}" for name, text in sources_texts.items()
            ),
        },
    ]
    try:
        response = _call_llm(
            messages,
            response_format={"type": "json_object"},
        )
    except RetryError as exc:  # pragma: no cover - defensive
        inner = exc.last_attempt.exception() if exc.last_attempt else exc
        return _build_error_payload(f"Error al consultar el LLM: {inner}")
    except Exception as exc:  # pragma: no cover - defensive
        return _build_error_payload(f"Error al consultar el LLM: {exc}")

    try:
        payload = json.loads(response.content)
    except json.JSONDecodeError:
        payload = {"error": "No se pudo decodificar respuesta LLM."}
    payload["_usage"] = {
        "tokens_input": response.tokens_input,
        "tokens_output": response.tokens_output,
        "cost_usd": response.cost_usd,
    }
    return payload


def parse_source_text(
    source_name: str,
    text: str,
    validation_errors: Optional[List[Dict]] = None,
) -> Tuple[Dict, Optional[Dict]]:
    """Return structured data for a single source via LLM."""
    if not text or not text.strip():
        return {"error": "Texto vacío."}, None

    instructions = (
        "Analiza el texto proporcionado (una única fuente) y devuelve un JSON ESTRICTO que "
        "cumpla el esquema del CandidateProfile. El JSON debe incluir exactamente las claves: "
        "name, location, phone, email, linkedin, github, summary, education, experience, skills, "
        "languages_detail, additional_info, uncertainties, provenance y confidence. "
        "Requisitos: \n"
        "- education: lista de objetos con degree, institution, location, start_date, year_end, description.\n"
        "- experience: lista de objetos con role, company, location, start_date, end_date, achievements (lista).\n"
        "- skills: objeto con languages, tools, certifications.\n"
        "- provenance: diccionario donde cada clave es un field_path (por ejemplo 'experience[0].role') y el valor "
        "  es una lista de objetos {\"source\": string, \"start_char\": int|null, \"end_char\": int|null, \"confidence\": float 0-1}.\n"
        "- confidence: diccionario con puntuaciones 0-1 por field_path.\n"
        "- uncertainties: diccionario de strings.\n"
        "- Usa null o listas vacías cuando no haya datos.\n"
        "- No inventes información; refleja TODO: cuando falte un dato importante.\n"
        "- Si el texto está en otro idioma, traduce los campos textuales al español neutro.\n"
        "- Responde SOLO con el JSON sin texto adicional."
    )
    if source_name == "notes":
        instructions += (
            "\nLas notas suelen incluir transcripciones con turnos como 'Consultor:' y 'Candidato:'. "
            "Extrae logros, métricas, responsabilidades, datos de compensación y disponibilidad "
            "respetando el contexto y enlazando cada dato con su fuente exacta. "
            "Si las frases no indican el hablante explícitamente, deduce el rol por el contenido "
            "(p.ej., 'yo desarrollé' suele referirse al candidato)."
        )
    if validation_errors:
        instructions += (
            "\nErrores de validación previos (corrige el JSON): "
            + json.dumps(validation_errors, ensure_ascii=False)
        )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Fuente: {source_name}\n\n{instructions}\n\nTexto:\n{text[:12000]}"
            ),
        },
    ]
    try:
        response = _call_llm(messages, response_format={"type": "json_object"})
    except RetryError as exc:  # pragma: no cover - defensive
        inner = exc.last_attempt.exception() if exc.last_attempt else exc
        return {"error": f"Error al consultar el LLM: {inner}"}, None
    except Exception as exc:  # pragma: no cover - defensive
        return {"error": f"Error al consultar el LLM: {exc}"}, None

    try:
        payload = json.loads(response.content)
        if isinstance(payload, dict):
            payload.setdefault("source", source_name)
            payload.setdefault("provenance", {})
            payload.setdefault("confidence", {})
            payload.setdefault("uncertainties", {})
    except json.JSONDecodeError:
        payload = {"error": "No se pudo decodificar respuesta LLM."}

    usage = {
        "tokens_input": response.tokens_input,
        "tokens_output": response.tokens_output,
        "cost_usd": response.cost_usd,
    }
    return payload, usage


def enrich_profile(profile: schema.CandidateProfile) -> Tuple[schema.CandidateProfile, Dict]:
    """Ask LLM to suggest improvements for summary and achievements."""
    instructions = (
        "Recibe un perfil JSON junto con pistas de transcripción y devuelve un resumen profesional mejorado y logros refinados. "
        "Integra información de 'summary_hints' y 'transcript_insights' cuando existan, priorizando logros cuantificables. "
        "Mantén todo factual, en español neutro y conciso (máx. 4 oraciones). Si faltan datos, usa TODO:. "
        "Devuelve JSON con campos summary y experience (solo logros mejorados)."
    )
    context = profile.model_dump_public()
    if profile.summary_hints:
        context["summary_hints"] = profile.summary_hints
    if profile.transcript_insights:
        context["transcript_insights"] = profile.transcript_insights
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{instructions}\n\nPerfil:\n{json.dumps(context, ensure_ascii=False)}",
        },
    ]
    try:
        response = _call_llm(messages, response_format={"type": "json_object"})
    except RetryError as exc:  # pragma: no cover - defensive
        inner = exc.last_attempt.exception() if exc.last_attempt else exc
        return profile, {"error": f"Error al consultar el LLM: {inner}"}
    except Exception as exc:  # pragma: no cover - defensive
        return profile, {"error": f"Error al consultar el LLM: {exc}"}

    try:
        payload = json.loads(response.content)
    except json.JSONDecodeError:
        payload = {}

    updated_profile = profile.model_copy(deep=True)
    if isinstance(payload, dict) and payload.get("experience") and isinstance(payload["experience"], list):
        processed_experience = []
        for item in payload["experience"]:
            if isinstance(item, dict):
                processed_experience.append(item)
            elif isinstance(item, str):
                processed_experience.append({"achievements": [item]})
        payload["experience"] = processed_experience
    if payload.get("summary"):
        updated_profile.summary = payload["summary"]
    if payload.get("experience"):
        for idx, suggestion in enumerate(payload["experience"]):
            if idx < len(updated_profile.experience) and isinstance(suggestion, dict):
                achievements = suggestion.get("achievements")
                if achievements:
                    updated_profile.experience[idx].achievements = achievements
    usage = {
        "tokens_input": response.tokens_input,
        "tokens_output": response.tokens_output,
        "cost_usd": response.cost_usd,
    }
    return updated_profile, usage

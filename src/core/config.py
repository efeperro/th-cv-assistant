"""Configuration loader for TH CV Assistant."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


@dataclass
class Settings:
    openai_api_key: Optional[str]
    llm_model: str
    storage_backend: str
    local_storage_path: Path
    s3_bucket_name: Optional[str]
    s3_prefix: str
    aws_access_key_id: Optional[str]
    aws_secret_access_key: Optional[str]
    aws_region: Optional[str]
    pdf_engine: str
    org_name: str
    baseline_manual_minutes: int
    metrics_db_path: Path


def _load_environment() -> None:
    """Load environment variables from .env if present."""
    env_path = Path(".env")
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)
    else:
        load_dotenv(override=False)


@lru_cache()
def get_settings() -> Settings:
    """Return cached settings object populated from environment."""
    _load_environment()
    root = Path(os.getenv("PROJECT_ROOT", Path.cwd()))

    local_storage_path = Path(
        os.getenv("LOCAL_STORAGE_PATH", root / "_repo")
    ).expanduser()
    metrics_db_path = Path(
        os.getenv("METRICS_DB_PATH", root / "metrics.db")
    ).expanduser()

    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        storage_backend=os.getenv("STORAGE_BACKEND", "local"),
        local_storage_path=local_storage_path,
        s3_bucket_name=os.getenv("S3_BUCKET_NAME"),
        s3_prefix=os.getenv("S3_PREFIX", "th-cv-assistant/exports/"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        aws_region=os.getenv("AWS_REGION"),
        pdf_engine=os.getenv("PDF_ENGINE", "weasyprint"),
        org_name=os.getenv("ORG_NAME", "Talent Hackers"),
        baseline_manual_minutes=int(
            os.getenv("BASELINE_MANUAL_MINUTES", "60")
        ),
        metrics_db_path=metrics_db_path,
    )

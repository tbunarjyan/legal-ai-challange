"""What the system is configured as, and which backends could run right now."""

from __future__ import annotations

from fastapi import APIRouter, Query

from lps.api.deps import get_config
from lps.api.models import BackendInfo, DocTypeInfo, Settings
from lps.config import DOC_TYPE_LABELS, OFFLINE_PROVIDER, PROVIDERS
from lps.feedback import PROMOTION_THRESHOLD
from lps.provider.catalog import survey
from lps.settings import setting

router = APIRouter(tags=["settings"])


@router.get("/settings", response_model=Settings)
def read_settings() -> Settings:
    config = get_config()
    return Settings(
        doc_types=[DocTypeInfo(code=code, label=label) for code, label in DOC_TYPE_LABELS.items()],
        providers=list(PROVIDERS),
        active_provider=config.provider,
        offline_provider=OFFLINE_PROVIDER,
        database=str(config.db_path),
        corpus_dir=str(config.corpus_dir),
        budget=config.budget,
        ingestion_dpi=int(setting("ingestion.dpi")),
        promotion_threshold=PROMOTION_THRESHOLD,
    )


@router.get("/providers", response_model=list[BackendInfo])
def read_providers(
    check: bool = Query(
        False,
        description="Ask each backend with a key for its model list. Costs one cheap call per backend.",
    ),
) -> list[BackendInfo]:
    return [
        BackendInfo(
            name=status.name,
            active=status.active,
            state=status.state,
            needs_key=status.backend.needs_key,
            has_key=bool(status.backend.api_key),
            api_key_env=status.backend.api_key_env,
            models=status.backend.models,
            available=status.available,
            unknown_models=status.unknown_models,
            error=status.error,
        )
        for status in survey(check=check)
    ]

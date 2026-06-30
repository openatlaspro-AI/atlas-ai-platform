"""12-factor configuration. All knobs come from the environment."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATLAS_", env_file=".env", extra="ignore")

    # Provider selection: "stub" (offline, deterministic) or "openai".
    llm_provider: str = "stub"
    openai_api_key: str = ""

    # Model tiers used by the router (real OpenAI ids).
    model_cheap: str = "gpt-4o-mini"
    model_strong: str = "gpt-4o-mini"  # Phase 1 keeps cost low; strong tier is a seam.
    embed_model: str = "text-embedding-3-small"

    # Data locations.
    warehouse_path: str = "data/freight.duckdb"
    docs_path: str = "data/policy_docs"

    # Gateway security.
    api_key: str = "atlas-dev-key"
    rate_limit_per_min: int = 60
    # role -> comma-separated allowed route prefixes
    rbac_analyst: str = "/v1/tasks,/v1/traces,/healthz,/metrics"
    rbac_viewer: str = "/v1/traces,/healthz"

    # Orchestrator.
    max_retries: int = 2
    retrieval_k: int = 4

    def role_scopes(self, role: str) -> list[str]:
        raw = getattr(self, f"rbac_{role}", "")
        return [s.strip() for s in raw.split(",") if s.strip()]


def get_settings() -> Settings:
    return Settings()

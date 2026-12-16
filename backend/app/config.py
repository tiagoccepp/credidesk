"""Environment-backed runtime settings. Secrets are never defaulted in code."""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_LITELLM_BASE_URL = "http://localhost:4000/v1"
DEFAULT_GROQ_MODELS = ("openai/gpt-oss-20b", "qwen/qwen3.8-27b", "openai/gpt-oss-120b")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    db_path: str = Field(default="./data/credidesk.db")
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    trust_proxy: bool = Field(default=False)

    litellm_base_url: str = Field(default="")
    litellm_api_key: str = Field(default="")
    litellm_api_keys: str = Field(default="")
    gemini_api_key: str = Field(default="")
    gemini_api_keys: str = Field(default="")
    groq_api_key: str = Field(default="")
    groq_api_keys: str = Field(default="")
    litellm_router_model: str = Field(default="gemini-decision-1")
    litellm_router_models: str = Field(default="")
    litellm_synth_model: str = Field(default="gemini-3.5-flash-lite")
    litellm_synth_models: str = Field(default="")
    litellm_timeout_seconds: float = Field(default=8.0, ge=1.0, le=30.0)
    litellm_max_retries: int = Field(default=1, ge=0, le=2)

    ip_max_req_per_10m: int = Field(default=12, ge=1)
    ip_max_req_per_day: int = Field(default=40, ge=1)
    daily_max_llm_calls: int = Field(default=150, ge=1)
    daily_max_usd: float = Field(default=0.50, ge=0.01)
    max_input_chars: int = Field(default=600, ge=50, le=2000)
    router_max_tokens: int = Field(default=280, ge=32, le=512)
    synth_max_tokens: int = Field(default=320, ge=64, le=800)

    session_idle_ttl_seconds: int = Field(default=1800, ge=60)
    session_active_task_ttl_seconds: int = Field(default=7200, ge=300)
    session_max_lifetime_seconds: int = Field(default=86400, ge=1800)
    auth_ttl_seconds: int = Field(default=600, ge=60)
    context_token_budget: int = Field(default=1200, ge=256)
    session_signing_secret: str = Field(default="")

    @property
    def effective_signing_key(self) -> bytes:
        seed = self.session_signing_secret.strip()
        if not seed and self.api_key_pool:
            seed = self.api_key_pool[0]
        if not seed:
            seed = "local-dev-checkpoint-seed"
        return hashlib.sha256(f"credidesk-checkpoint-v1:{seed}".encode()).digest()

    @property
    def is_vercel(self) -> bool:
        return bool(os.getenv("VERCEL"))

    @property
    def effective_trust_proxy(self) -> bool:
        return self.trust_proxy or self.is_vercel

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def api_key_pool(self) -> list[str]:
        raw_sources = (
            self.litellm_api_keys,
            self.litellm_api_key,
            self.groq_api_keys,
            self.groq_api_key,
            self.gemini_api_keys,
            self.gemini_api_key,
        )
        keys: list[str] = []
        for source in raw_sources:
            for item in source.split(","):
                cleaned = item.strip()
                if cleaned and cleaned not in keys:
                    keys.append(cleaned)
        return keys

    @property
    def _has_groq_key(self) -> bool:
        if self.groq_api_keys.strip() or self.groq_api_key.strip():
            return True
        return any(k.startswith("gsk_") for k in self.api_key_pool)

    @property
    def effective_base_url(self) -> str:
        if self.litellm_base_url.strip():
            return self.litellm_base_url.strip().rstrip("/")
        if self._has_groq_key:
            return GROQ_OPENAI_BASE_URL
        if self.gemini_api_keys.strip() or self.gemini_api_key.strip():
            return GEMINI_OPENAI_BASE_URL
        return DEFAULT_LITELLM_BASE_URL

    @property
    def router_model_pool(self) -> list[str]:
        raw = self.litellm_router_models.strip() or self.litellm_router_model.strip()
        models = [m.strip() for m in raw.split(",") if m.strip()]
        if self.effective_base_url == GROQ_OPENAI_BASE_URL and (
            not models or models == ["gemini-decision-1"]
        ):
            return list(DEFAULT_GROQ_MODELS)
        return models or ["gemini-decision-1"]

    @property
    def synth_model_pool(self) -> list[str]:
        raw = self.litellm_synth_models.strip() or self.litellm_synth_model.strip()
        models = [m.strip() for m in raw.split(",") if m.strip()]
        if self.effective_base_url == GROQ_OPENAI_BASE_URL and (
            not models or models == ["gemini-3.5-flash-lite"]
        ):
            return list(DEFAULT_GROQ_MODELS)
        return models or ["gemini-3.5-flash-lite"]

    @property
    def litellm_enabled(self) -> bool:
        return bool(self.api_key_pool and self.effective_base_url)

    def resolved_db_path(self) -> Path:
        if self.db_path == ":memory:":
            return Path(":memory:")
        if self.is_vercel and self.db_path == "./data/credidesk.db":
            path = Path("/tmp/credidesk.db")  # noqa: S108
        else:
            path = Path(self.db_path)
        if not self.is_vercel or str(path).startswith("/tmp"):  # noqa: S108
            path.parent.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()

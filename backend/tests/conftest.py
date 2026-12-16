"""Hermetic test isolation so local .env files never leak live keys into unit tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from backend.app.config import Settings, get_settings

_LLM_ENV_KEYS = (
    "GROQ_API_KEY",
    "GROQ_API_KEYS",
    "GEMINI_API_KEY",
    "GEMINI_API_KEYS",
    "LITELLM_BASE_URL",
    "LITELLM_API_KEY",
    "LITELLM_API_KEYS",
    "LITELLM_ROUTER_MODEL",
    "LITELLM_ROUTER_MODELS",
    "LITELLM_SYNTH_MODEL",
    "LITELLM_SYNTH_MODELS",
)


@pytest.fixture(autouse=True)
def _isolate_settings_from_dotenv(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key in _LLM_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()

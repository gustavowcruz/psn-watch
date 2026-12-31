"""Configurações da CLI carregadas via variáveis de ambiente (.env)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class CLISettings(BaseSettings):
    """Configurações de conexão HTTP da CLI com a API do PSN Price Monitor."""

    api_base_url: str = "http://127.0.0.1:8000"
    cli_timeout_seconds: float = 10.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_cli_settings() -> CLISettings:
    """Retorna instância cacheada das configurações da CLI."""
    return CLISettings()

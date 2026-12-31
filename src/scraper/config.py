"""Configurações do worker/scraper carregadas via variáveis de ambiente (.env)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class ScraperSettings(BaseSettings):
    """Configurações do scraper da PS Store e alertas no Discord."""

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./data/psn_price_monitor.db"
    psn_locale: str = "pt-br"
    psn_deals_url: str = ""
    scraper_interval_minutes: int = 60
    scraper_request_timeout_seconds: float = 15.0
    scraper_max_retries: int = 3
    discord_webhook_url: str = ""
    alert_min_discount_percent: int = 20

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def is_webhook_configured(self) -> bool:
        """Indica se DISCORD_WEBHOOK_URL parece configurada (não vazia nem placeholder)."""
        url = self.discord_webhook_url.strip()
        if not url:
            return False
        if "SEU_WEBHOOK_ID" in url or "SEU_WEBHOOK_TOKEN" in url:
            return False
        return url.startswith(("https://", "http://"))


@lru_cache
def get_scraper_settings() -> ScraperSettings:
    """Retorna instância cacheada das configurações do scraper."""
    return ScraperSettings()

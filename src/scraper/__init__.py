"""Módulo do worker/scraper de preços da PS Store e alertas Discord."""

from src.scraper.client import PSStoreClient, PSStoreClientError
from src.scraper.config import ScraperSettings, get_scraper_settings
from src.scraper.notifier import (
    AlertEvaluation,
    DiscordNotifier,
    avaliar_alerta,
    build_discord_payload,
    formatar_brl,
)
from src.scraper.parser import (
    PSStoreParseError,
    ScrapedGame,
    build_product_url,
    extract_psn_id_from_url,
    parse_deals_page,
    parse_discount_percent,
    parse_price,
    parse_product_page,
)
from src.scraper.worker import ScrapeCycleResult, ScraperWorker, run_periodic

__all__ = [
    "AlertEvaluation",
    "DiscordNotifier",
    "PSStoreClient",
    "PSStoreClientError",
    "PSStoreParseError",
    "ScrapeCycleResult",
    "ScrapedGame",
    "ScraperSettings",
    "ScraperWorker",
    "avaliar_alerta",
    "build_discord_payload",
    "build_product_url",
    "extract_psn_id_from_url",
    "formatar_brl",
    "get_scraper_settings",
    "parse_deals_page",
    "parse_discount_percent",
    "parse_price",
    "parse_product_page",
    "run_periodic",
]

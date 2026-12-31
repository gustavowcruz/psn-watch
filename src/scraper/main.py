"""Entrypoint do worker/scraper da PS Store (`python -m src.scraper.main`)."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from src.scraper.config import get_scraper_settings
from src.scraper.worker import ScraperWorker, run_periodic


def build_parser() -> argparse.ArgumentParser:
    """Constrói o parser de argumentos da linha de comando do worker."""
    parser = argparse.ArgumentParser(
        prog="python -m src.scraper.main",
        description="Worker/scraper de preços da PS Store e alertas via Discord Webhook.",
    )
    parser.add_argument(
        "--url",
        action="append",
        default=[],
        help="URL de produto da PS Store para coletar sob demanda (pode ser repetido).",
    )
    parser.add_argument(
        "--deals-url",
        default=None,
        help="URL opcional de uma página de ofertas/categoria da PS Store para descoberta.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Executa continuamente em ciclos periódicos (Ctrl+C para encerrar).",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=None,
        help="Intervalo em minutos entre ciclos no modo --loop (padrão: SCRAPER_INTERVAL_MINUTES).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa coleta e persistência sem disparar mensagens reais ao Discord.",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        help="Nível de log (DEBUG, INFO, WARNING, ERROR). Padrão: LOG_LEVEL do .env.",
    )
    return parser


def configure_logging(level_name: str) -> None:
    """Configura formato e nível de log estruturado para o worker."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada principal do scraper."""
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_scraper_settings()

    configure_logging(args.log_level or settings.log_level)
    logger = logging.getLogger(__name__)

    worker = ScraperWorker(settings=settings, dry_run=args.dry_run)

    try:
        if args.loop:
            interval = args.interval or settings.scraper_interval_minutes
            run_periodic(
                worker,
                interval_minutes=interval,
                product_urls=args.url,
                deals_url=args.deals_url,
            )
        else:
            result = worker.run_cycle(
                product_urls=args.url,
                deals_url=args.deals_url,
            )
            if result.processados == 0:
                logger.info(
                    "Nenhum jogo ativo para monitorar. Cadastre via API (POST /jogos) "
                    "ou passe --url / --deals-url."
                )
    except KeyboardInterrupt:
        logger.info("Scraper interrompido pelo usuário.")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())

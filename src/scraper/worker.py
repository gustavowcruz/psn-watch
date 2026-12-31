"""Orquestrador do ciclo de coleta da PS Store, persistência SQLite e alertas Discord."""

from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass

from src.database.connection import get_db
from src.database.repository import (
    buscar_historico_precos,
    buscar_jogo_por_psn_id,
    listar_jogos,
    upsert_jogo,
)
from src.database.schema import init_db
from src.scraper.client import PSStoreClient, PSStoreClientError
from src.scraper.config import ScraperSettings, get_scraper_settings
from src.scraper.notifier import DiscordNotifier, avaliar_alerta
from src.scraper.parser import PSStoreParseError, ScrapedGame, build_product_url

logger = logging.getLogger(__name__)


@dataclass
class ScrapeCycleResult:
    """Resumo operacional de um ciclo de execução do scraper."""

    processados: int = 0
    atualizados: int = 0
    descobertos: int = 0
    erros: int = 0
    alertas_enviados: int = 0
    alertas_ignorados: int = 0


class ScraperWorker:
    """Coordena a coleta da PS Store, o upsert no SQLite e o disparo de alertas."""

    def __init__(
        self,
        *,
        settings: ScraperSettings | None = None,
        client: PSStoreClient | None = None,
        notifier: DiscordNotifier | None = None,
        dry_run: bool = False,
    ) -> None:
        self.settings = settings or get_scraper_settings()
        self.dry_run = dry_run
        self._external_client = client
        self._external_notifier = notifier

    def _persistir_e_notificar(
        self,
        conn: sqlite3.Connection,
        scraped: ScrapedGame,
        notifier: DiscordNotifier,
        result: ScrapeCycleResult,
    ) -> None:
        existente = buscar_jogo_por_psn_id(conn, scraped.psn_id)
        preco_anterior = existente["preco_atual"] if existente is not None else None

        jogo = upsert_jogo(
            conn,
            psn_id=scraped.psn_id,
            titulo=scraped.titulo,
            url=scraped.url,
            imagem_url=scraped.imagem_url,
            plataforma=scraped.plataforma,
            preco_atual=scraped.preco_atual,
            preco_original=scraped.preco_original,
            desconto_percentual=scraped.desconto_percentual,
            registrar_historico=True,
        )
        result.atualizados += 1

        avaliacao = avaliar_alerta(
            jogo,
            preco_anterior=preco_anterior,
            alert_min_discount_percent=self.settings.alert_min_discount_percent,
        )
        if not avaliacao.should_alert or avaliacao.motivo is None:
            return

        historico = buscar_historico_precos(conn, jogo["psn_id"])
        menor_preco = historico["menor_preco_historico"] if historico is not None else None

        enviado = notifier.enviar_alerta(
            conn,
            jogo,
            motivo=avaliacao.motivo,
            menor_preco_historico=menor_preco,
            preco_anterior=preco_anterior,
        )
        if enviado:
            result.alertas_enviados += 1
        else:
            result.alertas_ignorados += 1

    def run_cycle(
        self,
        *,
        product_urls: Iterable[str] = (),
        deals_url: str | None = None,
    ) -> ScrapeCycleResult:
        """Executa um ciclo completo de coleta e notificação (idempotente por psn_id)."""
        init_db(database_url=self.settings.database_url)
        result = ScrapeCycleResult()
        ja_processados: set[str] = set()

        client = self._external_client or PSStoreClient(
            locale=self.settings.psn_locale,
            timeout=self.settings.scraper_request_timeout_seconds,
            max_retries=self.settings.scraper_max_retries,
        )
        notifier = self._external_notifier or DiscordNotifier(
            webhook_url=self.settings.discord_webhook_url,
            timeout=self.settings.scraper_request_timeout_seconds,
            max_retries=self.settings.scraper_max_retries,
            dry_run=self.dry_run,
        )

        deals_target = (deals_url or self.settings.psn_deals_url or "").strip()

        try:
            with get_db(self.settings.database_url) as conn:
                # 1. Descoberta opcional via página de ofertas/categoria
                if deals_target:
                    logger.info("Coletando ofertas da página: %s", deals_target)
                    try:
                        ofertas = client.fetch_deals(deals_target)
                        for scraped in ofertas:
                            result.processados += 1
                            result.descobertos += 1
                            self._persistir_e_notificar(conn, scraped, notifier, result)
                            ja_processados.add(scraped.psn_id)
                    except (PSStoreClientError, PSStoreParseError) as exc:
                        result.erros += 1
                        logger.error("Erro ao coletar página de ofertas '%s': %s", deals_target, exc)

                # 2. URLs explícitas passadas sob demanda
                for raw_url in product_urls:
                    url = raw_url.strip()
                    if not url:
                        continue
                    result.processados += 1
                    try:
                        scraped = client.fetch_product(url)
                        self._persistir_e_notificar(conn, scraped, notifier, result)
                        ja_processados.add(scraped.psn_id)
                    except (PSStoreClientError, PSStoreParseError) as exc:
                        result.erros += 1
                        logger.error("Erro ao coletar produto '%s': %s", url, exc)

                # 3. Jogos monitorados ativos no SQLite
                monitorados = listar_jogos(conn, ativo=True)
                for jogo in monitorados:
                    psn_id = str(jogo["psn_id"])
                    if psn_id in ja_processados:
                        continue

                    url = str(jogo.get("url") or "").strip() or build_product_url(
                        psn_id,
                        locale=self.settings.psn_locale,
                    )
                    result.processados += 1
                    try:
                        scraped = client.fetch_product(url, fallback_psn_id=psn_id)
                        self._persistir_e_notificar(conn, scraped, notifier, result)
                        ja_processados.add(psn_id)
                    except (PSStoreClientError, PSStoreParseError) as exc:
                        result.erros += 1
                        logger.error(
                            "Erro ao atualizar jogo '%s' (%s): %s",
                            jogo["titulo"],
                            psn_id,
                            exc,
                        )
        finally:
            if self._external_client is None:
                client.close()
            if self._external_notifier is None:
                notifier.close()

        logger.info(
            "Ciclo concluído — processados=%d atualizados=%d descobertos=%d alertas_enviados=%d alertas_ignorados=%d erros=%d",
            result.processados,
            result.atualizados,
            result.descobertos,
            result.alertas_enviados,
            result.alertas_ignorados,
            result.erros,
        )
        return result


def run_periodic(
    worker: ScraperWorker,
    *,
    interval_minutes: int,
    product_urls: Iterable[str] = (),
    deals_url: str | None = None,
    max_cycles: int | None = None,
) -> list[ScrapeCycleResult]:
    """Executa o scraper periodicamente até interrupção (Ctrl+C) ou limite de ciclos."""
    resultados: list[ScrapeCycleResult] = []
    ciclos = 0
    intervalo_seg = max(1, interval_minutes * 60)

    while max_cycles is None or ciclos < max_cycles:
        ciclos += 1
        logger.info("Iniciando ciclo #%d do scraper.", ciclos)
        resultados.append(
            worker.run_cycle(product_urls=product_urls, deals_url=deals_url)
        )
        if max_cycles is not None and ciclos >= max_cycles:
            break
        logger.info("Aguardando %d minuto(s) para o próximo ciclo...", interval_minutes)
        time.sleep(intervalo_seg)

    return resultados

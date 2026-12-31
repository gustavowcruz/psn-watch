"""Notificador de promoções via Discord Webhook (Rich Embed) com controle anti-duplicação."""

from __future__ import annotations

import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from types import TracebackType
from typing import Any

import httpx

from src.database.repository import ja_notificado_para_preco, registrar_notificacao

logger = logging.getLogger(__name__)

RETRYABLE_WEBHOOK_STATUS = {429, 500, 502, 503, 504}
COLOR_TARGET_OR_LOWEST = 0x2ECC71  # Verde
COLOR_PROMOTION = 0x0070D1  # Azul PlayStation


@dataclass(frozen=True)
class AlertEvaluation:
    """Resultado da avaliação se um jogo deve gerar alerta no Discord."""

    should_alert: bool
    motivo: str | None = None


def formatar_brl(valor: float | None) -> str:
    """Formata um valor numérico em Real brasileiro (ex.: R$ 1.299,90)."""
    if valor is None:
        return "Indisponível"
    if valor == 0:
        return "Gratuito"
    formatado = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {formatado}"


def avaliar_alerta(
    jogo: dict[str, Any],
    *,
    preco_anterior: float | None,
    alert_min_discount_percent: int,
) -> AlertEvaluation:
    """Define se o jogo atingiu critério real de promoção ou queda de preço."""
    preco_atual = jogo.get("preco_atual")
    if preco_atual is None:
        return AlertEvaluation(should_alert=False)

    preco_alvo = jogo.get("preco_alvo")
    desconto = int(jogo.get("desconto_percentual") or 0)

    if preco_alvo is not None and float(preco_atual) <= float(preco_alvo):
        return AlertEvaluation(should_alert=True, motivo="preco_alvo")

    if preco_anterior is not None and float(preco_atual) < float(preco_anterior):
        return AlertEvaluation(should_alert=True, motivo="queda_preco")

    if desconto > 0 and desconto >= max(1, alert_min_discount_percent):
        return AlertEvaluation(should_alert=True, motivo="desconto_minimo")

    return AlertEvaluation(should_alert=False)


def build_discord_payload(
    jogo: dict[str, Any],
    *,
    motivo: str,
    menor_preco_historico: float | None = None,
    preco_anterior: float | None = None,
) -> dict[str, Any]:
    """Monta o payload JSON de Rich Embed para o Discord Webhook."""
    titulo = str(jogo["titulo"])
    preco_atual = jogo.get("preco_atual")
    preco_original = jogo.get("preco_original")
    preco_alvo = jogo.get("preco_alvo")
    desconto = int(jogo.get("desconto_percentual") or 0)
    plataforma = jogo.get("plataforma")

    eh_menor_historico = (
        preco_atual is not None
        and menor_preco_historico is not None
        and float(preco_atual) <= float(menor_preco_historico) + 0.009
    )

    if motivo == "preco_alvo":
        embed_title = f"🎯 Preço Alvo Atingido: {titulo}"
        color = COLOR_TARGET_OR_LOWEST
    elif motivo == "queda_preco":
        embed_title = f"📉 Queda de Preço: {titulo}"
        color = COLOR_TARGET_OR_LOWEST if eh_menor_historico else COLOR_PROMOTION
    else:
        embed_title = f"🎮 Promoção na PS Store: {titulo}"
        color = COLOR_TARGET_OR_LOWEST if eh_menor_historico else COLOR_PROMOTION

    fields: list[dict[str, Any]] = [
        {"name": "Preço Atual", "value": f"**{formatar_brl(preco_atual)}**", "inline": True},
    ]

    if preco_original is not None and preco_atual is not None and preco_original > preco_atual:
        fields.append(
            {"name": "Preço Original", "value": f"~~{formatar_brl(preco_original)}~~", "inline": True}
        )

    if desconto > 0:
        fields.append({"name": "Desconto", "value": f"**-{desconto}%**", "inline": True})

    if preco_anterior is not None and preco_atual is not None and preco_anterior > preco_atual:
        fields.append(
            {"name": "Preço Anterior", "value": formatar_brl(preco_anterior), "inline": True}
        )

    if preco_alvo is not None:
        fields.append({"name": "Preço Alvo", "value": formatar_brl(preco_alvo), "inline": True})

    if menor_preco_historico is not None:
        sufixo = " 🏆" if eh_menor_historico else ""
        fields.append(
            {
                "name": "Menor Preço Histórico",
                "value": f"{formatar_brl(menor_preco_historico)}{sufixo}",
                "inline": True,
            }
        )

    if plataforma:
        fields.append({"name": "Plataforma", "value": str(plataforma), "inline": True})

    embed: dict[str, Any] = {
        "title": embed_title,
        "url": jogo["url"],
        "color": color,
        "fields": fields,
        "footer": {"text": f"PSN Price Monitor • {jogo['psn_id']}"},
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    if eh_menor_historico:
        embed["description"] = "🏆 **Menor preço histórico registrado para este jogo!**"

    if jogo.get("imagem_url"):
        embed["thumbnail"] = {"url": jogo["imagem_url"]}

    return {
        "username": "PSN Price Monitor",
        "embeds": [embed],
    }


class DiscordNotifier:
    """Envia alertas via Discord Webhook garantindo ausência de spam para o mesmo preço."""

    def __init__(
        self,
        *,
        webhook_url: str,
        timeout: float = 15.0,
        max_retries: int = 3,
        backoff_base: float = 1.0,
        dry_run: bool = False,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.webhook_url = webhook_url.strip()
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.backoff_base = max(0.0, backoff_base)
        self.dry_run = dry_run
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=timeout)

    def __enter__(self) -> DiscordNotifier:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _webhook_valido(self) -> bool:
        if not self.webhook_url:
            return False
        if "SEU_WEBHOOK_ID" in self.webhook_url or "SEU_WEBHOOK_TOKEN" in self.webhook_url:
            return False
        return self.webhook_url.startswith(("https://", "http://"))

    def enviar_alerta(
        self,
        conn: sqlite3.Connection,
        jogo: dict[str, Any],
        *,
        motivo: str,
        menor_preco_historico: float | None = None,
        preco_anterior: float | None = None,
    ) -> bool:
        """Envia alerta Rich Embed se ainda não foi notificado para o preço atual."""
        preco_atual = jogo.get("preco_atual")
        if preco_atual is None:
            return False

        if ja_notificado_para_preco(conn, int(jogo["id"]), float(preco_atual)):
            logger.info(
                "Alerta ignorado (duplicado) para '%s' (%s) no preço %s.",
                jogo["titulo"],
                jogo["psn_id"],
                formatar_brl(preco_atual),
            )
            return False

        payload = build_discord_payload(
            jogo,
            motivo=motivo,
            menor_preco_historico=menor_preco_historico,
            preco_anterior=preco_anterior,
        )

        if self.dry_run:
            logger.info(
                "[DRY-RUN] Alerta preparado para '%s' (%s) — %s (motivo=%s).",
                jogo["titulo"],
                jogo["psn_id"],
                formatar_brl(preco_atual),
                motivo,
            )
            return False

        if not self._webhook_valido():
            logger.warning(
                "DISCORD_WEBHOOK_URL não configurada; alerta para '%s' não enviado.",
                jogo["titulo"],
            )
            return False

        status_http: int | None = None
        for tentativa in range(1, self.max_retries + 1):
            try:
                response = self._client.post(
                    self.webhook_url,
                    json=payload,
                    timeout=self.timeout,
                )
                status_http = response.status_code
                if 200 <= status_http < 300:
                    registrar_notificacao(
                        conn,
                        jogo_id=int(jogo["id"]),
                        preco_notificado=float(preco_atual),
                        desconto_notificado=int(jogo.get("desconto_percentual") or 0),
                        canal="discord_webhook",
                        status_http=status_http,
                    )
                    logger.info(
                        "Alerta enviado ao Discord para '%s' (%s) — %s (HTTP %d).",
                        jogo["titulo"],
                        jogo["psn_id"],
                        formatar_brl(preco_atual),
                        status_http,
                    )
                    return True

                if status_http in RETRYABLE_WEBHOOK_STATUS:
                    logger.warning(
                        "Discord retornou HTTP %d para '%s' (tentativa %d/%d).",
                        status_http,
                        jogo["titulo"],
                        tentativa,
                        self.max_retries,
                    )
                else:
                    logger.error(
                        "Erro não recuperável do Discord (HTTP %d) ao alertar '%s'.",
                        status_http,
                        jogo["titulo"],
                    )
                    break
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                logger.warning(
                    "Falha de rede ao enviar alerta ao Discord para '%s' (tentativa %d/%d): %s",
                    jogo["titulo"],
                    tentativa,
                    self.max_retries,
                    exc,
                )

            if tentativa < self.max_retries and self.backoff_base > 0:
                time.sleep(self.backoff_base * (2 ** (tentativa - 1)))

        registrar_notificacao(
            conn,
            jogo_id=int(jogo["id"]),
            preco_notificado=float(preco_atual),
            desconto_notificado=int(jogo.get("desconto_percentual") or 0),
            canal="discord_webhook",
            status_http=status_http,
        )
        return False

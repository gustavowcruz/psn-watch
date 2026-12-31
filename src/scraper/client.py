"""Cliente HTTP tolerante a falhas para coleta de páginas da PlayStation Store."""

from __future__ import annotations

import logging
import time
from types import TracebackType

import httpx

from src.scraper.parser import ScrapedGame, parse_deals_page, parse_product_page

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


class PSStoreClientError(Exception):
    """Erro lançado quando a requisição à PS Store falha após as tentativas configuradas."""


class PSStoreClient:
    """Wrapper HTTP com timeout configurável e retry exponencial para a PS Store."""

    def __init__(
        self,
        *,
        locale: str = "pt-br",
        timeout: float = 15.0,
        max_retries: int = 3,
        backoff_base: float = 1.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.locale = locale
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.backoff_base = max(0.0, backoff_base)
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            headers=DEFAULT_HEADERS,
            timeout=timeout,
            follow_redirects=True,
        )

    def __enter__(self) -> PSStoreClient:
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

    def _fetch_html(self, url: str) -> str:
        ultimo_erro: Exception | None = None

        for tentativa in range(1, self.max_retries + 1):
            try:
                response = self._client.get(url, timeout=self.timeout)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    logger.warning(
                        "HTTP %s ao consultar %s (tentativa %d/%d).",
                        response.status_code,
                        url,
                        tentativa,
                        self.max_retries,
                    )
                    ultimo_erro = PSStoreClientError(
                        f"Status HTTP {response.status_code} para '{url}'."
                    )
                else:
                    response.raise_for_status()
                    return response.text
            except httpx.HTTPStatusError as exc:
                raise PSStoreClientError(
                    f"Erro HTTP {exc.response.status_code} ao consultar '{url}'."
                ) from exc
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                logger.warning(
                    "Falha de rede/timeout ao consultar %s (tentativa %d/%d): %s",
                    url,
                    tentativa,
                    self.max_retries,
                    exc,
                )
                ultimo_erro = exc

            if tentativa < self.max_retries and self.backoff_base > 0:
                espera = self.backoff_base * (2 ** (tentativa - 1))
                time.sleep(espera)

        raise PSStoreClientError(
            f"Não foi possível obter '{url}' após {self.max_retries} tentativas: {ultimo_erro}"
        ) from ultimo_erro

    def fetch_product(
        self,
        url: str,
        *,
        fallback_psn_id: str | None = None,
    ) -> ScrapedGame:
        """Baixa e interpreta a página de produto de um jogo na PS Store."""
        html = self._fetch_html(url)
        return parse_product_page(
            html,
            url,
            fallback_psn_id=fallback_psn_id,
            locale=self.locale,
        )

    def fetch_deals(self, deals_url: str) -> list[ScrapedGame]:
        """Baixa e interpreta uma página de ofertas/categoria da PS Store."""
        html = self._fetch_html(deals_url)
        return parse_deals_page(html, locale=self.locale)

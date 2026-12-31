"""Cliente HTTP para a CLI consumir exclusivamente a API REST FastAPI (ADR 0003)."""

from __future__ import annotations

from types import TracebackType
from typing import Any

import httpx


class PSNApiError(Exception):
    """Erro base para falhas de comunicação ou resposta da API."""


class APIConnectionError(PSNApiError):
    """API inacessível, offline ou excedeu o tempo limite."""


class APINotFoundError(PSNApiError):
    """Recurso solicitado não encontrado na API (HTTP 404)."""


class APIConflictError(PSNApiError):
    """Conflito de unicidade na API (HTTP 409)."""


class APIResponseError(PSNApiError):
    """Erro inesperado retornado pela API (HTTP 4xx/5xx ou JSON inválido)."""


def _extrair_detalhe_erro(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict) and data.get("detail"):
            return str(data["detail"])
    except ValueError:
        pass
    texto = response.text.strip()
    return texto or f"HTTP {response.status_code}"


class PSNApiClient:
    """Encapsula chamadas HTTP aos endpoints REST do PSN Price Monitor."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:8000",
        timeout: float = 10.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers={"Accept": "application/json"},
        )

    def __enter__(self) -> PSNApiClient:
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

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        try:
            response = self._client.request(
                method,
                path,
                params=params,
                json=json_body,
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise APIConnectionError(
                f"Tempo limite excedido ao conectar na API em '{self.base_url}'."
            ) from exc
        except httpx.TransportError as exc:
            raise APIConnectionError(
                f"Não foi possível conectar à API em '{self.base_url}'. "
                "Verifique se o servidor FastAPI está em execução (ex.: `uvicorn src.api.main:app`)."
            ) from exc

        if response.status_code == 404:
            raise APINotFoundError(_extrair_detalhe_erro(response))
        if response.status_code == 409:
            raise APIConflictError(_extrair_detalhe_erro(response))
        if response.status_code >= 400:
            detalhe = _extrair_detalhe_erro(response)
            raise APIResponseError(f"Erro HTTP {response.status_code}: {detalhe}")

        try:
            return response.json()
        except ValueError as exc:
            raise APIResponseError("A API retornou uma resposta JSON inválida.") from exc

    def health(self) -> dict[str, Any]:
        """Consulta GET /health."""
        data = self._request("GET", "/health")
        return dict(data)

    def listar_jogos(
        self,
        *,
        nome: str | None = None,
        max_price: float | None = None,
        min_discount: int | None = None,
        incluir_inativos: bool = False,
    ) -> list[dict[str, Any]]:
        """Consulta GET /jogos com filtros opcionais."""
        params: dict[str, Any] = {}
        if nome is not None and nome.strip():
            params["nome"] = nome.strip()
        if max_price is not None:
            params["max_price"] = max_price
        if min_discount is not None:
            params["min_discount"] = min_discount
        if incluir_inativos:
            params["incluir_inativos"] = "true"

        data = self._request("GET", "/jogos", params=params)
        return list(data)

    def obter_jogo(self, psn_id: str) -> dict[str, Any]:
        """Consulta GET /jogos/{psn_id}."""
        data = self._request("GET", f"/jogos/{psn_id.strip()}")
        return dict(data)

    def obter_historico(self, psn_id: str) -> dict[str, Any]:
        """Consulta GET /jogos/{psn_id}/historico."""
        data = self._request("GET", f"/jogos/{psn_id.strip()}/historico")
        return dict(data)

    def cadastrar_jogo(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Envia POST /jogos para cadastrar um jogo monitorado."""
        data = self._request("POST", "/jogos", json_body=payload)
        return dict(data)

    def remover_jogo(self, psn_id: str) -> dict[str, Any]:
        """Envia DELETE /jogos/{psn_id} (soft delete)."""
        data = self._request("DELETE", f"/jogos/{psn_id.strip()}")
        return dict(data)

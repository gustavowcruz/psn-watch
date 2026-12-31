"""Endpoints de saúde e diagnóstico da API."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_db_connection
from src.api.schemas import ErroResponse, HealthResponse

router = APIRouter(tags=["Sistema"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Verifica se a API está no ar",
    description="Executa um teste leve no banco SQLite e retorna o status operacional da API.",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErroResponse,
            "description": "Banco de dados indisponível.",
        }
    },
)
def health_check(conn: sqlite3.Connection = Depends(get_db_connection)) -> HealthResponse:
    try:
        conn.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Falha ao conectar no banco SQLite: {exc}",
        ) from exc

    return HealthResponse(
        status="ok",
        service="psn-price-monitor-api",
        database="connected",
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

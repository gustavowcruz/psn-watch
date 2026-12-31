"""Aplicação FastAPI do PSN Price Monitor."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.config import get_settings
from src.api.routers.health import router as health_router
from src.api.routers.jogos import router as jogos_router
from src.database.schema import init_db

OPENAPI_TAGS = [
    {
        "name": "Sistema",
        "description": "Verificação de disponibilidade e integridade da API e do SQLite.",
    },
    {
        "name": "Jogos",
        "description": "Cadastro, listagem filtrada, detalhamento e desativação (soft delete) de jogos monitorados.",
    },
    {
        "name": "Histórico de Preços",
        "description": "Consulta da evolução de preços e do menor preço histórico registrado por jogo.",
    },
]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Inicializa automaticamente o schema SQLite na subida da API."""
    settings = get_settings()
    init_db(database_url=settings.database_url)
    yield


def create_app() -> FastAPI:
    """Fábrica da aplicação FastAPI."""
    application = FastAPI(
        title="PSN Price Monitor API",
        description=(
            "API REST do **PSN Price Monitor** para gerenciamento de jogos monitorados na PS Store, "
            "consulta filtrada de ofertas e histórico de preços armazenados em SQLite."
        ),
        version="0.1.0",
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.include_router(health_router)
    application.include_router(jogos_router)
    return application


app = create_app()

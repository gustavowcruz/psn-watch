"""Módulo de persistência SQLite (conexão, schema e CRUD)."""

from src.database.connection import (
    DEFAULT_DATABASE_URL,
    get_connection,
    get_database_url,
    get_db,
    resolve_sqlite_path,
)
from src.database.repository import (
    JogoJaExisteError,
    buscar_historico_precos,
    buscar_jogo_por_psn_id,
    criar_jogo,
    desativar_jogo,
    listar_jogos,
    upsert_jogo,
)
from src.database.schema import init_db

__all__ = [
    "DEFAULT_DATABASE_URL",
    "JogoJaExisteError",
    "buscar_historico_precos",
    "buscar_jogo_por_psn_id",
    "criar_jogo",
    "desativar_jogo",
    "get_connection",
    "get_database_url",
    "get_db",
    "init_db",
    "listar_jogos",
    "resolve_sqlite_path",
    "upsert_jogo",
]

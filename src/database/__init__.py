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
    buscar_ultima_notificacao,
    criar_jogo,
    desativar_jogo,
    ja_notificado_para_preco,
    listar_jogos,
    listar_notificacoes,
    registrar_notificacao,
    upsert_jogo,
)
from src.database.schema import init_db

__all__ = [
    "DEFAULT_DATABASE_URL",
    "JogoJaExisteError",
    "buscar_historico_precos",
    "buscar_jogo_por_psn_id",
    "buscar_ultima_notificacao",
    "criar_jogo",
    "desativar_jogo",
    "get_connection",
    "get_database_url",
    "get_db",
    "init_db",
    "ja_notificado_para_preco",
    "listar_jogos",
    "listar_notificacoes",
    "registrar_notificacao",
    "resolve_sqlite_path",
    "upsert_jogo",
]

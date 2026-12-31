"""Definição e inicialização automática do schema SQLite."""

from __future__ import annotations

import sqlite3

from src.database.connection import get_db

SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS jogos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        psn_id TEXT NOT NULL UNIQUE,
        titulo TEXT NOT NULL,
        url TEXT NOT NULL,
        imagem_url TEXT,
        plataforma TEXT,
        preco_atual REAL,
        preco_alvo REAL,
        preco_original REAL,
        desconto_percentual INTEGER NOT NULL DEFAULT 0,
        ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
        criado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        atualizado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS historico_precos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        jogo_id INTEGER NOT NULL,
        preco_atual REAL NOT NULL,
        preco_original REAL,
        desconto_percentual INTEGER NOT NULL DEFAULT 0,
        coletado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        FOREIGN KEY (jogo_id) REFERENCES jogos(id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS notificacoes_enviadas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        jogo_id INTEGER NOT NULL,
        preco_notificado REAL NOT NULL,
        desconto_notificado INTEGER NOT NULL DEFAULT 0,
        canal TEXT NOT NULL DEFAULT 'discord_webhook',
        status_http INTEGER,
        enviado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        FOREIGN KEY (jogo_id) REFERENCES jogos(id) ON DELETE CASCADE
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_jogos_ativo ON jogos(ativo);",
    "CREATE INDEX IF NOT EXISTS idx_jogos_preco_atual ON jogos(preco_atual);",
    "CREATE INDEX IF NOT EXISTS idx_jogos_desconto ON jogos(desconto_percentual);",
    "CREATE INDEX IF NOT EXISTS idx_historico_jogo_coletado ON historico_precos(jogo_id, coletado_em DESC);",
    "CREATE INDEX IF NOT EXISTS idx_notificacoes_jogo_enviado ON notificacoes_enviadas(jogo_id, enviado_em DESC);",
)


def init_db(
    conn: sqlite3.Connection | None = None,
    database_url: str | None = None,
) -> None:
    """Cria automaticamente as tabelas e índices do banco se ainda não existirem."""
    if conn is not None:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        conn.commit()
        return

    with get_db(database_url) as managed_conn:
        for statement in SCHEMA_STATEMENTS:
            managed_conn.execute(statement)

"""Dependências injetáveis da API FastAPI."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

from src.api.config import get_settings
from src.database.connection import get_connection


def get_db_connection() -> Iterator[sqlite3.Connection]:
    """Abre uma conexão SQLite por requisição e garante fechamento ao final."""
    settings = get_settings()
    conn = get_connection(settings.database_url)
    try:
        yield conn
    finally:
        conn.close()

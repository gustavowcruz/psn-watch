"""Conexão e resolução de URL do banco SQLite."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

DEFAULT_DATABASE_URL = "sqlite:///./data/psn_price_monitor.db"


def get_database_url(database_url: str | None = None) -> str:
    """Retorna a URL do banco a partir do parâmetro ou das variáveis de ambiente."""
    if database_url:
        return database_url.strip()

    env_url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_PATH")
    if env_url and env_url.strip():
        return env_url.strip()

    return DEFAULT_DATABASE_URL


def resolve_sqlite_path(database_url: str | None = None) -> str:
    """Converte uma URL SQLite (ex.: sqlite:///./data/app.db) em caminho de arquivo."""
    raw_url = get_database_url(database_url)

    if raw_url in {":memory:", "sqlite:///:memory:", "sqlite://"}:
        return ":memory:"

    if raw_url.startswith("sqlite:////"):
        # Caminho absoluto POSIX: sqlite:////var/lib/app.db -> /var/lib/app.db
        db_path = "/" + raw_url[len("sqlite:////") :]
    elif raw_url.startswith("sqlite:///"):
        # Caminho relativo (sqlite:///./data/app.db) ou absoluto Windows (sqlite:///C:/...)
        db_path = raw_url[len("sqlite:///") :]
    elif "://" in raw_url:
        raise ValueError(
            f"URL de banco não suportada: '{raw_url}'. Use uma URL SQLite (ex.: sqlite:///./data/psn_price_monitor.db)."
        )
    else:
        db_path = raw_url

    if not db_path:
        raise ValueError("DATABASE_URL está vazia ou inválida.")

    path_obj = Path(db_path)
    if path_obj.parent and str(path_obj.parent) not in {"", "."}:
        path_obj.parent.mkdir(parents=True, exist_ok=True)

    return str(path_obj)


def get_connection(database_url: str | None = None) -> sqlite3.Connection:
    """Abre uma conexão SQLite configurada com foreign keys e row_factory."""
    db_path = resolve_sqlite_path(database_url)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON;")
    if db_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")

    return conn


@contextmanager
def get_db(database_url: str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager para gerenciar transações e fechamento da conexão SQLite."""
    conn = get_connection(database_url)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

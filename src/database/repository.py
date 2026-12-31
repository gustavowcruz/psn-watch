"""Funções de CRUD para jogos e histórico de preços no SQLite."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any


class JogoJaExisteError(Exception):
    """Exceção lançada ao tentar cadastrar um jogo cujo psn_id já está registrado."""

    def __init__(self, psn_id: str) -> None:
        self.psn_id = psn_id
        super().__init__(f"Jogo com psn_id '{psn_id}' já está cadastrado.")


def _agora_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_para_jogo(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["ativo"] = bool(data["ativo"])
    return data


def _registrar_historico_se_alterado(
    conn: sqlite3.Connection,
    *,
    jogo_id: int,
    preco_atual: float | None,
    preco_original: float | None,
    desconto_percentual: int,
    coletado_em: str | None = None,
) -> bool:
    """Insere um registro em historico_precos na 1ª coleta ou se preço/desconto mudarem."""
    if preco_atual is None:
        return False

    ultimo = conn.execute(
        """
        SELECT preco_atual, preco_original, desconto_percentual
        FROM historico_precos
        WHERE jogo_id = ?
        ORDER BY coletado_em DESC, id DESC
        LIMIT 1
        """,
        (jogo_id,),
    ).fetchone()

    if (
        ultimo is not None
        and ultimo["preco_atual"] == preco_atual
        and ultimo["preco_original"] == preco_original
        and ultimo["desconto_percentual"] == desconto_percentual
    ):
        return False

    conn.execute(
        """
        INSERT INTO historico_precos (
            jogo_id,
            preco_atual,
            preco_original,
            desconto_percentual,
            coletado_em
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            jogo_id,
            preco_atual,
            preco_original,
            desconto_percentual,
            coletado_em or _agora_utc_iso(),
        ),
    )
    return True


def listar_jogos(
    conn: sqlite3.Connection,
    *,
    nome: str | None = None,
    preco_max: float | None = None,
    desconto_min: int | None = None,
    ativo: bool | None = True,
) -> list[dict[str, Any]]:
    """Lista jogos com filtros opcionais por nome, preço máximo, desconto mínimo e ativo."""
    clausulas: list[str] = []
    params: list[Any] = []

    if ativo is not None:
        clausulas.append("ativo = ?")
        params.append(1 if ativo else 0)

    if nome is not None and nome.strip():
        clausulas.append("LOWER(titulo) LIKE LOWER(?)")
        params.append(f"%{nome.strip()}%")

    if preco_max is not None:
        clausulas.append("preco_atual IS NOT NULL AND preco_atual <= ?")
        params.append(preco_max)

    if desconto_min is not None:
        clausulas.append("desconto_percentual >= ?")
        params.append(desconto_min)

    where_sql = f"WHERE {' AND '.join(clausulas)}" if clausulas else ""
    query = f"""
        SELECT
            id,
            psn_id,
            titulo,
            url,
            imagem_url,
            plataforma,
            preco_atual,
            preco_alvo,
            preco_original,
            desconto_percentual,
            ativo,
            criado_em,
            atualizado_em
        FROM jogos
        {where_sql}
        ORDER BY desconto_percentual DESC,
                 CASE WHEN preco_atual IS NULL THEN 1 ELSE 0 END,
                 preco_atual ASC,
                 titulo ASC
    """

    rows = conn.execute(query, params).fetchall()
    return [_row_para_jogo(row) for row in rows]


def buscar_jogo_por_psn_id(
    conn: sqlite3.Connection,
    psn_id: str,
) -> dict[str, Any] | None:
    """Busca um jogo específico pelo identificador único da PS Store (psn_id)."""
    row = conn.execute(
        """
        SELECT
            id,
            psn_id,
            titulo,
            url,
            imagem_url,
            plataforma,
            preco_atual,
            preco_alvo,
            preco_original,
            desconto_percentual,
            ativo,
            criado_em,
            atualizado_em
        FROM jogos
        WHERE psn_id = ?
        """,
        (psn_id.strip(),),
    ).fetchone()

    return _row_para_jogo(row) if row is not None else None


def criar_jogo(
    conn: sqlite3.Connection,
    *,
    psn_id: str,
    titulo: str,
    url: str,
    imagem_url: str | None = None,
    plataforma: str | None = None,
    preco_atual: float | None = None,
    preco_alvo: float | None = None,
    preco_original: float | None = None,
    desconto_percentual: int = 0,
    ativo: bool = True,
) -> dict[str, Any]:
    """Cadastra um novo jogo monitorado; lança JogoJaExisteError se o psn_id já existir."""
    psn_id_limpo = psn_id.strip()
    agora = _agora_utc_iso()

    try:
        cursor = conn.execute(
            """
            INSERT INTO jogos (
                psn_id,
                titulo,
                url,
                imagem_url,
                plataforma,
                preco_atual,
                preco_alvo,
                preco_original,
                desconto_percentual,
                ativo,
                criado_em,
                atualizado_em
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                psn_id_limpo,
                titulo.strip(),
                url.strip(),
                imagem_url.strip() if imagem_url else None,
                plataforma.strip() if plataforma else None,
                preco_atual,
                preco_alvo,
                preco_original,
                desconto_percentual,
                1 if ativo else 0,
                agora,
                agora,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise JogoJaExisteError(psn_id_limpo) from exc

    jogo_id = int(cursor.lastrowid)
    _registrar_historico_se_alterado(
        conn,
        jogo_id=jogo_id,
        preco_atual=preco_atual,
        preco_original=preco_original,
        desconto_percentual=desconto_percentual,
        coletado_em=agora,
    )
    conn.commit()

    jogo = buscar_jogo_por_psn_id(conn, psn_id_limpo)
    assert jogo is not None
    return jogo


def upsert_jogo(
    conn: sqlite3.Connection,
    *,
    psn_id: str,
    titulo: str,
    url: str,
    imagem_url: str | None = None,
    plataforma: str | None = None,
    preco_atual: float | None = None,
    preco_alvo: float | None = None,
    preco_original: float | None = None,
    desconto_percentual: int = 0,
    ativo: bool | None = None,
    registrar_historico: bool = True,
) -> dict[str, Any]:
    """Insere ou atualiza um jogo por psn_id, preservando preco_alvo quando omitido."""
    psn_id_limpo = psn_id.strip()
    agora = _agora_utc_iso()
    ativo_insert = 1 if (ativo is None or ativo) else 0
    ativo_update = None if ativo is None else (1 if ativo else 0)

    conn.execute(
        """
        INSERT INTO jogos (
            psn_id,
            titulo,
            url,
            imagem_url,
            plataforma,
            preco_atual,
            preco_alvo,
            preco_original,
            desconto_percentual,
            ativo,
            criado_em,
            atualizado_em
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(psn_id) DO UPDATE SET
            titulo = excluded.titulo,
            url = excluded.url,
            imagem_url = COALESCE(excluded.imagem_url, jogos.imagem_url),
            plataforma = COALESCE(excluded.plataforma, jogos.plataforma),
            preco_atual = COALESCE(excluded.preco_atual, jogos.preco_atual),
            preco_alvo = COALESCE(excluded.preco_alvo, jogos.preco_alvo),
            preco_original = COALESCE(excluded.preco_original, jogos.preco_original),
            desconto_percentual = excluded.desconto_percentual,
            ativo = COALESCE(?, jogos.ativo),
            atualizado_em = excluded.atualizado_em
        """,
        (
            psn_id_limpo,
            titulo.strip(),
            url.strip(),
            imagem_url.strip() if imagem_url else None,
            plataforma.strip() if plataforma else None,
            preco_atual,
            preco_alvo,
            preco_original,
            desconto_percentual,
            ativo_insert,
            agora,
            agora,
            ativo_update,
        ),
    )

    jogo = buscar_jogo_por_psn_id(conn, psn_id_limpo)
    assert jogo is not None

    if registrar_historico:
        _registrar_historico_se_alterado(
            conn,
            jogo_id=int(jogo["id"]),
            preco_atual=preco_atual,
            preco_original=preco_original,
            desconto_percentual=desconto_percentual,
            coletado_em=agora,
        )

    conn.commit()
    return jogo


def desativar_jogo(
    conn: sqlite3.Connection,
    psn_id: str,
) -> dict[str, Any] | None:
    """Executa soft delete em um jogo (ativo = 0). Retorna None se não existir."""
    psn_id_limpo = psn_id.strip()
    agora = _agora_utc_iso()

    cursor = conn.execute(
        """
        UPDATE jogos
        SET ativo = 0, atualizado_em = ?
        WHERE psn_id = ?
        """,
        (agora, psn_id_limpo),
    )
    if cursor.rowcount == 0:
        return None

    conn.commit()
    return buscar_jogo_por_psn_id(conn, psn_id_limpo)


def buscar_historico_precos(
    conn: sqlite3.Connection,
    psn_id: str,
) -> dict[str, Any] | None:
    """Retorna o histórico de preços e o menor preço histórico de um jogo pelo psn_id."""
    jogo = buscar_jogo_por_psn_id(conn, psn_id)
    if jogo is None:
        return None

    rows = conn.execute(
        """
        SELECT
            id,
            jogo_id,
            preco_atual,
            preco_original,
            desconto_percentual,
            coletado_em
        FROM historico_precos
        WHERE jogo_id = ?
        ORDER BY coletado_em DESC, id DESC
        """,
        (jogo["id"],),
    ).fetchall()

    menor_row = conn.execute(
        """
        SELECT MIN(preco_atual) AS menor_preco_historico
        FROM historico_precos
        WHERE jogo_id = ?
        """,
        (jogo["id"],),
    ).fetchone()

    historico = [dict(row) for row in rows]
    menor_preco = (
        menor_row["menor_preco_historico"]
        if menor_row is not None and menor_row["menor_preco_historico"] is not None
        else jogo["preco_atual"]
    )

    return {
        "jogo": jogo,
        "menor_preco_historico": menor_preco,
        "total_registros": len(historico),
        "historico": historico,
    }


def registrar_notificacao(
    conn: sqlite3.Connection,
    *,
    jogo_id: int,
    preco_notificado: float,
    desconto_notificado: int = 0,
    canal: str = "discord_webhook",
    status_http: int | None = None,
    enviado_em: str | None = None,
) -> dict[str, Any]:
    """Registra uma tentativa ou envio de notificação em notificacoes_enviadas."""
    timestamp = enviado_em or _agora_utc_iso()
    cursor = conn.execute(
        """
        INSERT INTO notificacoes_enviadas (
            jogo_id,
            preco_notificado,
            desconto_notificado,
            canal,
            status_http,
            enviado_em
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            jogo_id,
            preco_notificado,
            desconto_notificado,
            canal,
            status_http,
            timestamp,
        ),
    )
    conn.commit()

    row = conn.execute(
        """
        SELECT
            id,
            jogo_id,
            preco_notificado,
            desconto_notificado,
            canal,
            status_http,
            enviado_em
        FROM notificacoes_enviadas
        WHERE id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()
    assert row is not None
    return dict(row)


def buscar_ultima_notificacao(
    conn: sqlite3.Connection,
    jogo_id: int,
    *,
    canal: str = "discord_webhook",
    apenas_sucesso: bool = True,
) -> dict[str, Any] | None:
    """Retorna a notificação mais recente de um jogo em determinado canal."""
    filtro_sucesso = (
        "AND status_http IS NOT NULL AND status_http >= 200 AND status_http < 300"
        if apenas_sucesso
        else ""
    )
    row = conn.execute(
        f"""
        SELECT
            id,
            jogo_id,
            preco_notificado,
            desconto_notificado,
            canal,
            status_http,
            enviado_em
        FROM notificacoes_enviadas
        WHERE jogo_id = ?
          AND canal = ?
          {filtro_sucesso}
        ORDER BY enviado_em DESC, id DESC
        LIMIT 1
        """,
        (jogo_id, canal),
    ).fetchone()
    return dict(row) if row is not None else None


def listar_notificacoes(
    conn: sqlite3.Connection,
    jogo_id: int,
) -> list[dict[str, Any]]:
    """Lista todas as notificações registradas para um jogo (mais recentes primeiro)."""
    rows = conn.execute(
        """
        SELECT
            id,
            jogo_id,
            preco_notificado,
            desconto_notificado,
            canal,
            status_http,
            enviado_em
        FROM notificacoes_enviadas
        WHERE jogo_id = ?
        ORDER BY enviado_em DESC, id DESC
        """,
        (jogo_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def ja_notificado_para_preco(
    conn: sqlite3.Connection,
    jogo_id: int,
    preco_atual: float,
    *,
    canal: str = "discord_webhook",
) -> bool:
    """Verifica se o jogo já foi notificado com sucesso para este mesmo preço atual.

    Permite renotificar apenas se houve uma elevação de preço registrada no histórico
    após a última notificação (caracterizando uma nova promoção).
    """
    ultima = buscar_ultima_notificacao(
        conn,
        jogo_id,
        canal=canal,
        apenas_sucesso=True,
    )
    if ultima is None:
        return False

    if abs(float(ultima["preco_notificado"]) - float(preco_atual)) > 0.009:
        return False

    subiu_depois = conn.execute(
        """
        SELECT 1
        FROM historico_precos
        WHERE jogo_id = ?
          AND preco_atual > ?
          AND coletado_em > ?
        LIMIT 1
        """,
        (jogo_id, float(preco_atual) + 0.009, ultima["enviado_em"]),
    ).fetchone()
    return subiu_depois is None

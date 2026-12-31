"""Endpoints REST para cadastro, consulta, soft delete e histórico de jogos."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from src.api.dependencies import get_db_connection
from src.api.schemas import (
    ErroResponse,
    JogoCreate,
    JogoDeleteResponse,
    JogoHistoricoResponse,
    JogoResponse,
)
from src.database.repository import (
    JogoJaExisteError,
    buscar_historico_precos,
    buscar_jogo_por_psn_id,
    criar_jogo,
    desativar_jogo,
    listar_jogos,
)

router = APIRouter(prefix="/jogos")


@router.get(
    "",
    response_model=list[JogoResponse],
    status_code=status.HTTP_200_OK,
    tags=["Jogos"],
    summary="Lista jogos monitorados com filtros opcionais",
    description=(
        "Retorna jogos cadastrados no SQLite. Por padrão lista apenas jogos ativos (`ativo = 1`), "
        "com suporte a filtros por nome, preço máximo e desconto mínimo."
    ),
)
def obter_jogos(
    nome: str | None = Query(
        default=None,
        description="Filtra jogos cujo título contenha o texto informado (busca case-insensitive).",
        examples=["God of War"],
    ),
    max_price: float | None = Query(
        default=None,
        ge=0,
        description="Retorna apenas jogos com preço atual menor ou igual ao valor informado (BRL).",
        examples=[150.0],
    ),
    min_discount: int | None = Query(
        default=None,
        ge=0,
        le=100,
        description="Retorna apenas jogos com desconto percentual igual ou superior ao informado.",
        examples=[20],
    ),
    incluir_inativos: bool = Query(
        default=False,
        description="Se verdadeiro, inclui também jogos desativados via soft delete.",
    ),
    conn: sqlite3.Connection = Depends(get_db_connection),
) -> list[JogoResponse]:
    ativo_filtro = None if incluir_inativos else True
    jogos = listar_jogos(
        conn,
        nome=nome,
        preco_max=max_price,
        desconto_min=min_discount,
        ativo=ativo_filtro,
    )
    return [JogoResponse(**jogo) for jogo in jogos]


@router.get(
    "/{psn_id}",
    response_model=JogoResponse,
    status_code=status.HTTP_200_OK,
    tags=["Jogos"],
    summary="Busca detalhes de um jogo pelo psn_id",
    description="Retorna os dados atuais e metadados de monitoramento de um jogo específico.",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErroResponse,
            "description": "Jogo não encontrado para o psn_id informado.",
        }
    },
)
def obter_jogo_por_id(
    psn_id: str = Path(
        ...,
        description="Identificador único do produto na PS Store.",
        examples=["UP9000-CUSA07408_00-00000000GODOFWAR"],
    ),
    conn: sqlite3.Connection = Depends(get_db_connection),
) -> JogoResponse:
    jogo = buscar_jogo_por_psn_id(conn, psn_id)
    if jogo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Jogo com psn_id '{psn_id}' não encontrado.",
        )
    return JogoResponse(**jogo)


@router.get(
    "/{psn_id}/historico",
    response_model=JogoHistoricoResponse,
    status_code=status.HTTP_200_OK,
    tags=["Histórico de Preços"],
    summary="Consulta o histórico de preços e o menor preço histórico",
    description=(
        "Retorna a linha do tempo de preços coletados para o jogo informado, "
        "junto com o menor preço histórico registrado."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErroResponse,
            "description": "Jogo não encontrado para o psn_id informado.",
        }
    },
)
def obter_historico_jogo(
    psn_id: str = Path(
        ...,
        description="Identificador único do produto na PS Store.",
        examples=["UP9000-CUSA07408_00-00000000GODOFWAR"],
    ),
    conn: sqlite3.Connection = Depends(get_db_connection),
) -> JogoHistoricoResponse:
    resultado = buscar_historico_precos(conn, psn_id)
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Jogo com psn_id '{psn_id}' não encontrado.",
        )

    jogo = resultado["jogo"]
    return JogoHistoricoResponse(
        psn_id=jogo["psn_id"],
        titulo=jogo["titulo"],
        preco_atual=jogo["preco_atual"],
        preco_alvo=jogo["preco_alvo"],
        menor_preco_historico=resultado["menor_preco_historico"],
        total_registros=resultado["total_registros"],
        historico=resultado["historico"],
    )


@router.post(
    "",
    response_model=JogoResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Jogos"],
    summary="Cadastra um novo jogo para monitoramento",
    description=(
        "Registra um jogo na tabela `jogos` garantindo unicidade por `psn_id`. "
        "Se `preco_atual` for informado no cadastro, cria automaticamente o ponto inicial em `historico_precos`."
    ),
    responses={
        status.HTTP_409_CONFLICT: {
            "model": ErroResponse,
            "description": "Já existe um jogo cadastrado com o mesmo psn_id.",
        }
    },
)
def cadastrar_jogo(
    payload: JogoCreate,
    conn: sqlite3.Connection = Depends(get_db_connection),
) -> JogoResponse:
    try:
        jogo = criar_jogo(
            conn,
            psn_id=payload.psn_id,
            titulo=payload.titulo,
            url=str(payload.url),
            imagem_url=str(payload.imagem_url) if payload.imagem_url is not None else None,
            plataforma=payload.plataforma,
            preco_atual=payload.preco_atual,
            preco_alvo=payload.preco_alvo,
            preco_original=payload.preco_original,
            desconto_percentual=payload.desconto_percentual,
        )
    except JogoJaExisteError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return JogoResponse(**jogo)


@router.delete(
    "/{psn_id}",
    response_model=JogoDeleteResponse,
    status_code=status.HTTP_200_OK,
    tags=["Jogos"],
    summary="Desativa o monitoramento de um jogo (soft delete)",
    description=(
        "Marca o jogo como inativo (`ativo = 0`) preservando seu cadastro e histórico de preços no SQLite."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErroResponse,
            "description": "Jogo não encontrado para o psn_id informado.",
        }
    },
)
def remover_jogo(
    psn_id: str = Path(
        ...,
        description="Identificador único do produto na PS Store.",
        examples=["UP9000-CUSA07408_00-00000000GODOFWAR"],
    ),
    conn: sqlite3.Connection = Depends(get_db_connection),
) -> JogoDeleteResponse:
    jogo = desativar_jogo(conn, psn_id)
    if jogo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Jogo com psn_id '{psn_id}' não encontrado.",
        )

    return JogoDeleteResponse(
        mensagem="Monitoramento do jogo desativado com sucesso.",
        psn_id=jogo["psn_id"],
        ativo=jogo["ativo"],
    )

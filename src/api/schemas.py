"""Schemas Pydantic (request/response) documentados para o Swagger (/docs)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class ErroResponse(BaseModel):
    """Formato padrão de resposta de erro da API."""

    detail: str = Field(..., description="Mensagem descritiva do erro.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"detail": "Jogo com psn_id 'UP9000-CUSA07408_00-00000000GODOFWAR' não encontrado."}
        }
    )


class HealthResponse(BaseModel):
    """Resposta do endpoint de verificação de saúde da API."""

    status: str = Field(..., description="Estado geral da API ('ok').")
    service: str = Field(..., description="Nome do serviço.")
    database: str = Field(..., description="Status da conexão com o SQLite.")
    timestamp: str = Field(..., description="Data/hora UTC em formato ISO-8601.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "service": "psn-price-monitor-api",
                "database": "connected",
                "timestamp": "2026-12-27T23:55:00Z",
            }
        }
    )


class JogoCreate(BaseModel):
    """Payload para cadastrar um novo jogo para monitoramento na PS Store."""

    psn_id: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Identificador único do produto na PS Store.",
        examples=["UP9000-CUSA07408_00-00000000GODOFWAR"],
    )
    titulo: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Nome oficial do jogo.",
        examples=["God of War"],
    )
    url: HttpUrl = Field(
        ...,
        description="URL pública da página do jogo na PS Store.",
        examples=["https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR"],
    )
    imagem_url: HttpUrl | None = Field(
        default=None,
        description="URL da capa/imagem do jogo (opcional).",
        examples=["https://image.api.playstation.com/vulcan/img/rnd/202010/2217/LsaRVLF2IU2L1FNtu9d3MKLq.jpg"],
    )
    plataforma: str | None = Field(
        default=None,
        max_length=50,
        description="Plataforma compatível (ex.: PS4, PS5, PS4/PS5).",
        examples=["PS4/PS5"],
    )
    preco_atual: float | None = Field(
        default=None,
        ge=0,
        description="Preço atual do jogo em BRL (opcional no cadastro manual).",
        examples=[99.5],
    )
    preco_alvo: float | None = Field(
        default=None,
        ge=0,
        description="Preço desejado pelo usuário para alertas futuros em BRL (opcional).",
        examples=[79.9],
    )
    preco_original: float | None = Field(
        default=None,
        ge=0,
        description="Preço cheio (sem desconto) em BRL (opcional).",
        examples=[199.0],
    )
    desconto_percentual: int = Field(
        default=0,
        ge=0,
        le=100,
        description="Percentual de desconto atual (0 a 100).",
        examples=[50],
    )

    @field_validator("psn_id", "titulo")
    @classmethod
    def validar_texto_nao_vazio(cls, valor: str) -> str:
        limpo = valor.strip()
        if not limpo:
            raise ValueError("O campo não pode conter apenas espaços em branco.")
        return limpo

    @field_validator("plataforma")
    @classmethod
    def normalizar_plataforma(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        limpo = valor.strip()
        return limpo or None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "psn_id": "UP9000-CUSA07408_00-00000000GODOFWAR",
                "titulo": "God of War",
                "url": "https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR",
                "imagem_url": "https://image.api.playstation.com/vulcan/img/rnd/202010/2217/LsaRVLF2IU2L1FNtu9d3MKLq.jpg",
                "plataforma": "PS4/PS5",
                "preco_atual": 99.5,
                "preco_alvo": 79.9,
                "preco_original": 199.0,
                "desconto_percentual": 50,
            }
        }
    )


class JogoResponse(BaseModel):
    """Representação completa de um jogo monitorado."""

    id: int = Field(..., description="ID interno autoincremental no SQLite.")
    psn_id: str = Field(..., description="Identificador único do produto na PS Store.")
    titulo: str = Field(..., description="Nome oficial do jogo.")
    url: str = Field(..., description="URL da página do jogo na PS Store.")
    imagem_url: str | None = Field(default=None, description="URL da imagem de capa.")
    plataforma: str | None = Field(default=None, description="Plataforma(s) suportada(s).")
    preco_atual: float | None = Field(default=None, description="Último preço atual registrado em BRL.")
    preco_alvo: float | None = Field(default=None, description="Preço alvo configurado para alertas.")
    preco_original: float | None = Field(default=None, description="Preço original sem desconto.")
    desconto_percentual: int = Field(..., description="Percentual de desconto atual (0 a 100).")
    ativo: bool = Field(..., description="Indica se o monitoramento do jogo está ativo.")
    criado_em: str = Field(..., description="Timestamp UTC de criação (ISO-8601).")
    atualizado_em: str = Field(..., description="Timestamp UTC da última atualização (ISO-8601).")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 1,
                "psn_id": "UP9000-CUSA07408_00-00000000GODOFWAR",
                "titulo": "God of War",
                "url": "https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR",
                "imagem_url": "https://image.api.playstation.com/vulcan/img/rnd/202010/2217/LsaRVLF2IU2L1FNtu9d3MKLq.jpg",
                "plataforma": "PS4/PS5",
                "preco_atual": 99.5,
                "preco_alvo": 79.9,
                "preco_original": 199.0,
                "desconto_percentual": 50,
                "ativo": True,
                "criado_em": "2026-12-27T23:55:00Z",
                "atualizado_em": "2026-12-27T23:55:00Z",
            }
        }
    )


class JogoDeleteResponse(BaseModel):
    """Confirmação de desativação (soft delete) de um jogo monitorado."""

    mensagem: str = Field(..., description="Mensagem de confirmação.")
    psn_id: str = Field(..., description="Identificador PSN do jogo desativado.")
    ativo: bool = Field(..., description="Estado atual de monitoramento (False após soft delete).")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "mensagem": "Monitoramento do jogo desativado com sucesso.",
                "psn_id": "UP9000-CUSA07408_00-00000000GODOFWAR",
                "ativo": False,
            }
        }
    )


class HistoricoPrecoItem(BaseModel):
    """Registro pontual de preço coletado para um jogo."""

    id: int = Field(..., description="ID interno do registro de histórico.")
    jogo_id: int = Field(..., description="ID interno do jogo relacionado.")
    preco_atual: float = Field(..., description="Preço registrado na coleta.")
    preco_original: float | None = Field(default=None, description="Preço cheio registrado na coleta.")
    desconto_percentual: int = Field(..., description="Desconto percentual registrado na coleta.")
    coletado_em: str = Field(..., description="Timestamp UTC da coleta (ISO-8601).")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 1,
                "jogo_id": 1,
                "preco_atual": 99.5,
                "preco_original": 199.0,
                "desconto_percentual": 50,
                "coletado_em": "2026-12-27T23:55:00Z",
            }
        }
    )


class JogoHistoricoResponse(BaseModel):
    """Histórico completo de preços de um jogo com destaque para o menor preço histórico."""

    psn_id: str = Field(..., description="Identificador único do jogo na PS Store.")
    titulo: str = Field(..., description="Título do jogo.")
    preco_atual: float | None = Field(default=None, description="Preço atual registrado no cadastro do jogo.")
    preco_alvo: float | None = Field(default=None, description="Preço alvo definido pelo usuário.")
    menor_preco_historico: float | None = Field(
        default=None,
        description="Menor preço já registrado para este jogo no histórico.",
    )
    total_registros: int = Field(..., description="Quantidade de pontos registrados no histórico.")
    historico: list[HistoricoPrecoItem] = Field(
        default_factory=list,
        description="Lista de preços coletados ordenada do mais recente para o mais antigo.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "psn_id": "UP9000-CUSA07408_00-00000000GODOFWAR",
                "titulo": "God of War",
                "preco_atual": 99.5,
                "preco_alvo": 79.9,
                "menor_preco_historico": 74.9,
                "total_registros": 2,
                "historico": [
                    {
                        "id": 2,
                        "jogo_id": 1,
                        "preco_atual": 99.5,
                        "preco_original": 199.0,
                        "desconto_percentual": 50,
                        "coletado_em": "2026-12-27T23:55:00Z",
                    },
                    {
                        "id": 1,
                        "jogo_id": 1,
                        "preco_atual": 74.9,
                        "preco_original": 199.0,
                        "desconto_percentual": 62,
                        "coletado_em": "2026-11-24T12:00:00Z",
                    },
                ],
            }
        }
    )

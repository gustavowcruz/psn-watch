"""CLI em Typer + Rich do PSN Price Monitor (consome a API REST via HTTP)."""

from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel

from src.cli.client import (
    APIConflictError,
    APIConnectionError,
    APINotFoundError,
    APIResponseError,
    PSNApiClient,
)
from src.cli.config import get_cli_settings
from src.cli.render import (
    formatar_brl,
    render_historico,
    render_jogo_detalhe,
    render_jogos_table,
)

app = typer.Typer(
    name="psn-watch",
    help="CLI do PSN Price Monitor para pesquisar ofertas e histórico de preços via API REST.",
    no_args_is_help=True,
    add_completion=False,
)

console = Console()
err_console = Console(stderr=True)


def build_api_client(api_url: Optional[str] = None) -> PSNApiClient:
    """Fábrica do cliente HTTP da API (facilita injeção em testes)."""
    settings = get_cli_settings()
    resolved_url = (api_url or settings.api_base_url).strip()
    return PSNApiClient(
        base_url=resolved_url,
        timeout=settings.cli_timeout_seconds,
    )


def _tratar_erro_api(exc: Exception) -> None:
    if isinstance(exc, APIConnectionError):
        err_console.print(f"[bold red]Erro de conexão:[/bold red] {exc}")
    elif isinstance(exc, APINotFoundError):
        err_console.print(f"[bold yellow]Não encontrado:[/bold yellow] {exc}")
    elif isinstance(exc, APIConflictError):
        err_console.print(f"[bold yellow]Conflito:[/bold yellow] {exc}")
    else:
        err_console.print(f"[bold red]Erro na API:[/bold red] {exc}")
    raise typer.Exit(code=1)


@app.command("status")
def comando_status(
    api_url: Optional[str] = typer.Option(
        None,
        "--api-url",
        help="Sobrescreve API_BASE_URL configurada no .env.",
    ),
) -> None:
    """Verifica a disponibilidade da API FastAPI e do banco SQLite."""
    try:
        with build_api_client(api_url) as client:
            dados = client.health()
    except (APIConnectionError, APINotFoundError, APIConflictError, APIResponseError) as exc:
        _tratar_erro_api(exc)
        return

    painel = Panel(
        "\n".join(
            [
                f"[bold cyan]Serviço:[/bold cyan] {dados.get('service', '-')}",
                f"[bold cyan]Status API:[/bold cyan] [bold green]{dados.get('status', '-')}[/bold green]",
                f"[bold cyan]Banco SQLite:[/bold cyan] [bold green]{dados.get('database', '-')}[/bold green]",
                f"[bold cyan]Timestamp:[/bold cyan] {dados.get('timestamp', '-')}",
            ]
        ),
        title="[bold white]Status do PSN Price Monitor[/bold white]",
        border_style="green",
        expand=False,
    )
    console.print(painel)


@app.command("buscar")
def comando_buscar(
    nome: Optional[str] = typer.Argument(
        None,
        help="Trecho do nome do jogo para pesquisa (case-insensitive).",
    ),
    max_price: Optional[float] = typer.Option(
        None,
        "--max-price",
        "-p",
        min=0.0,
        help="Filtra jogos com preço atual menor ou igual ao valor informado (BRL).",
    ),
    min_discount: Optional[int] = typer.Option(
        None,
        "--min-discount",
        "-d",
        min=0,
        max=100,
        help="Filtra jogos com desconto percentual igual ou superior ao informado (0-100).",
    ),
    incluir_inativos: bool = typer.Option(
        False,
        "--incluir-inativos",
        help="Inclui também jogos desativados via soft delete.",
    ),
    api_url: Optional[str] = typer.Option(
        None,
        "--api-url",
        help="Sobrescreve API_BASE_URL configurada no .env.",
    ),
) -> None:
    """Pesquisa jogos monitorados por nome, preço máximo e desconto mínimo."""
    try:
        with build_api_client(api_url) as client:
            jogos = client.listar_jogos(
                nome=nome,
                max_price=max_price,
                min_discount=min_discount,
                incluir_inativos=incluir_inativos,
            )
    except (APIConnectionError, APINotFoundError, APIConflictError, APIResponseError) as exc:
        _tratar_erro_api(exc)
        return

    if not jogos:
        console.print("[yellow]Nenhum jogo encontrado com os filtros informados.[/yellow]")
        return

    filtros: list[str] = []
    if nome:
        filtros.append(f"nome='{nome}'")
    if max_price is not None:
        filtros.append(f"até {formatar_brl(max_price)}")
    if min_discount is not None:
        filtros.append(f"desconto >= {min_discount}%")

    titulo = "PSN Price Monitor — Jogos"
    if filtros:
        titulo = f"{titulo} ({', '.join(filtros)})"

    table = render_jogos_table(
        jogos,
        titulo=titulo,
        mostrar_status=incluir_inativos,
    )
    console.print(table)
    console.print(f"[dim]Total encontrado: {len(jogos)} jogo(s).[/dim]")


@app.command("detalhe")
def comando_detalhe(
    psn_id: str = typer.Argument(
        ...,
        help="Identificador único do produto na PS Store (psn_id).",
    ),
    api_url: Optional[str] = typer.Option(
        None,
        "--api-url",
        help="Sobrescreve API_BASE_URL configurada no .env.",
    ),
) -> None:
    """Exibe os detalhes completos de um jogo monitorado pelo psn_id."""
    try:
        with build_api_client(api_url) as client:
            jogo = client.obter_jogo(psn_id)
    except (APIConnectionError, APINotFoundError, APIConflictError, APIResponseError) as exc:
        _tratar_erro_api(exc)
        return

    console.print(render_jogo_detalhe(jogo))


@app.command("historico")
def comando_historico(
    psn_id: str = typer.Argument(
        ...,
        help="Identificador único do produto na PS Store (psn_id).",
    ),
    api_url: Optional[str] = typer.Option(
        None,
        "--api-url",
        help="Sobrescreve API_BASE_URL configurada no .env.",
    ),
) -> None:
    """Consulta o histórico de preços e o menor preço histórico de um jogo."""
    try:
        with build_api_client(api_url) as client:
            historico = client.obter_historico(psn_id)
    except (APIConnectionError, APINotFoundError, APIConflictError, APIResponseError) as exc:
        _tratar_erro_api(exc)
        return

    resumo, tabela = render_historico(historico)
    console.print(resumo)
    if historico.get("historico"):
        console.print(tabela)
    else:
        console.print("[yellow]Ainda não há registros de coleta no histórico para este jogo.[/yellow]")


@app.command("adicionar")
def comando_adicionar(
    psn_id: str = typer.Option(..., "--psn-id", help="Identificador único na PS Store."),
    titulo: str = typer.Option(..., "--titulo", help="Nome do jogo."),
    url: str = typer.Option(..., "--url", help="URL pública do jogo na PS Store."),
    plataforma: Optional[str] = typer.Option(None, "--plataforma", help="Ex.: PS4, PS5, PS4/PS5."),
    preco_atual: Optional[float] = typer.Option(None, "--preco-atual", min=0.0, help="Preço atual em BRL."),
    preco_alvo: Optional[float] = typer.Option(None, "--preco-alvo", min=0.0, help="Preço alvo para alertas."),
    preco_original: Optional[float] = typer.Option(None, "--preco-original", min=0.0, help="Preço cheio em BRL."),
    desconto: int = typer.Option(0, "--desconto", min=0, max=100, help="Percentual de desconto atual."),
    api_url: Optional[str] = typer.Option(
        None,
        "--api-url",
        help="Sobrescreve API_BASE_URL configurada no .env.",
    ),
) -> None:
    """Cadastra um novo jogo para monitoramento via POST /jogos."""
    payload = {
        "psn_id": psn_id,
        "titulo": titulo,
        "url": url,
        "plataforma": plataforma,
        "preco_atual": preco_atual,
        "preco_alvo": preco_alvo,
        "preco_original": preco_original,
        "desconto_percentual": desconto,
    }
    try:
        with build_api_client(api_url) as client:
            criado = client.cadastrar_jogo(payload)
    except (APIConnectionError, APINotFoundError, APIConflictError, APIResponseError) as exc:
        _tratar_erro_api(exc)
        return

    console.print(f"[bold green]Jogo cadastrado com sucesso:[/bold green] {criado['titulo']} ({criado['psn_id']})")
    console.print(render_jogo_detalhe(criado))


@app.command("remover")
def comando_remover(
    psn_id: str = typer.Argument(
        ...,
        help="Identificador único do jogo a desativar (soft delete).",
    ),
    api_url: Optional[str] = typer.Option(
        None,
        "--api-url",
        help="Sobrescreve API_BASE_URL configurada no .env.",
    ),
) -> None:
    """Desativa o monitoramento de um jogo via DELETE /jogos/{psn_id}."""
    try:
        with build_api_client(api_url) as client:
            resposta = client.remover_jogo(psn_id)
    except (APIConnectionError, APINotFoundError, APIConflictError, APIResponseError) as exc:
        _tratar_erro_api(exc)
        return

    console.print(
        f"[bold green]{resposta.get('mensagem', 'Jogo desativado.')}[/bold green] "
        f"(psn_id={resposta.get('psn_id')}, ativo={resposta.get('ativo')})"
    )


if __name__ == "__main__":
    app()

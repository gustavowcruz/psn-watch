"""Renderização de tabelas e painéis no terminal usando Rich."""

from __future__ import annotations

from typing import Any

from rich import box
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def formatar_brl(valor: float | None) -> str:
    """Formata um valor numérico em Real brasileiro (ex.: R$ 99,50)."""
    if valor is None:
        return "-"
    if valor == 0:
        return "Gratuito"
    formatado = f"{float(valor):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {formatado}"


def formatar_desconto(desconto: int | None) -> Text:
    """Estiliza o percentual de desconto conforme a faixa promocional."""
    pct = int(desconto or 0)
    if pct <= 0:
        return Text("-", style="dim")
    if pct >= 40:
        return Text(f"-{pct}%", style="bold green")
    if pct >= 20:
        return Text(f"-{pct}%", style="bold yellow")
    return Text(f"-{pct}%", style="cyan")


def formatar_data_iso(timestamp: str | None) -> str:
    """Converte timestamp ISO-8601 UTC para exibição compacta na tabela."""
    if not timestamp:
        return "-"
    limpo = timestamp.strip().replace("T", " ")
    if limpo.endswith("Z"):
        limpo = limpo[:-1] + " UTC"
    return limpo


def render_jogos_table(
    jogos: list[dict[str, Any]],
    *,
    titulo: str = "PSN Price Monitor — Jogos",
    mostrar_status: bool = False,
) -> Table:
    """Constrói uma tabela Rich legível com a listagem de jogos e ofertas."""
    table = Table(
        title=titulo,
        box=box.ROUNDED,
        header_style="bold cyan",
        show_lines=False,
        pad_edge=False,
    )
    table.add_column("PSN ID", style="dim", ratio=1, overflow="fold")
    table.add_column("Título", style="bold white", ratio=2, overflow="fold")
    table.add_column("Plat.", style="magenta", justify="center", no_wrap=True)
    table.add_column("Atual", justify="right", style="bold green", no_wrap=True)
    table.add_column("Original", justify="right", style="dim", no_wrap=True)
    table.add_column("Desc.", justify="right", no_wrap=True)
    table.add_column("Alvo", justify="right", style="yellow", no_wrap=True)

    for jogo in jogos:
        preco_atual = jogo.get("preco_atual")
        preco_alvo = jogo.get("preco_alvo")
        preco_texto = Text(formatar_brl(preco_atual))
        if preco_atual is not None and preco_alvo is not None and float(preco_atual) <= float(preco_alvo):
            preco_texto.stylize("bold bright_green")
        elif preco_atual is not None:
            preco_texto.stylize("bold white")
        else:
            preco_texto.stylize("dim")

        titulo_texto = Text(str(jogo.get("titulo") or "-"), style="bold white")
        if mostrar_status and not bool(jogo.get("ativo", True)):
            titulo_texto.append(" (Inativo)", style="bold red")

        table.add_row(
            str(jogo.get("psn_id") or "-"),
            titulo_texto,
            str(jogo.get("plataforma") or "-"),
            preco_texto,
            formatar_brl(jogo.get("preco_original")),
            formatar_desconto(jogo.get("desconto_percentual")),
            formatar_brl(preco_alvo),
        )

    return table


def render_jogo_detalhe(jogo: dict[str, Any]) -> Panel:
    """Constrói um painel Rich com todos os detalhes de um jogo monitorado."""
    ativo = bool(jogo.get("ativo", True))
    status_str = "[green]Ativo[/green]" if ativo else "[red]Inativo[/red]"
    desconto = int(jogo.get("desconto_percentual") or 0)
    desconto_str = f"[bold green]-{desconto}%[/bold green]" if desconto > 0 else "[dim]0%[/dim]"

    linhas = [
        f"[bold cyan]PSN ID:[/bold cyan] {jogo.get('psn_id', '-')}",
        f"[bold cyan]Plataforma:[/bold cyan] {jogo.get('plataforma') or '-'}",
        f"[bold cyan]Preço Atual:[/bold cyan] [bold]{formatar_brl(jogo.get('preco_atual'))}[/bold]",
        f"[bold cyan]Preço Original:[/bold cyan] {formatar_brl(jogo.get('preco_original'))}",
        f"[bold cyan]Desconto:[/bold cyan] {desconto_str}",
        f"[bold cyan]Preço Alvo:[/bold cyan] {formatar_brl(jogo.get('preco_alvo'))}",
        f"[bold cyan]Status:[/bold cyan] {status_str}",
        f"[bold cyan]Atualizado em:[/bold cyan] {formatar_data_iso(jogo.get('atualizado_em'))}",
        f"[bold cyan]URL:[/bold cyan] {jogo.get('url', '-')}",
    ]

    return Panel(
        "\n".join(linhas),
        title=f"[bold white]{jogo.get('titulo', 'Jogo')}[/bold white]",
        border_style="cyan",
        expand=False,
    )


def render_historico(historico_data: dict[str, Any]) -> tuple[Panel, Table]:
    """Constrói um painel resumo (com menor preço histórico) e tabela da linha do tempo."""
    titulo = str(historico_data.get("titulo") or "Jogo")
    psn_id = str(historico_data.get("psn_id") or "-")
    preco_atual = historico_data.get("preco_atual")
    preco_alvo = historico_data.get("preco_alvo")
    menor_preco = historico_data.get("menor_preco_historico")
    total_registros = int(historico_data.get("total_registros") or 0)
    registros = list(historico_data.get("historico") or [])

    eh_menor_agora = (
        preco_atual is not None
        and menor_preco is not None
        and float(preco_atual) <= float(menor_preco) + 0.009
    )
    destaque = " [bold bright_green](Menor preço histórico atual!)[/bold bright_green]" if eh_menor_agora else ""

    resumo = Panel(
        "\n".join(
            [
                f"[bold cyan]PSN ID:[/bold cyan] {psn_id}",
                f"[bold cyan]Preço Atual:[/bold cyan] [bold]{formatar_brl(preco_atual)}[/bold]{destaque}",
                f"[bold cyan]Menor Preço Histórico:[/bold cyan] [bold green]{formatar_brl(menor_preco)}[/bold green]",
                f"[bold cyan]Preço Alvo:[/bold cyan] {formatar_brl(preco_alvo)}",
                f"[bold cyan]Registros Coletados:[/bold cyan] {total_registros}",
            ]
        ),
        title=f"[bold white]Histórico de Preços — {titulo}[/bold white]",
        border_style="green" if eh_menor_agora else "cyan",
        expand=False,
    )

    table = Table(
        title="Evolução de Preços",
        box=box.ROUNDED,
        header_style="bold cyan",
    )
    table.add_column("Data da Coleta", style="white", no_wrap=True)
    table.add_column("Preço", justify="right", no_wrap=True)
    table.add_column("Preço Original", justify="right", style="dim", no_wrap=True)
    table.add_column("Desconto", justify="right", no_wrap=True)
    table.add_column("Destaque", justify="center", no_wrap=True)

    for item in registros:
        preco_item = item.get("preco_atual")
        is_min = (
            preco_item is not None
            and menor_preco is not None
            and abs(float(preco_item) - float(menor_preco)) <= 0.009
        )
        preco_cell = Text(
            formatar_brl(preco_item),
            style="bold bright_green" if is_min else "white",
        )
        badge = Text("Menor preço", style="bold green") if is_min else Text("-", style="dim")

        table.add_row(
            formatar_data_iso(item.get("coletado_em")),
            preco_cell,
            formatar_brl(item.get("preco_original")),
            formatar_desconto(item.get("desconto_percentual")),
            badge,
        )

    return resumo, table

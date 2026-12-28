# ADR 0003 — CLI consumindo a API via HTTP

- **Status:** Aceito
- **Data:** 2026-12-27

## Contexto

Na Fase 2, o projeto terá uma CLI em Typer + Rich para pesquisar jogos por nome, preço máximo e desconto. A CLI poderia ler o arquivo SQLite diretamente ou consumir os endpoints da API FastAPI criada na Fase 1.

## Decisão

Fazer a camada `src/cli` consumir exclusivamente a **API REST via HTTP** (usando `httpx` e `API_BASE_URL`), sem importar `src/database` nem acessar o arquivo SQLite diretamente.

## Motivos

- **Desacoplamento arquitetural:** separa a apresentação (CLI) do mecanismo de persistência (SQLite), permitindo evoluir o banco sem quebrar a CLI.
- **Fonte única de verdade:** filtros, validações e regras de formatação de domínio ficam concentrados na API.
- **Menos risco de lock no SQLite:** apenas os componentes de backend (`src/scraper` e `src/api`) tocam o banco.
- **Pronto para uso remoto:** a CLI funciona tanto contra `localhost` quanto contra uma instância hospedada da API apenas mudando `API_BASE_URL`.

## Consequências

- **Positivas:** arquitetura limpa, reutilização real da API construída na Fase 1 e fácil substituição/adição de outros clientes no futuro (bot, frontend web).
- **Trade-offs:** a API precisa estar em execução para a CLI responder, e a CLI deve tratar adequadamente erros de rede/API offline com mensagens claras no terminal.

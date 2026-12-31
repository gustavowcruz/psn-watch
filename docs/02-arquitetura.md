# 02 — Arquitetura do Sistema

Este documento descreve a arquitetura geral do **PSN Price Monitor** (Fases 1 e 2), as responsabilidades de cada módulo em `src/` e o modelo relacional do banco SQLite.

---

## 1. Arquitetura Geral

A solução é dividida em quatro módulos independentes em `src/`:

- **`src/scraper` (Fase 1):** consulta a PS Store, normaliza os dados, persiste via `src/database` (evitando duplicatas e gravando histórico) e dispara alertas via Discord Webhook (Rich Embed).
- **`src/database` (Fase 1):** centraliza a conexão com o SQLite, criação do schema e operações de leitura/escrita.
- **`src/api` (Fase 1):** expõe os dados e o gerenciamento de jogos monitorados (CRUD completo) via FastAPI, com Swagger bem documentado em `/docs` (tags, summaries e exemplos).
- **`src/cli` (Fase 2):** interface de terminal feita com Typer + Rich que consome exclusivamente a API via HTTP (sem acesso direto ao SQLite).

```mermaid
flowchart LR
    PSStore["PS Store (Web / API)"]
    Discord["Discord Webhook (Rich Embed)"]
    User["Usuário"]

    subgraph Fase1["Fase 1 — Coleta, Persistência e API"]
        Scraper["src/scraper (Worker / Scraper)"]
        Database["src/database (Camada SQLite)"]
        SQLite[("SQLite (psn_price_monitor.db)")]
        API["src/api (FastAPI + Swagger /docs)"]
    end

    subgraph Fase2["Fase 2 — Interface CLI"]
        CLI["src/cli (Typer + Rich)"]
    end

    PSStore -->|"Coleta preços e descontos"| Scraper
    Scraper -->|"Upsert jogos + histórico + log alertas"| Database
    Database <-->|"SQL"| SQLite
    Scraper -->|"POST JSON (Rich Embed)"| Discord
    API <-->|"CRUD completo (jogos e histórico)"| Database
    CLI -->|"HTTP REST (GET /jogos, filtros)"| API

    User -->|"Recebe alertas"| Discord
    User -->|"Explora /docs"| API
    User -->|"Pesquisa por nome, preço e desconto"| CLI
```

---

## 2. Modelo de Dados (SQLite)

O banco possui três tabelas principais para garantir:
1. **Sem duplicatas de jogos:** restrição `UNIQUE` em `jogos.psn_id`.
2. **Histórico de preços:** tabela `historico_precos` registra a evolução temporal dos preços de cada jogo.
3. **Controle de notificações:** tabela `notificacoes_enviadas` registra alertas enviados ao Discord para impedir spam sobre a mesma oferta.

```mermaid
erDiagram
    jogos {
        INTEGER id PK
        TEXT psn_id UK "ID único do produto na PS Store"
        TEXT titulo
        TEXT url
        TEXT imagem_url
        TEXT plataforma "PS4, PS5, PS4/PS5"
        REAL preco_atual
        REAL preco_alvo
        REAL preco_original
        INTEGER desconto_percentual
        INTEGER ativo
        DATETIME criado_em
        DATETIME atualizado_em
    }

    historico_precos {
        INTEGER id PK
        INTEGER jogo_id FK
        REAL preco_atual
        REAL preco_original
        INTEGER desconto_percentual
        DATETIME coletado_em
    }

    notificacoes_enviadas {
        INTEGER id PK
        INTEGER jogo_id FK
        REAL preco_notificado
        INTEGER desconto_notificado
        TEXT canal "ex: discord_webhook"
        INTEGER status_http
        DATETIME enviado_em
    }

    jogos ||--o{ historico_precos : "possui"
    jogos ||--o{ notificacoes_enviadas : "gera"
```

---

## 3. Fluxo de Dados e Regras Anti-Duplicidade (Planejado)

1. **Coleta (`src/scraper`):** obtém os jogos da PS Store e normaliza identificador (`psn_id`), título, preços e percentual de desconto.
2. **Upsert (`jogos`):** se `psn_id` já existir, atualiza preço atual, desconto e `atualizado_em`; caso contrário, insere novo registro.
3. **Histórico (`historico_precos`):** insere novo registro na primeira coleta do jogo ou quando `preco_atual` / `desconto_percentual` mudar em relação ao último registro salvo.
4. **Alerta (`notificacoes_enviadas` + Discord):** antes de disparar o Webhook, verifica se já existe notificação recente para o mesmo `jogo_id` com o mesmo `preco_notificado`. Após envio bem-sucedido, registra o evento na tabela.
5. **Consulta (`src/api` -> `src/cli`):** a API oferece filtros por nome, preço máximo e desconto mínimo; a CLI consome esses endpoints via `httpx` e renderiza tabelas com `Rich`.

---

## 4. Decisões Arquiteturais (ADRs)

- [ADR 0001 — Uso de FastAPI](adr/0001-uso-de-fastapi.md)
- [ADR 0002 — SQLite em vez de JSON](adr/0002-sqlite-em-vez-de-json.md)
- [ADR 0003 — CLI consumindo a API via HTTP](adr/0003-cli-consumindo-api-via-http.md)

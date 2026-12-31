# PSN Price Monitor (`psn-watch`)

Monitor de preços da **PlayStation Store** com histórico em **SQLite**, **API REST (FastAPI)** documentada em OpenAPI/Swagger, **alertas via Discord Webhook (Rich Embed)** sem spam e **CLI em Typer + Rich** consumindo a API exclusivamente via HTTP.

---

## Funcionalidades

- **Persistência SQLite (`src/database`):** cadastro sem duplicatas por `psn_id`, histórico automático de variação de preços (`historico_precos`), soft delete (`ativo = 0`) e controle anti-duplicação de alertas (`notificacoes_enviadas`).
- **API REST FastAPI (`src/api`):** endpoints documentados em `/docs` (Swagger) e `/redoc`, com filtros por nome, preço máximo (`max_price`), desconto mínimo (`min_discount`) e consulta do menor preço histórico.
- **Scraper + Alertas Discord (`src/scraper`):** coleta sob demanda ou periódica (`--loop`) da PS Store com timeout configurável, retry exponencial e envio de **Rich Embed** para o Discord quando um jogo atinge o preço alvo, sofre queda real de preço ou atinge o desconto mínimo configurado.
- **CLI (`src/cli`):** interface de terminal com **Typer + Rich** para consultar ofertas e histórico de preços consumindo exclusivamente a API via HTTP (`httpx`), sem acesso direto ao SQLite.

---

## Estrutura do Projeto

```text
psn-watch/
├── docs/
│   ├── 01-requisitos-e-empatia.md
│   ├── 02-arquitetura.md
│   └── adr/
│       ├── 0001-uso-de-fastapi.md
│       ├── 0002-sqlite-em-vez-de-json.md
│       └── 0003-cli-consumindo-api-via-http.md
├── src/
│   ├── api/        # FastAPI, schemas Pydantic e rotas REST
│   ├── cli/        # CLI em Typer + Rich (cliente HTTP)
│   ├── database/   # Conexão SQLite, schema e repositório CRUD
│   └── scraper/    # Coleta da PS Store, worker e Discord Webhook
├── tests/          # Testes unitários, arquiteturais e de integração
├── .env.example
├── Makefile
└── requirements.txt
```

---

## Pré-requisitos e Instalação

1. Crie e ative o ambiente virtual (Python 3.11+):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Instale as dependências:

```powershell
python -m pip install -r requirements.txt
```

3. Crie o arquivo `.env` a partir do modelo e preencha suas variáveis (como `DISCORD_WEBHOOK_URL`):

```powershell
Copy-Item .env.example .env
```

---

## Como Executar

> Caso tenha o `make` instalado no PATH (com o `.venv` ativo), você também pode usar os atalhos `make api`, `make scraper`, `make cli CLI_ARGS='...'` e `make test`.

### 1. API REST (FastAPI)

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

- Documentação Swagger: `http://127.0.0.1:8000/docs`
- Documentação ReDoc: `http://127.0.0.1:8000/redoc`

| Método | Endpoint | Descrição |
| --- | --- | --- |
| `GET` | `/health` | Verifica disponibilidade da API e do SQLite |
| `GET` | `/jogos` | Lista jogos ativos com filtros (`nome`, `max_price`, `min_discount`, `incluir_inativos`) |
| `GET` | `/jogos/{psn_id}` | Detalhes de um jogo específico |
| `GET` | `/jogos/{psn_id}/historico` | Histórico de preços e menor preço histórico |
| `POST` | `/jogos` | Cadastra novo jogo para monitoramento |
| `DELETE` | `/jogos/{psn_id}` | Desativa monitoramento do jogo (soft delete) |

### 2. Worker / Scraper da PS Store

```powershell
# Execução única (sob demanda) atualizando jogos ativos no SQLite
.\.venv\Scripts\python.exe -m src.scraper.main

# Testar sem enviar mensagens ao Discord
.\.venv\Scripts\python.exe -m src.scraper.main --dry-run

# Coletar uma URL específica da PS Store sob demanda
.\.venv\Scripts\python.exe -m src.scraper.main --url https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR

# Execução periódica (intervalo em minutos; padrão: SCRAPER_INTERVAL_MINUTES)
.\.venv\Scripts\python.exe -m src.scraper.main --loop --interval 60
```

### 3. CLI (Typer + Rich)

Com a API em execução em `API_BASE_URL` (padrão `http://127.0.0.1:8000`):

```powershell
# Verificar saúde da API
.\.venv\Scripts\python.exe -m src.cli.main status

# Pesquisar jogos por nome, preço máximo e desconto mínimo
.\.venv\Scripts\python.exe -m src.cli.main buscar "God of War" --max-price 150 --min-discount 20

# Ver detalhes de um jogo
.\.venv\Scripts\python.exe -m src.cli.main detalhe UP9000-CUSA07408_00-00000000GODOFWAR

# Consultar histórico e menor preço histórico
.\.venv\Scripts\python.exe -m src.cli.main historico UP9000-CUSA07408_00-00000000GODOFWAR

# Cadastrar ou desativar um jogo monitorado
.\.venv\Scripts\python.exe -m src.cli.main adicionar --psn-id UP9000-CUSA07408_00-00000000GODOFWAR --titulo "God of War" --url https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR --preco-alvo 79.9
.\.venv\Scripts\python.exe -m src.cli.main remover UP9000-CUSA07408_00-00000000GODOFWAR
```

---

## Testes Automatizados

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

A suíte cobre:
- **`tests/test_database.py`:** schema, deduplicação por `psn_id`, `upsert`, histórico de preços, soft delete e controle anti-duplicação de notificações.
- **`tests/test_api.py`:** endpoints REST, filtros, códigos HTTP (`200`, `201`, `404`, `409`) e OpenAPI (`/docs`, `/openapi.json`).
- **`tests/test_scraper.py`:** parsing da PS Store (`__NEXT_DATA__`, JSON-LD, DOM), retries HTTP, montagem de Rich Embed e ciclo completo do worker.
- **`tests/test_cli.py`:** guarda arquitetural (`RNF-02`: zero imports de `src.database`/`sqlite3` em `src/cli`), tratamento de API offline e testes ponta a ponta da CLI contra a API.

---

## Documentação Adicional

- [01 — Requisitos e Mapa de Empatia](docs/01-requisitos-e-empatia.md)
- [02 — Arquitetura do Sistema](docs/02-arquitetura.md)
- [ADR 0001 — Uso de FastAPI](docs/adr/0001-uso-de-fastapi.md)
- [ADR 0002 — SQLite em vez de JSON](docs/adr/0002-sqlite-em-vez-de-json.md)
- [ADR 0003 — CLI consumindo a API via HTTP](docs/adr/0003-cli-consumindo-api-via-http.md)

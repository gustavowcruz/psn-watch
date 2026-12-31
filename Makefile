PYTHON ?= python
API_HOST ?= 127.0.0.1
API_PORT ?= 8000
CLI_ARGS ?= --help

.PHONY: help install api scraper cli test

help:
	@echo "Comandos disponíveis — PSN Price Monitor:"
	@echo "  make install                       Instala as dependências em requirements.txt"
	@echo "  make api                           Sobe a API FastAPI (Swagger em /docs)"
	@echo "  make scraper                       Executa o worker/scraper da PS Store"
	@echo "  make cli CLI_ARGS='...'            Executa a CLI (Typer + Rich)"
	@echo "  make test                          Executa a suíte de testes automatizados"

install:
	$(PYTHON) -m pip install -r requirements.txt

# Entrypoints previstos para implementação nas Fases 1 e 2
api:
	$(PYTHON) -m uvicorn src.api.main:app --host $(API_HOST) --port $(API_PORT) --reload

scraper:
	$(PYTHON) -m src.scraper.main

cli:
	$(PYTHON) -m src.cli.main $(CLI_ARGS)

test:
	$(PYTHON) -m unittest discover -s tests -v

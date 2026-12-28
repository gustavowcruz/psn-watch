# ADR 0001 — Uso de FastAPI para a API REST

- **Status:** Aceito
- **Data:** 2026-12-27

## Contexto

Na Fase 1, o PSN Price Monitor precisa expor os dados coletados da PS Store por meio de uma API REST que será consumida pela CLI na Fase 2 e inspecionada manualmente via documentação interativa (`/docs`).

## Decisão

Adotar **FastAPI** (com Pydantic e Uvicorn) como framework web da camada `src/api`.

## Motivos

- **Documentação OpenAPI/Swagger nativa em `/docs`:** facilita adicionar `tags`, `summary`, `description` e exemplos diretamente nas rotas e modelos Pydantic.
- **Validação automática de entrada e saída:** reduz código boilerplate para filtros de busca (nome, preço máximo, desconto mínimo) e garante contratos previsíveis para a CLI.
- **Tipagem moderna em Python:** melhora legibilidade, autocomplete e manutenção do projeto.

## Consequências

- **Positivas:** contrato de API claro desde o início, testes simples com `TestClient` e ótima experiência para quem consome a API.
- **Trade-offs:** adiciona dependências como `fastapi`, `uvicorn` e `pydantic`, exigindo atenção à modelagem dos schemas para manter a documentação limpa.

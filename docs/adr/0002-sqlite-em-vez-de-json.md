# ADR 0002 — Uso de SQLite em vez de arquivos JSON

- **Status:** Aceito
- **Data:** 2026-12-27

## Contexto

O scraper precisa armazenar jogos sem duplicatas, manter o histórico de variação de preços ao longo do tempo e registrar notificações já enviadas ao Discord, enquanto a API realiza buscas com múltiplos filtros (nome, preço máximo e desconto).

## Decisão

Utilizar **SQLite** como banco de dados relacional embarcado em `src/database`, em vez de persistir os dados em arquivos JSON locais.

## Motivos

- **Integridade e deduplicação nativas:** chaves primárias, chaves estrangeiras e restrição `UNIQUE` em `jogos.psn_id` evitam duplicatas e dados órfãos.
- **Consultas eficientes com filtros:** SQL resolve facilmente filtros combinados, ordenação e histórico temporal sem carregar todo o arquivo em memória.
- **Escrita transacional:** evita corrupção de arquivo durante atualizações concorrentes ou interrupções do scraper.
- **Zero infraestrutura externa:** SQLite já vem na biblioteca padrão do Python (`sqlite3`) e roda em arquivo único local.

## Consequências

- **Positivas:** base sólida para histórico de preços, auditoria de alertas e futura migração para PostgreSQL caso o projeto cresça.
- **Trade-offs:** exige definição de schema e pequenos cuidados com concorrência de escrita (ex.: modo WAL) quando scraper e API rodarem simultaneamente.

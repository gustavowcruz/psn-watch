# 01 — Requisitos e Mapa de Empatia

Documento enxuto para alinhar o problema, o perfil de quem usa o **PSN Price Monitor** e o escopo das **Fases 1 e 2** antes da implementação.

---

## 1. Resumo do Produto

- **Projeto:** PSN Price Monitor
- **Objetivo principal:** Monitorar automaticamente quedas de preço na PS Store, manter histórico confiável em SQLite, alertar apenas promoções reais no Discord e expor os dados via API REST e CLI.
- **Fase 1 (Core):** Worker/scraper da PS Store + persistência em SQLite (com histórico e deduplicação) + API REST em FastAPI (`/docs`) + alertas no Discord (Rich Embed).
- **Fase 2 (Interface):** CLI em Typer + Rich consumindo a API via HTTP para consultar jogos por nome, preço máximo e desconto.

---

## 2. Mapa de Empatia

- **Persona / Usuário-alvo:** jogador de PlayStation que espera promoções para comprar jogos digitais.
- **Contexto de uso:** Acompanha promoções semanais no Discord ou faz buscas rápidas no terminal.

| Dimensão | Notas |
| --- | --- |
| **O que pensa e sente?** | Frustração ao perder uma promoção ou pagar caro antes de um desconto. |
| **O que vê?** | Listas longas e pouco filtráveis na PS Store, preços que mudam toda semana. |
| **O que ouve?** | Amigos comentando promoções de jogos, recomendações de jogos em oferta |
| **O que fala e faz?** | Abre a loja manualmente, consulta sites externos, anota jogos desejados. |
| **Dores** | Falta de histórico para saber se o preço é realmente bom. |
| **Ganhos esperados** | Alerta imediato só quando o preço cair de verdade, busca rápida por teto de preço e % de desconto. |

---

## 3. Requisitos Funcionais (RF)

### Fase 1 — Scraper, Banco, API e Discord

| ID | Descrição | Prioridade | Status |
| --- | --- | --- | --- |
| RF-01 | Coletar dados de jogos e preços da PS Store periodicamente ou sob demanda. | Alta | Concluído |
| RF-02 | Evitar cadastro duplicado de jogos usando identificador único da PS Store. | Alta | Concluído |
| RF-03 | Registrar histórico de preços sempre que houver nova coleta com alteração de valor/desconto. | Alta | Concluído |
| RF-04 | Expor endpoints REST em FastAPI para listar jogos, filtrar ofertas e consultar histórico de preços. | Alta | Concluído |
| RF-05 | Documentar automaticamente a API no Swagger (`/docs`) com tags, summaries e exemplos de resposta. | Alta | Concluído |
| RF-06 | Enviar alerta via Discord Webhook (Rich Embed) quando um jogo atingir critério de promoção/queda, sem reenviar alertas duplicados para o mesmo preço. | Média | Concluído |
| RF-07 | Permitir cadastrar e remover jogos monitorados (por URL ou ID da PS Store) via endpoint na API (`POST /jogos`, `DELETE /jogos/{id_psn}`). | Média | Concluído |

### Fase 2 — CLI (Typer + Rich)

| ID | Descrição | Prioridade | Status |
| --- | --- | --- | --- |
| RF-08 | Pesquisar jogos por nome diretamente pela CLI consumindo a API via HTTP. | Alta | Concluído |
| RF-09 | Filtrar jogos por preço máximo (`--max-price`) e desconto mínimo (`--min-discount`). | Alta | Concluído |
| RF-10 | Exibir resultados formatados em tabela legível no terminal com Rich. | Média | Concluído |
| RF-11 | Consultar o histórico de preços e o menor preço histórico de um jogo específico pela CLI. | Baixa | Concluído |

---

## 4. Requisitos Não Funcionais (RNF)

| ID | Categoria | Descrição | Critério de Aceite |
| --- | --- | --- | --- |
| RNF-01 | Confiabilidade | O scraper deve ser idempotente e tolerante a falhas temporárias de rede/HTTP. | Timeout configurável e log claro sem corromper o SQLite |
| RNF-02 | Desacoplamento | A CLI não pode acessar o arquivo SQLite diretamente; toda consulta passa pela API HTTP. | Zero imports de src/database em src/cli |
| RNF-03 | Manutenibilidade | Código modular separado em `api`, `scraper`, `cli` e `database`, com configuração via `.env`. | Nenhuma credencial ou URL de webhook hardcoded |
| RNF-04 | Usabilidade / DX | Documentação OpenAPI (`/docs`) clara e atalhos no `Makefile` para subir os módulos. | Endpoints com tags, summaries e schemas de exemplo |
| RNF-05 | Desempenho | Tempo de resposta ágil nas consultas locais filtradas. | p95 < 200ms para consultas paginadas/filtradas em uma base de até 1.000 jogos |

---

## 5. Fora de Escopo (por enquanto)

- autenticação multiusuário / login na API
- frontend web além do Swagger /docs
- monitoramento de outras lojas além da PS Store

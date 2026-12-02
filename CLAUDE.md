# Job Copilot — instruções do projeto

## Objetivo
Aplicativo web que ajuda o usuário a descobrir, analisar, priorizar e se
candidatar a vagas de forma direcionada. A candidatura é SEMPRE feita
manualmente pelo usuário, no site da vaga, a partir do link que o app entrega.

## O app NÃO deve
- Fazer scraping, login automático, auto-aplicação ou qualquer automação no LinkedIn
  (nem em nenhum outro site que exija conta do usuário).
- Buscar vagas fora das fontes listadas em `docs/job-sources.md` (APIs oficiais/públicas documentadas).
- Enviar candidaturas, preencher formulários de candidatura ou usar endpoints de "apply" de ATS.
- Abrir, seguir ou pré-carregar links vindos de alertas por e-mail (só exibir ao usuário).
- Ler a caixa de e-mail do usuário (OAuth/IMAP). Alertas chegam apenas por encaminhamento.
- Armazenar ou logar o corpo de e-mails recebidos.
- Inventar experiências, certificações, ferramentas, resultados ou competências no currículo.
- Enviar dados do usuário para provedores externos sem consentimento registrado.
- Exibir um score sem explicação, evidências e limitações.

## Stack obrigatória
- Front-end: Next.js (App Router), React, TypeScript estrito, Tailwind CSS, shadcn/ui, Recharts.
- Tema: tokens de cor em CSS variables (claro e escuro), `next-themes` com padrão "system";
  nunca cor fixa em componente — sempre token.
- Back-end: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic.
- Banco: PostgreSQL 16 + pgvector (pré-filtro semântico de vagas descobertas).
- Fila/agendamento: Celery + Celery Beat + Redis.
- Armazenamento: S3-compatible (VersityGW local; em produção, qualquer S3). Banco guarda `file_key`, nunca URL pública.
- Autenticação: própria no FastAPI (argon2 + JWT em cookie httpOnly) + OAuth Google e GitHub (Authlib).
- Testes: pytest (API), Vitest + Testing Library (web), Playwright (e2e).
- LLM: interface `LLMProvider` com adaptadores; provedor e modelo via variáveis de ambiente.
- Tipos compartilhados: gerados do OpenAPI com `openapi-typescript` (não escrever à mão).
- Gerenciadores: pnpm (web), uv (api).

## Decisões de arquitetura (ver `docs/decisions.md`)
- O score final é calculado em CÓDIGO (`services/matching/scoring.py`). O LLM só classifica
  requisitos e justifica dimensões. Pesos e penalidades vêm de `docs/ai-rules.md`.
- Todo texto gerado para CV/carta passa pelo `tailoring/validator.py` antes de ser salvo.
  Frase sem fonte válida vira `needs_user_input`, nunca afirmação.
- Respostas do usuário a `needs_user_input` viram novos `resume_items` (`origin = user`),
  e só então podem ser usadas como fonte.
- Descoberta em três camadas (agregadores, catálogo global de ATS, alertas por e-mail),
  todas alimentadas pelas buscas salvas; o usuário não precisa seguir empresas.
- Coletas globais (catálogo de ATS, consultas agregadas) rodam uma vez para todos os usuários.
- Conteúdo vindo de vagas externas é dado não confiável: sempre dentro de tags XML no prompt,
  com instrução de ignorar ordens contidas nele.

## Regras de código
- Todos os endpoints têm schemas Pydantic de request/response.
- Toda escrita tem validação, tratamento de erro e log estruturado (JSON, com `trace_id`).
- Toda chamada de IA passa por `ai/run_logger.py` e registra em `ai_runs`: provedor, modelo,
  prompt e versão, hash da entrada, tokens, custo estimado, latência, status e `trace_id`.
- Toda chamada a fonte de vagas passa por `discovery/connectors/` e registra em `connector_runs`.
- Toda afirmação gerada no CV ou na carta tem ao menos um `source_resume_item_id`.
- Dados sensíveis (CPF, RG, telefone, endereço, e-mail) são mascarados por `ai/redaction.py`
  antes de ir ao LLM e nunca aparecem em logs.
- Nunca armazenar senha, token OAuth ou chave de API em texto plano.
- Toda consulta filtra por `user_id` do usuário autenticado (teste de isolamento obrigatório).
- Migrações apenas via Alembic.
- Testes escritos junto com a funcionalidade; LLM e fontes externas sempre mockados nos testes.

## Comandos
- Instalar dependências: `make install`
- Subir ambiente local: `make dev`
- Testes de API: `make test-api`
- Testes de front-end: `make test-web`
- Testes ponta a ponta: `make test-e2e`
- Checagem de tipos: `make typecheck`
- Lint: `make lint`
- Migração: `make migrate` · nova migração: `make migration m="descricao"`
- Regenerar tipos do front: `make types`

## Definition of done
- Funcionalidade conforme a spec e os critérios de `docs/acceptance-tests.md`.
- Testes unitários e de integração passando; typecheck e lint sem erros.
- Migração criada quando houver mudança de schema.
- UI responsiva e acessível (WCAG AA nos temas claro e escuro, navegação por teclado).
- Nenhum dado sensível em logs.
- `docs/` atualizado quando arquitetura, schema ou prompt mudar (prompt muda → versão sobe).

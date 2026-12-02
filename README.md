# Job Copilot

App web que ajuda a descobrir, analisar, priorizar e preparar candidaturas a vagas,
com score de aderência explicável e currículo direcionado com rastreabilidade de cada frase.
A candidatura é sempre feita por você, no site da vaga: o app nunca automatiza nada
em LinkedIn ou outros sites.

Especificação completa em [`docs/`](docs) e regras do projeto em [`CLAUDE.md`](CLAUDE.md).

## Status

| Fase | Conteúdo | Status |
|---|---|---|
| 1 | Fundação: monorepo, Docker Compose, Makefile, CI | ✅ |
| 2 | Banco: modelos, migração inicial, schemas | ✅ |
| 3 | Autenticação, consentimentos, perfil, privacidade | ⏳ |
| 4–10 | Ver [`docs/kickoff-prompt.md`](docs/kickoff-prompt.md) | — |

## Pré-requisitos

- Docker com Docker Compose v2
- Para rodar testes fora do Docker: [uv](https://docs.astral.sh/uv/), Node 22+ e pnpm 10 (`corepack enable`)

## Subir o ambiente

```bash
make install   # cria o .env a partir do .env.example e instala dependências
make dev       # sobe db, redis, storage (S3 local), api, worker, beat e web
```

| Serviço | Endereço |
|---|---|
| Web | http://localhost:3000 |
| API | http://localhost:8000 · documentação em http://localhost:8000/docs |
| Saúde da API | http://localhost:8000/health |
| Storage S3 local (VersityGW) | http://localhost:7070 (chaves do `.env`) |

A página inicial mostra o "Status do ambiente": banco, fila e armazenamento devem aparecer como `ok`.

## Comandos

`make help` lista todos. Os principais:

| Comando | O que faz |
|---|---|
| `make dev` / `make up` | Sobe o ambiente (em primeiro plano / em segundo plano) |
| `make down` / `make clean` | Para os containers / para e apaga os dados locais |
| `make logs s=api` | Logs de um serviço |
| `make lint` | ruff + eslint |
| `make typecheck` | mypy + tsc |
| `make test` | Testes unitários da API e do front |
| `make test-api-integration` | Testes da API contra Postgres e Redis reais (com `make up` rodando) |
| `make migrate` / `make migration m="..."` | Aplica / cria migrações Alembic |
| `make types` | Regera os tipos TypeScript a partir do OpenAPI da API |

## Estrutura

```
apps/web/               Next.js (App Router) + TypeScript + Tailwind + shadcn/ui
services/api/           FastAPI + SQLAlchemy 2 + Alembic + Celery (uv)
packages/shared-types/  Tipos TS gerados do OpenAPI (não editar à mão)
infra/                  Docker Compose e scripts de banco
docs/                   Especificação, decisões, prompts de IA e critérios de aceite
```

## Segurança

- Nunca commite o `.env`. Os valores do `.env.example` servem só para desenvolvimento local.
- Logs são JSON com `trace_id` e mascaram campos sensíveis (e-mail, telefone, senha, tokens).
- O `/health` informa só o tipo de erro de cada dependência, nunca a mensagem (que pode conter credenciais).

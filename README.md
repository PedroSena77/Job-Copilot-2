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
| 3a | Cadastro, login, confirmação de e-mail, recuperação de senha | ✅ |
| 3b | Login com Google e GitHub ([como ativar](docs/oauth-setup.md)) | ✅ |
| 3c | Boas-vindas com consentimentos, perfil, configurações, baixar e excluir dados | ✅ |
| 4 | Upload do currículo (PDF/DOCX), leitura com IA e revisão item por item | ✅ |
| 5 | Importar vagas (texto, arquivo, link), leitura com IA e edição | ✅ |
| 6 | Análise de aderência vaga × currículo (nota explicada, fórmula em código) | ✅ |
| 7a | CV direcionado: geração verificada e revisão frase a frase | ✅ |
| 7b | Checagem de ATS e exportação (Word e PDF) | ✅ |
| 7c | Carta de apresentação | ✅ |
| 8a | Busca automática: buscas salvas, catálogo Greenhouse/Lever, pré-filtro, Descobertas | ✅ |
| 8b | Agregadores (Jooble, Adzuna) | ⏳ |
| 8c | Alertas por e-mail encaminhados | ⏳ |
| 8–10 | Ver [`docs/kickoff-prompt.md`](docs/kickoff-prompt.md) | — |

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
| Caixa de e-mails de teste (Mailpit) | http://localhost:8025 |
| Storage S3 local (VersityGW) | http://localhost:7070 (chaves do `.env`) |

Abra http://localhost:3000, crie uma conta e confirme o e-mail pelo link que aparece no Mailpit (http://localhost:8025). Depois de entrar, a página inicial mostra o "Status do ambiente": banco, fila e armazenamento devem aparecer como `ok`.

## IA

Por padrão o ambiente usa uma **IA simulada** (`LLM_PROVIDER=fake`): gratuita, lê currículos
por regras simples e serve para conhecer o fluxo. O app avisa sempre que ela está em uso.

Para usar uma IA de verdade, edite o `.env` (nunca envie esse arquivo ao GitHub):

```bash
LLM_PROVIDER=anthropic          # ou openai_compatible
LLM_MODEL=claude-haiku-5-5      # o modelo mais barato já resolve a leitura do CV
LLM_API_KEY=sua-chave-aqui
# LLM_BASE_URL=...              # só para openai_compatible
```

Cada chamada fica registrada (`ai_runs`) com tokens e custo estimado, e há um teto mensal
por usuário (padrão US$ 5). Telefone, e-mail, CPF e endereço são mascarados antes do envio.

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

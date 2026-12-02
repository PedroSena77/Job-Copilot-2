# Status do projeto (passagem de contexto)

Atualizado em 2026-12-02. Leia junto com `CLAUDE.md` e `docs/decisions.md`.

## Onde estamos
- Fase 0 (documentação): concluída e aprovada.
- Fase 1 (fundação): implementada na branch `fase-1-fundacao`, 4 commits sobre `main`.
- Próxima: fase 2 (modelos SQLAlchemy, migração inicial, schemas Pydantic, `make types`).

## Verificado na fase 1
- `make lint`, `make typecheck`, `make test` (7 testes API, 8 web) sem erros.
- Integração real: Postgres 16 + pgvector e Redis (`make test-api-integration`).
- `pnpm --filter @job-copilot/web build` compila; `alembic upgrade head` roda num banco limpo.
- Front + API rodando juntos: tema claro/escuro e painel "Status do ambiente" conferidos por screenshot.

## NÃO verificado ainda
- `make dev` com Docker Compose completo (o ambiente onde foi construído não tinha Docker).
  O job `compose` do CI sobe tudo e checa `/health` e o front: é a primeira coisa a confirmar
  depois do push. Pontos a observar se falhar: healthcheck do MinIO (`mc ready local`),
  `minio-setup`, volume de `src` no container `web`.

## Decisões técnicas tomadas na implementação (além de docs/decisions.md)
- TypeScript fixado em `~6.0.3`: typescript-eslint e eslint-config-next exigem `<6.1`.
- ESLint 9 com flat config (`eslint-config-next` 16); `next lint` não existe mais no Next 16.
- Fontes Inter e Space Grotesk via `@fontsource-variable` (empacotadas), não `next/font/google`:
  evita dependência de rede no build e requisições ao Google.
- Tokens de cor em `apps/web/src/app/globals.css` (claro e escuro), espelhando a prévia de design;
  `next-themes` com `storageKey="jc-theme"` e padrão `system`.
- `/health` expõe só o tipo da exceção de cada dependência, nunca a mensagem.
- Logs: structlog JSON, `trace_id` por requisição (header `X-Trace-Id`), mascaramento de chaves sensíveis.
- `NEXT_PUBLIC_API_URL` é embutida no build do Next; em dev vem do Compose.
- Testes marcados `integration` só rodam com `DATABASE_URL` e `REDIS_URL` definidos (CI define).

## Prévia de design
As telas de referência (Descobertas, Vaga e análise, Editor do CV com painel de ATS, Pipeline,
Fontes de vagas) foram desenhadas num canvas da conta anterior. O comportamento delas está
descrito em `docs/product-spec.md`, `docs/ai-rules.md` (ATS e score) e `docs/job-sources.md`.

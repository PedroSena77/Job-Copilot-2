# Status do projeto (passagem de contexto)

Atualizado em 2026-12-03. Leia junto com `CLAUDE.md` e `docs/decisions.md`.

## Onde estamos
- Fase 0 (documentação): concluída e aprovada.
- Fase 1 (fundação): concluída e validada no CI (Docker Compose incluso).
- Fase 2 (banco): 29 tabelas em `app/models/`, migração `0001_esquema_inicial`, schemas em
  `app/schemas/`, sessão em `app/db/session.py`. 32 testes da API (inclui Postgres real).
- Fase 3a (cadastro/login): API em `app/api/v1/auth.py` + `app/services/auth.py`, migração 0002
  (`auth_sessions`, `email_tokens`), telas em `apps/web/src/app/(auth)/`, páginas do app protegidas
  por `AuthGuard`. 44 testes da API, 19 do front, fluxo completo validado no navegador.
- Fase 3b (login com Google/GitHub): `app/services/oauth.py`, rotas `/api/v1/auth/oauth/*`,
  botões em `components/auth/oauth-buttons.tsx`, guia em `docs/oauth-setup.md`. 55 testes da API,
  22 do front. Para usar de verdade, criar os apps nos provedores (guia).
- Fase 3c (privacidade): `app/services/privacy.py`, rotas `/api/v1/consents`, `/api/v1/profile`,
  `/api/v1/me` (PATCH, DELETE, /export); dependência `require_consent` pronta para a fase 4.
  Front: `/boas-vindas`, `/configuracoes`, `/privacidade`. 67 testes da API, 27 do front.
- Pendente antes de publicar: texto jurídico completo dos termos de uso e da política de privacidade.
- Fase 4 (currículo): camada de IA em `app/ai/` (provedores anthropic, openai_compatible e fake;
  `runner.run_structured` com registro em `ai_runs`, nova tentativa, teto mensal; mascaramento em
  `redaction.py`), leitura de PDF/DOCX em `app/services/documents.py`, fluxo em
  `app/services/resumes.py`, tarefa Celery `resumes.extract`, rotas `/api/v1/resumes`,
  `/api/v1/resume-items`, `/api/v1/ai/status`. Front: `/curriculos` e `/curriculos/[id]`
  (revisão item por item). 89 testes da API, 33 do front, fluxo validado no navegador com a IA
  simulada. Para IA real: preencher `LLM_*` no `.env` (ver README).
- Fase 5 (vagas manuais): `app/services/fetch.py` (leitura segura de um link: SSRF, domínios
  bloqueados, robots.txt, APIs de Greenhouse/Lever, schema.org JobPosting), `app/services/jobs.py`,
  IA simulada para vagas em `app/ai/fake_job.py`, tarefa `jobs.extract`, rotas `/api/v1/jobs*` e
  `/api/v1/job-requirements/*`. Front: `/oportunidades` (colar texto, colar link, enviar arquivo) e
  `/oportunidades/[id]` (requisitos com trecho da vaga, palavras-chave de ATS, edição).
  143 testes da API, 40 do front, fluxo validado no navegador (11 passos).
- Fase 6 (aderência): fórmula v1 em `app/services/matching/scoring.py` (funções puras, 27 testes
  com casos calculados à mão), orquestração e validação de fontes em
  `app/services/matching/service.py`, IA simulada em `app/ai/fake_match.py`, rotas
  `POST/GET /api/v1/jobs/{id}/match`, nota na lista de vagas. Front: painel de aderência na tela da
  vaga (nota, conta, dimensões, lacunas críticas, requisito por requisito com link para o item do
  CV, perguntas, limitações, aviso de estimativa). 177 testes da API, 45 do front, fluxo validado
  no navegador (10 passos).
- Fase 7a (CV direcionado): verificador em `app/services/tailoring/validator.py` (11 testes de
  regra), geração e revisão em `app/services/tailoring/service.py`, IA simulada em
  `app/ai/fake_tailor.py`, rotas `/api/v1/jobs/{id}/tailored-resume`, `/api/v1/tailored-changes/*`,
  `/api/v1/tailored-resumes/*`. Front: `/oportunidades/[id]/cv` (frases com fonte, alertas,
  aprovar/editar/rejeitar, perguntas que viram itens do CV, frases barradas). 194 testes da API,
  49 do front, fluxo validado no navegador (9 passos).
- Fase 7b (ATS e exportação): `app/services/ats/ats_check.py` (cobertura, presente/comprovável/sem
  evidência, excesso de repetição), `app/services/export/` (montagem do CV só com frases aprovadas,
  DOCX e PDF, checagens de formato relendo o arquivo), tabela `cv_contacts` (migração 0003), rotas
  `/api/v1/profile/contact`, `/api/v1/tailored-resumes/{id}/exports`, `/api/v1/exports/{id}/download`.
  Front: seção de contato em Configurações; painéis de ATS e exportação no CV direcionado.
  204 testes da API, 54 do front, fluxo validado no navegador com download real (8 passos).
- Fase 7c (carta): `app/services/tailoring/cover_letter.py` (geração verificada, revisão frase a
  frase, texto final editável e verificado, exportação DOCX/PDF), IA simulada em
  `app/ai/fake_cover.py`, rotas `/api/v1/jobs/{id}/cover-letter` e `/api/v1/cover-letters/*`.
  Front: `/oportunidades/[id]/carta`. 207 testes da API, 57 do front, fluxo validado no navegador
  com download e "copiar texto" (8 passos).
- Fase 8a (descoberta): `app/services/discovery/` (catálogo e coleta em `catalog.py`, leitura das
  APIs públicas em `ats_clients.py`, pré-filtro v1 por texto em `prefilter.py`, buscas/seguir/
  importar em `service.py`, semente em `seed_boards.json`), tarefas `discovery.collect_boards`
  (beat a cada hora) e `discovery.expire` (diária), rotas `/api/v1/saved-searches`,
  `/api/v1/company-follows`, `/api/v1/discovered-jobs`, `/api/v1/discovery/status`. Front: `/`
  (Descobertas) e `/fontes`. 232 testes da API, 63 do front, fluxo validado no navegador (8 passos,
  com o catálogo alimentado por respostas simuladas; a rede deste ambiente não acessa Greenhouse/Lever).
- Próxima: fase 8b (agregadores Jooble e Adzuna; chaves gratuitas criadas pelo usuário).
- Repositório oficial: https://github.com/PedroSena77/Job-Copilot-2 (envio manual pelo navegador).

## Verificado na fase 1
- `make lint`, `make typecheck`, `make test` (7 testes API, 8 web) sem erros.
- Integração real: Postgres 16 + pgvector e Redis (`make test-api-integration`).
- `pnpm --filter @job-copilot/web build` compila; `alembic upgrade head` roda num banco limpo.
- Front + API rodando juntos: tema claro/escuro e painel "Status do ambiente" conferidos por screenshot.

## NÃO verificado ainda
- `make dev` com Docker Compose completo (o ambiente onde foi construído não tinha Docker).
  O job `compose` do CI sobe tudo e checa `/health` e o front.
  Primeira execução falhou porque as imagens da MinIO saíram do Docker Hub; trocado por
  VersityGW (decisão #26). Ponto a observar: volume de `src` no container `web`.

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

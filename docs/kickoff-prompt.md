# Prompt de execução por fase

Use um prompt por fase. Não peça o app inteiro de uma vez.

## Modelo
```
<task>
Execute a fase {{N}} do Job Copilot: {{NOME_DA_FASE}}.

Antes de codar, leia: CLAUDE.md, docs/decisions.md e os documentos relevantes da fase
(lista abaixo). Siga as decisões já aceitas; se algo precisar mudar, pare e pergunte.

Entregáveis: {{ENTREGAVEIS}}
Critérios de aceite: seções {{SECOES}} de docs/acceptance-tests.md.
Verificação: {{COMANDOS}} devem passar sem erros.

Ao terminar, informe: o que foi feito, como verificar, o que ficou fora e riscos.
</task>
```

## Fases
| # | Fase | Docs principais | Verificação |
|---|---|---|---|
| 1 | Fundação: monorepo, Docker Compose (Postgres+pgvector, Redis, storage S3, api, worker, beat, web), Makefile, `.env.example`, CI, README | CLAUDE.md, decisions.md | `make dev`, `/health`, CI verde |
| 2 | Banco: modelos SQLAlchemy, migração inicial, schemas Pydantic, geração de tipos TS | data-model.md | `make migrate`, `make test-api`, `make types` |
| 3 | Conta: autenticação, OAuth, consentimentos, perfil, exclusão/exportação de dados | acceptance-tests (Conta, Privacidade) | `make test-api`, `make test-web` |
| 4 | CV: upload, parsing, camada LLM + `ai_runs` + redaction, extração e revisão | prompts/extract-resume.md, ai-rules.md | testes com LLM mockado |
| 5 | Vagas manuais: texto, arquivo, URL (SSRF), extração editável | prompts/extract-job.md, job-sources.md | testes SSRF e prompt injection |
| 6 | Matching: classificação, `scoring.py`, tela de análise | prompts/match-job-resume.md, ai-rules.md | testes unitários da fórmula |
| 7 | CV direcionado e carta: geração, validador, revisão, exportação | prompts/tailor-resume.md, prompts/cover-letter.md | testes do validador, e2e de exportação |
| 8a | Descoberta base: buscas salvas, agregadores, dedupe, embeddings, pré-filtro, caixa de descobertas, resumo | job-sources.md (camada 1) | testes com conectores mockados |
| 8b | Catálogo global de ATS: extração de tokens, validação, coleta centralizada, cruzamento com buscas | job-sources.md (camada 2) | testes de catálogo |
| 8c | Alertas por e-mail: endereço, webhook, verificação, parsers, normalização de links | job-sources.md (camada 3) | testes com fixtures reais e capturador de logs |
| 9 | Pipeline, follow-ups, notificações e dashboard | acceptance-tests (Pipeline, Dashboard) | `make test-e2e` |
| 10 | Endurecimento: rate limit, orçamento de IA, observabilidade, acessibilidade | ai-rules.md | e2e completo |

Fluxo ponta a ponta de referência ao fim da fase 7:
upload de CV → importar vaga → score → lacunas → CV direcionado → revisão → exportação.
Ao fim da fase 8: busca salva / alerta encaminhado → descoberta → analisar → preparar → abrir link → registrar candidatura.

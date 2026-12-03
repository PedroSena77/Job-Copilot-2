# Data Model

Convenções:
- Toda tabela tem `id UUID PK`, `created_at TIMESTAMPTZ` e, se editável, `updated_at TIMESTAMPTZ`.
- Toda tabela de dados do usuário tem `user_id` (direta ou via pai) com `ON DELETE CASCADE`.
- Enums como `TEXT` + `CHECK` (valores internos em inglês; rótulos da UI em português).
- Arquivos: o banco guarda `file_key` do S3; downloads usam URL assinada temporária.

## Identidade e privacidade

### users
- email TEXT UNIQUE NOT NULL
- password_hash TEXT NULL -- argon2; NULL quando a conta é só OAuth
- full_name TEXT
- email_verified_at TIMESTAMPTZ NULL
- ai_monthly_budget_usd NUMERIC NOT NULL DEFAULT 5
- updated_at

### oauth_accounts
- user_id UUID FK -> users.id
- provider TEXT -- google, github
- provider_account_id TEXT
- UNIQUE (provider, provider_account_id)
- Tokens de acesso do provedor NÃO são armazenados (só usamos identidade).

### consents
- user_id UUID FK -> users.id
- purpose TEXT -- terms, ai_processing, job_discovery, email_alerts, email_notifications, model_training
- policy_version TEXT
- granted BOOLEAN
- granted_at TIMESTAMPTZ
- revoked_at TIMESTAMPTZ NULL
- Registro imutável: mudança de consentimento cria nova linha.

### profiles
- user_id UUID FK -> users.id UNIQUE
- target_roles JSONB
- seniority TEXT -- internship, junior, mid, senior, specialist, leadership
- locations JSONB
- work_modes JSONB -- onsite, hybrid, remote
- salary_expectation JSONB
- languages JSONB -- [{language, level}]
- industries JSONB
- constraints JSONB
- embedding VECTOR(N) NULL -- perfil + CV base, usado no pré-filtro
- updated_at

### cv_contacts
Dados que vão no topo do CV exportado. Ficam só no app e no arquivo; NUNCA vão para a IA.
- user_id UUID FK -> users.id UNIQUE
- full_name TEXT
- email, phone, city, linkedin_url, website_url TEXT NULL
- created_at, updated_at

## Currículo

### resumes
- user_id UUID FK -> users.id
- title TEXT
- file_key TEXT NULL
- mime_type TEXT NULL
- raw_text TEXT NULL
- parsed JSONB NULL -- saída bruta da extração (auditoria)
- status TEXT -- uploaded, parsing, needs_review, ready, failed
- is_base BOOLEAN -- no máximo um base por usuário (índice parcial único)
- updated_at

### resume_items
- resume_id UUID FK -> resumes.id
- type TEXT -- summary, experience, education, skill, certification, project, language
- origin TEXT -- extracted, user (resposta a needs_user_input ou adição manual)
- order_index INTEGER
- company TEXT, role TEXT, institution TEXT
- start_date DATE, end_date DATE NULL, is_current BOOLEAN
- location TEXT
- description TEXT
- bullets JSONB -- [{id, text}] cada bullet com id estável
- skills JSONB
- measurable_results JSONB
- user_verified BOOLEAN DEFAULT false
- updated_at
- Só itens com `user_verified = true` podem ser fonte de texto gerado.

## Vagas e descoberta

### saved_searches
- user_id UUID FK -> users.id
- name TEXT
- keywords JSONB
- locations JSONB
- work_modes JSONB
- seniority JSONB
- sources JSONB -- jooble, adzuna
- frequency TEXT -- daily, weekly
- active BOOLEAN
- last_run_at TIMESTAMPTZ NULL
- updated_at

### company_boards (GLOBAL — catálogo mantido pelo app, sem user_id)
- ats TEXT -- greenhouse, lever
- board_token TEXT
- company_name TEXT
- discovered_via TEXT -- seed, aggregator_link, alert_link, manual_url, user_follow
- status TEXT -- active, low_frequency, inactive, invalid
- check_frequency TEXT -- daily, weekly
- last_checked_at TIMESTAMPTZ NULL
- last_job_count INTEGER
- consecutive_failures INTEGER
- UNIQUE (ats, board_token)

### board_jobs (GLOBAL — dado público dos quadros)
- company_board_id UUID FK -> company_boards.id
- external_id TEXT
- title TEXT, location TEXT, work_mode TEXT NULL, department TEXT NULL
- url TEXT
- description TEXT
- posted_at TIMESTAMPTZ NULL
- embedding VECTOR(N) NULL
- first_seen_at TIMESTAMPTZ, last_seen_at TIMESTAMPTZ, closed_at TIMESTAMPTZ NULL
- UNIQUE (company_board_id, external_id)

### company_follows (opcional)
- user_id UUID FK -> users.id
- company_board_id UUID FK -> company_boards.id
- UNIQUE (user_id, company_board_id)

### alert_inboxes
- user_id UUID FK -> users.id
- address_token TEXT UNIQUE -- aleatório, 128 bits
- status TEXT -- pending_verification, active, revoked
- verification_payload_encrypted TEXT NULL -- código/link do provedor; apagado em 24 h
- verification_expires_at TIMESTAMPTZ NULL
- revoked_at TIMESTAMPTZ NULL

### inbound_alert_messages (só metadados; corpo do e-mail nunca é armazenado)
- alert_inbox_id UUID FK -> alert_inboxes.id
- received_at TIMESTAMPTZ
- sender_domain TEXT
- auth_result TEXT -- pass, fail
- parser TEXT NULL -- ex.: linkedin_alert_v1, fallback_links
- status TEXT -- parsed, parsed_low_confidence, rejected_sender, rejected_auth, parse_failed, rate_limited
- jobs_extracted INTEGER
- Mensagens rejeitadas sem token válido não geram linha (só contador agregado).

### discovered_jobs (por usuário)
- user_id UUID FK -> users.id
- saved_search_id UUID FK NULL
- company_follow_id UUID FK NULL
- board_job_id UUID FK NULL -> board_jobs.id
- inbound_alert_message_id UUID FK NULL
- source TEXT -- jooble, adzuna, greenhouse, lever, email_alert
- origin_site TEXT NULL -- para email_alert: linkedin, gupy, indeed...
- external_id TEXT NULL
- canonical_url TEXT -- link original normalizado, sem rastreamento
- dedupe_hash TEXT
- also_seen_in JSONB -- outras origens da mesma vaga
- title TEXT, company TEXT, location TEXT, work_mode TEXT NULL
- snippet TEXT NULL
- posted_at TIMESTAMPTZ NULL
- embedding VECTOR(N) NULL
- prefilter_score NUMERIC NULL
- prefilter_reasons JSONB
- low_confidence BOOLEAN
- status TEXT -- new, dismissed, imported, expired
- job_id UUID FK NULL -> jobs.id (quando importada)
- first_seen_at TIMESTAMPTZ
- UNIQUE (user_id, dedupe_hash)

### connector_runs
- source TEXT -- jooble, adzuna, greenhouse, lever, email_alert
- user_id UUID FK NULL -- NULL em coletas globais (catálogo, consultas agregadas)
- saved_search_id UUID FK NULL, company_board_id UUID FK NULL
- status TEXT -- ok, partial, rate_limited, error
- items_found INTEGER, items_new INTEGER
- latency_ms INTEGER
- error_code TEXT NULL
- trace_id TEXT

### jobs
- user_id UUID FK -> users.id
- source TEXT -- manual_text, manual_file, manual_url, greenhouse, lever, jooble, adzuna
- source_url TEXT NULL
- external_id TEXT NULL
- file_key TEXT NULL
- company TEXT, title TEXT
- seniority TEXT NULL, location TEXT NULL, work_mode TEXT NULL
- salary JSONB NULL
- description_raw TEXT
- extracted JSONB -- saída da extração
- ats_keywords JSONB -- termos da vaga para ATS (grafia exata, variantes, importância)
- description_completeness TEXT -- full, partial
- extraction_status TEXT -- pending, ready, failed
- user_edited BOOLEAN
- posted_at TIMESTAMPTZ NULL
- updated_at

### job_requirements
- job_id UUID FK -> jobs.id
- requirement TEXT
- category TEXT -- skill, tool, experience, education, certification, language, location, soft_skill
- priority TEXT -- mandatory, preferred, bonus
- is_eliminatory BOOLEAN
- evidence TEXT -- trecho da vaga que originou o requisito
- user_edited BOOLEAN
- updated_at

## Análise

### matches
- user_id UUID FK -> users.id
- job_id UUID FK -> jobs.id
- resume_id UUID FK -> resumes.id
- overall_score INTEGER -- 0..100, calculado em código
- score_breakdown JSONB -- {dimension: {score, weight, justification, evidence: [{text, source_resume_item_ids}]}}
- critical_gaps JSONB
- strengths JSONB
- improvement_opportunities JSONB
- questions_for_user JSONB
- explanation TEXT
- limitations TEXT
- prompt_version TEXT
- scoring_version TEXT
- ai_run_id UUID FK -> ai_runs.id

### match_requirement_assessments
- match_id UUID FK -> matches.id
- job_requirement_id UUID FK -> job_requirements.id
- status TEXT -- evidenced, partial, missing, not_assessable
- rationale TEXT

### match_assessment_sources
- assessment_id UUID FK -> match_requirement_assessments.id
- resume_item_id UUID FK -> resume_items.id
- PK (assessment_id, resume_item_id)

## Materiais

### tailored_resumes
- user_id UUID FK -> users.id
- base_resume_id UUID FK -> resumes.id
- job_id UUID FK -> jobs.id
- match_id UUID FK -> matches.id
- generated_content JSONB
- approved_content JSONB NULL
- ats_report JSONB NULL -- {coverage, terms: [{term, status, source_resume_item_ids}], format_checks, ats_check_version}
- status TEXT -- draft, in_review, approved, exported
- prompt_version TEXT
- ai_run_id UUID FK -> ai_runs.id
- updated_at

### tailored_resume_changes
- tailored_resume_id UUID FK -> tailored_resumes.id
- section TEXT -- headline, summary, experience, skills, projects
- change_type TEXT -- rewrite, reorder, keep, remove, needs_user_input
- order_index INTEGER
- original_text TEXT NULL
- generated_text TEXT NULL
- final_text TEXT NULL
- confidence TEXT -- high, medium, low
- validation_flags JSONB -- avisos do validador (número novo, ferramenta não declarada etc.)
- ai_generated BOOLEAN
- review_status TEXT -- pending, approved, edited, rejected
- reviewed_at TIMESTAMPTZ NULL
- updated_at

### tailored_change_sources
- change_id UUID FK -> tailored_resume_changes.id
- resume_item_id UUID FK -> resume_items.id
- PK (change_id, resume_item_id)
- Toda mudança com `change_type` diferente de `needs_user_input` precisa de ao menos uma fonte
  (garantido pelo validador e por teste).
- FK para `resume_items` é `NO ACTION DEFERRABLE INITIALLY DEFERRED` (decisão #28): um item que
  sustenta uma frase gerada não pode ser apagado isoladamente; a exclusão da conta funciona.

### cover_letters
- user_id UUID FK -> users.id
- job_id UUID FK -> jobs.id
- match_id UUID FK -> matches.id
- tailored_resume_id UUID FK NULL
- generated_content JSONB -- [{text, source_resume_item_ids}]
- final_text TEXT NULL
- status TEXT -- draft, approved, exported
- prompt_version TEXT
- ai_run_id UUID FK -> ai_runs.id
- updated_at

### exports
- user_id UUID FK -> users.id
- tailored_resume_id UUID FK NULL
- cover_letter_id UUID FK NULL
- format TEXT -- pdf, docx, txt
- file_key TEXT

## Pipeline

### applications
- user_id UUID FK -> users.id
- job_id UUID FK -> jobs.id
- tailored_resume_id UUID FK NULL
- cover_letter_id UUID FK NULL
- status TEXT -- discovered, analyzed, prepared, applied, response, interview, offer, rejected, withdrawn
- apply_url TEXT
- applied_at TIMESTAMPTZ NULL
- next_action_at TIMESTAMPTZ NULL
- next_action_note TEXT NULL
- notes TEXT
- UNIQUE (user_id, job_id)
- updated_at

### application_events
- application_id UUID FK -> applications.id
- event_type TEXT -- status_changed, note, follow_up_scheduled, follow_up_done, interview_scheduled
- occurred_at TIMESTAMPTZ
- payload JSONB

### notifications
- user_id UUID FK -> users.id
- type TEXT -- discovery_digest, follow_up_due, ai_budget_warning
- channel TEXT -- in_app, email
- payload JSONB
- sent_at TIMESTAMPTZ NULL
- read_at TIMESTAMPTZ NULL

## Observabilidade

### ai_runs
- user_id UUID FK -> users.id
- trace_id TEXT
- purpose TEXT -- extract_resume, extract_job, match, tailor_resume, cover_letter
- entity_type TEXT, entity_id UUID
- provider TEXT
- model TEXT
- prompt_name TEXT
- prompt_version TEXT
- input_hash TEXT -- hash da entrada já mascarada; nunca a entrada em claro
- output JSONB -- saída validada; apagada junto com o usuário
- tokens_in INTEGER, tokens_out INTEGER
- cost_estimate_usd NUMERIC
- latency_ms INTEGER
- status TEXT -- ok, invalid_output, provider_error, budget_exceeded
- error_code TEXT NULL
- attempt INTEGER

## account_deletions (GLOBAL)
- user_hash TEXT -- hash irreversível, sem dados pessoais
- deleted_at TIMESTAMPTZ

## Exclusão definitiva
`DELETE /me` remove o usuário (cascade em todas as tabelas com `user_id`; as tabelas GLOBAIS
`company_boards` e `board_jobs` contêm só dados públicos de vagas e não são afetadas), revoga o
endereço de alertas e agenda a remoção de
todos os objetos S3 do prefixo `users/{user_id}/`. Registros de consentimento são
removidos junto; mantém-se apenas um log anônimo (`user_hash`, data) comprovando a exclusão.

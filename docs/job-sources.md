# Fontes de vagas

## Regras gerais
- Só fontes com API pública/oficial documentada, usando apenas endpoints de LEITURA,
  ou alertas que o próprio usuário recebe por e-mail e encaminha ao app.
- Nenhuma fonte usa a conta do usuário. Nenhum endpoint de candidatura ("apply") é chamado.
- O app NUNCA abre, segue ou pré-carrega links vindos de alertas por e-mail.
- O usuário sempre se candidata pelo link original.
- Nova fonte exige: API documentada pelo próprio provedor, termos revisados, entrada neste
  arquivo e um ADR em `docs/decisions.md`.

## Visão geral: três camadas alimentadas pelas buscas salvas
O usuário configura UMA vez o que procura (buscas salvas: palavras-chave, local, modelo,
senioridade). Não é preciso escolher empresas.

| Camada | Fonte | Papel | Cobertura forte |
|---|---|---|---|
| 1. Agregadores | Jooble, Adzuna | Volume: milhares de sites por palavra-chave | Ampla, descrição parcial |
| 2. Catálogo global de ATS | Greenhouse, Lever | Vagas completas, direto da empresa | Tecnologia, startups, multinacionais |
| 3. Alertas por e-mail | Alertas do LinkedIn, Gupy, Indeed etc. encaminhados pelo usuário | Cobertura do mercado brasileiro e do LinkedIn sem acessar esses sites | Brasil, LinkedIn |

Todas as camadas geram `discovered_jobs`, passam pela mesma deduplicação e pelo mesmo
pré-filtro sem LLM, e chegam no mesmo resumo.

## Camada 1 — Agregadores (fonte principal de volume)
| Fonte | Observações |
|---|---|
| Jooble REST API | Chave gratuita via formulário; `POST https://jooble.org/api/{key}` com `keywords`/`location`. Retorna trecho (snippet), não descrição completa. Cota por chave limitada: tratar como recurso escasso (cache, consulta agregada). |
| Adzuna API | Chave gratuita para avaliação; uso comercial exige licença. Atribuição visível "Adzuna" com link em cada vaga exibida. Confirmar cobertura do Brasil. |

- As consultas são agrupadas: buscas salvas equivalentes de usuários diferentes
  (mesmas palavras-chave normalizadas + local) viram uma única chamada por ciclo.
- Chaves ficam no servidor (secret manager), nunca no front.

## Camada 2 — Catálogo global de ATS (mantido pelo app)
O usuário não precisa seguir empresas. O app mantém um catálogo compartilhado de quadros
de vagas públicos e cruza as vagas com as buscas de todos os usuários.

### Endpoints de leitura
| ATS | Endpoint | Autenticação |
|---|---|---|
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true` | Nenhuma |
| Lever | `GET https://api.lever.co/v0/postings/{site}?mode=json` (UE: `api.eu.lever.co`) | Nenhuma |

Proibido: `POST .../jobs/{id}` (Greenhouse) e o endpoint de apply do Lever.

### Como o catálogo cresce (sem ação do usuário)
1. **Links dos agregadores:** quando uma vaga da camada 1 aponta para
   `boards.greenhouse.io/{token}`, `job-boards.greenhouse.io/{token}` ou `jobs.lever.co/{site}`,
   o token é extraído e a empresa entra no catálogo.
2. **Links dos alertas por e-mail:** mesma extração, feita só sobre o TEXTO do link
   (o link não é aberto).
3. **Importação manual por URL:** idem.
4. **Semente inicial:** lista curada de empresas (arquivo versionado no repositório).
5. **Seguir empresa (opcional):** o usuário pode colar a URL de carreiras de uma empresa;
   ela entra no catálogo e ganha prioridade no resumo desse usuário.

Todo token novo é validado com um GET (404 → `invalid`).

### Ciclo de coleta
- Cada quadro `active` é consultado uma vez por dia, de forma centralizada
  (uma chamada serve a todos os usuários).
- Quadro sem vagas por 30 dias → consulta semanal. 5 falhas seguidas → `inactive`.
- Vagas ficam em `board_jobs` (dado público, global). Vaga que some do quadro → `closed_at`.
- Vagas novas são cruzadas com as buscas salvas ativas (filtros rígidos + busca textual +
  similaridade por embedding) e geram `discovered_jobs` por usuário.

## Camada 3 — Alertas por e-mail (encaminhamento)
O usuário cria alertas de vagas nos próprios sites (recurso oficial deles) e encaminha
esses e-mails para um endereço exclusivo do app. O app não acessa esses sites.

### Vínculo
1. O app gera um endereço exclusivo por usuário: `u-{token}@{INBOUND_DOMAIN}`,
   com `token` aleatório de 128 bits. Exige consentimento `email_alerts`.
2. O app mostra o passo a passo para criar um filtro no Gmail ou uma regra no Outlook
   que encaminhe SOMENTE os remetentes de alerta.
3. O provedor de e-mail envia uma mensagem de verificação para o endereço; o app a reconhece
   e mostra ao usuário o código/link de confirmação. Esse conteúdo expira em 24 h.
4. O endereço pode ser revogado ou trocado a qualquer momento.

Integração por OAuth (Gmail/Outlook) NÃO faz parte do MVP: daria acesso à caixa inteira e a
permissão de leitura do Gmail é restrita, exigindo verificação e avaliação de segurança anual.

### Recebimento
- Provedor de e-mail de entrada (ex.: SES, Postmark ou Mailgun) → webhook
  `POST /webhooks/inbound-email`, com assinatura do provedor verificada.
- Aceita apenas:
  - destinatário com token ativo;
  - domínio do remetente original na lista permitida (configuração versionada, ex.:
    domínios de LinkedIn, Gupy, Indeed, Catho, InfoJobs), confirmada com e-mails reais na implementação;
  - autenticação do remetente original válida (DKIM do domínio de origem, ou ARC do encaminhamento).
- Todo o resto é descartado sem ser lido ou armazenado; só um contador por motivo é registrado.
- Limite: 200 mensagens/dia por endereço.

### Extração
- Parser determinístico por remetente e versão de template (ex.: `linkedin_alert_v1`), sem LLM.
- Extrai por vaga: título, empresa, local, link. Nada mais.
- Fallback: se o template mudar, extrai apenas links de vaga dos domínios permitidos com o
  texto âncora, marcados como `low_confidence`.
- O corpo do e-mail é processado em memória e descartado. Não é armazenado em banco, S3 ou log.
- Links são normalizados: parâmetros de rastreamento removidos e forma canônica da vaga
  (ex.: `/comm/jobs/view/{id}?...` → `/jobs/view/{id}`).
- Links NUNCA são abertos pelo servidor (podem conter identificadores ligados à conta do usuário).

### Análise de vagas vindas de alertas
Como o app não acessa LinkedIn/Gupy/Indeed, a descrição completa não é coletada.
Ao clicar em "Analisar", o usuário cola o texto da vaga (a tela abre o link original em nova aba
e mostra o campo de texto). Vagas de Greenhouse/Lever identificadas no link usam a API pública.

## Entrada manual (texto, arquivo ou URL)
- URL: uma única requisição GET; sem seguir paginação nem links.
- Se a URL for de Greenhouse/Lever, usar a API pública em vez do HTML.
- Domínios bloqueados (LinkedIn, Gupy, Indeed, Catho, InfoJobs, Glassdoor, Vagas.com)
  retornam erro amigável sugerindo colar o texto.
- Respeitar `robots.txt`; timeout 10 s; limite 2 MB; só `text/html` e `application/pdf`.
- Proteção SSRF: só http/https, resolver DNS e bloquear IPs privados/loopback/link-local,
  sem redirecionar para IP interno, máximo 3 redirecionamentos. User-Agent identificando o app.

## Fontes proibidas
- Coleta automatizada de LinkedIn, Gupy, Indeed, Catho, InfoJobs, Glassdoor, Vagas.com e
  qualquer site sem API pública documentada para esse uso.
- Serviços de terceiros que fazem scraping dessas fontes, mesmo pagos.
- Leitura da caixa de e-mail do usuário por OAuth/IMAP.

## Deduplicação e pré-filtro (todas as camadas)
1. Dedupe por `(source, external_id)`, por link canônico e por hash de
   `empresa + título + local` normalizados. A mesma vaga vinda de duas camadas vira uma só,
   guardando todas as origens (preferência de exibição: ATS > agregador > alerta).
2. Pré-filtro SEM LLM: filtros rígidos do perfil (modelo de trabalho, local, idioma),
   busca textual e similaridade por embedding (pgvector) → `prefilter_score` + motivos.
   **v1 (implementada):** só busca textual + filtros; regras em
   `services/api/app/services/discovery/prefilter.py`. Embeddings ficam para a v2 (ADR #65).
3. Resumo diário ou semanal (in-app + e-mail opcional) com as N melhores, cada uma com link original.
4. Análise completa por LLM só quando o usuário clica "Analisar" (ou top N automático,
   se ativado, dentro do limite de custo mensal).

## Limites e boa vizinhança
- Rate limit por fonte (configurável), backoff exponencial, cache de 6 h por consulta de agregador.
- Máximo por usuário: 10 buscas salvas, 50 empresas seguidas, 1 endereço de alertas ativo.
- Vagas descobertas não analisadas expiram após 30 dias.
- Exibir sempre a fonte e a atribuição exigida.

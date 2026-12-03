# Decisões de arquitetura (ADR resumido)

Status: aceitas em 2026-11-30. Revisar antes de mudar; registrar nova entrada ao alterar.

| # | Decisão | Motivo |
|---|---|---|
| 1 | Descoberta em três camadas alimentadas por buscas salvas: agregadores (Jooble, Adzuna), catálogo global de ATS (Greenhouse, Lever) e alertas por e-mail encaminhados; candidatura sempre manual pelo link | Volume sem exigir que o usuário escolha empresas; zero uso da conta do usuário em terceiros → sem risco de bloqueio |
| 2 | Importação por URL: um único GET, com SSRF guard, robots.txt e domínios bloqueados (LinkedIn etc.) | Permite colar link sem virar scraping |
| 3 | Autenticação própria no FastAPI (argon2, JWT em cookie httpOnly, Authlib) com Google e GitHub; login com LinkedIn adiado | Uma fonte de verdade; evitar qualquer integração com LinkedIn no MVP |
| 4 | Interface `LLMProvider` com adaptadores (inicial: Anthropic e um adaptador compatível com OpenAI); provedor/modelo por variável de ambiente | Stack pede provedor configurável |
| 5 | Score calculado em código; LLM só classifica requisitos e justifica | Determinismo, testabilidade, auditoria |
| 6 | Penalidade v1: −15 por obrigatório ausente (máx. −45); eliminatório ausente limita a 40 | Ponto de partida; calibrar com dados reais (nova scoring_version) |
| 7 | Validador determinístico pós-LLM para CV e carta | A regra anti-invenção não pode depender só do prompt |
| 8 | Fontes múltiplas por frase via tabelas de ligação (`tailored_change_sources`, `match_assessment_sources`) | FK garante integridade; arrays não têm FK |
| 9 | Respostas a `needs_user_input` viram `resume_items` com `origin = user` | Mantém rastreabilidade para tudo que entra no CV |
| 10 | pgvector usado no pré-filtro de descoberta (embeddings de perfil e vaga), sem LLM | Custo baixo por vaga descoberta; análise LLM só sob demanda |
| 11 | Valores de enum em inglês no banco/API; rótulos em português na UI | Consistência entre camadas |
| 12 | Exportação: WeasyPrint (PDF), python-docx (DOCX), texto simples | Imagem leve; suficiente para layout de CV |
| 13 | Sem OCR no MVP | Escopo; orientar envio de DOCX ou texto |
| 14 | Mascaramento de dados pessoais antes do LLM; contato reinserido só na exportação | LGPD e minimização |
| 15 | Tipos do front gerados do OpenAPI (`openapi-typescript`) | Evita divergência entre API e web |
| 16 | Monorepo com pnpm (web) e uv (api); Makefile como interface única | Comandos do CLAUDE.md |
| 17 | Orçamento mensal de IA por usuário (padrão US$ 5), aviso a 80% e bloqueio a 100% | Controle de custo |
| 18 | Entrega por fases, uma fase por tarefa, cada uma com testes passando | Incrementos verificáveis |
| 19 | Catálogo de ATS global, alimentado automaticamente por links (agregadores, alertas, URLs manuais) e semente curada; "seguir empresa" é opcional | Cobertura cresce sozinha; uma coleta serve todos os usuários |
| 20 | Alertas por encaminhamento para endereço exclusivo, não por OAuth/IMAP | Acesso mínimo (só o que o usuário encaminha); a permissão de leitura do Gmail é restrita e exige avaliação de segurança anual |
| 21 | Aceitar só remetentes permitidos com DKIM/ARC válido; corpo do e-mail processado em memória e descartado | Proteção contra spoofing e minimização de dados |
| 22 | O servidor nunca abre links dos alertas; só normaliza e exibe | Links podem carregar identificadores da conta do usuário; abrir seria atividade automatizada em nome dele |
| 23 | Parsers determinísticos por template de remetente, sem LLM, com fallback de baixa confiança | Custo zero por e-mail e comportamento testável |
| 24 | Relatório de ATS determinístico (`ats_check.py`): termos extraídos da vaga com grafia exata, classificados em presente / com evidência / sem evidência; só os com evidência entram no CV | Aumenta aderência a filtros de ATS sem inventar nada; testável |
| 25 | Tema claro/escuro por tokens CSS + `next-themes` (padrão: sistema) | Preferência do usuário e acessibilidade |
| 26 | Storage local: VersityGW (`versity/versitygw`) no lugar do MinIO; bucket criado por `app.core.storage_setup` | A MinIO retirou as imagens gratuitas (`minio/minio`, `minio/mc`) do Docker Hub em 2025; a API só usa a interface S3, então a troca não afeta o código |
| 27 | Colunas de embedding (`vector`) criadas sem dimensão fixa; dimensão e índice vetorial definidos na fase 8, junto com a escolha do modelo de embeddings | Evita migração destrutiva se o modelo mudar; nenhuma consulta vetorial antes da fase 8 |
| 28 | Ligações de rastreabilidade (`tailored_change_sources`, `match_assessment_sources` → `resume_items`) com `NO ACTION DEFERRABLE INITIALLY DEFERRED` | Impede apagar um item do CV que sustenta uma frase gerada, mas permite a exclusão da conta inteira em cascata (checagem no fim da transação) |
| 29 | Enums como `StrEnum` em `app/models/enums.py`, usados tanto nas CHECK constraints quanto nos schemas | Uma fonte de verdade para valores permitidos |
| 30 | Sessão: access token JWT (15 min) + refresh token opaco (30 dias, só o hash no banco, trocado a cada uso, reuso derruba todas as sessões), em cookies httpOnly `SameSite=Lax`; CSRF por double-submit (`jc_csrf` + header `X-CSRF-Token`) | Tokens fora do alcance de JavaScript; roubo de refresh detectável |
| 31 | Login permitido antes de confirmar o e-mail, com aviso fixo no app; recursos que enviam e-mail ou usam IA podem exigir e-mail confirmado nas próximas fases | Não trava o primeiro uso |
| 32 | Respostas que não revelam contas existentes (cadastro, login, esqueci a senha) e limite de tentativas de login por e-mail (5/15 min) e por IP (20/15 min) no Redis | Evita enumeração de usuários e força bruta |
| 33 | E-mail local via Mailpit (`axllent/mailpit`, caixa em http://localhost:8025); provedor de produção escolhido na publicação | Testar e-mails sem enviar nada de verdade |
| 34 | OAuth próprio (httpx), sem biblioteca de sessão: `state` assinado em cookie httpOnly de 10 min, PKCE no Google, só identidade guardada; provedores aparecem apenas se configurados | Menos dependências, testável com provedores simulados |
| 35 | Vínculo de conta por e-mail só quando o provedor confirma o e-mail; conta local não confirmada com o mesmo e-mail perde a senha e as sessões no vínculo | Protege contra pré-cadastro do e-mail de outra pessoa (tomada de conta) |
| 36 | Consentimentos só por acréscimo (uma linha por mudança, com versão da política definida pelo servidor); termos obrigatórios e não revogáveis sem excluir a conta; nova versão da política leva de novo à tela de boas-vindas | Trilha de auditoria completa (LGPD) |
| 37 | Exclusão de conta exige reautenticação (senha, ou e-mail digitado em contas só Google/GitHub) e a palavra EXCLUIR; apaga em cascata, limpa `users/{id}/` no storage em segundo plano e grava prova anônima (HMAC do id) | Evita exclusão acidental ou por sessão sequestrada |
| 38 | Exportação de dados percorre as chaves estrangeiras até `users` (cobre tabelas futuras automaticamente) e omite segredos (hashes de senha e tokens, embeddings) | Direito de acesso e portabilidade sem vazar credenciais |
| 39 | Prompts versionados ficam em `docs/prompts/` e são copiados para `services/api/app/ai/prompts/`; um teste falha se as cópias divergirem | A imagem Docker da API não inclui `docs/`; a documentação continua sendo a fonte |
| 40 | Provedor de IA `fake` (leitor de CV por regras, custo zero) é o padrão do Docker Compose; a interface mostra "IA simulada" sempre que ele é usado | Permite testar o fluxo inteiro sem chave nem custo, sem fingir que é a IA real |
| 41 | Antes de qualquer envio à IA, o texto do CV passa por `app/ai/redaction.py` (e-mail, telefone, CPF, CNPJ, RG, data de nascimento, CEP e endereço viram marcadores) | Minimização de dados (LGPD): o provedor recebe só o necessário para entender a carreira |
| 42 | Leitura do CV em segundo plano (Celery); a tela consulta o status a cada 1,5 s; itens extraídos nascem "a revisar" e só itens confirmados servem de fonte; reler o CV preserva os itens já confirmados | O usuário é o dono da verdade sobre a própria carreira |
| 43 | Leitura de vaga por link em `app/services/fetch.py`: DNS resolvido pelo app, todos os IPs precisam ser públicos e a conexão vai para o IP já validado (`sni_hostname` mantém o TLS); só portas 80/443; até 3 redirecionamentos, cada um validado de novo; robots.txt respeitado; 10 s e 2 MB | Proteção SSRF sem depender do DNS duas vezes (evita troca de DNS no meio da requisição) |
| 44 | Links de Greenhouse e Lever são lidos pela API pública (sem robots.txt, que vale para páginas); demais páginas usam os dados schema.org `JobPosting` quando existem, senão o texto visível | Texto mais limpo e menos ruído de menus e rodapés |
| 45 | Vaga repetida (mesmo link canônico ou mesmo texto) responde 409 com o id da existente, checado antes de abrir o link | Evita duplicatas e requisições desnecessárias ao site da empresa |
| 46 | Ao reler uma vaga, requisitos criados ou editados pelo usuário e os campos principais já editados (cargo, empresa, condições) são preservados | O usuário é a fonte da verdade sobre a vaga, como no CV |
| 47 | Análise de aderência roda na própria requisição (sem fila): a pessoa espera alguns segundos com "Analisando…" | Evita uma coluna de status e uma migração só para isso; uma chamada de IA curta cabe no tempo de uma requisição |
| 48 | A IA recebe ids curtos (`req-1`, `cv-1`) no lugar dos UUIDs; ids desconhecidos são descartados e "atende"/"atende em parte" sem fonte válida vira "não atende"; requisito que a IA não avaliou vira "não avaliável" | Rastreabilidade: nenhuma afirmação sem item verificado do CV; ids curtos também custam menos tokens |
| 49 | Uma análise por vaga x currículo (a nova substitui a anterior); a análise fica "desatualizada" quando a vaga, um requisito ou um item verificado do CV muda depois dela. Excluir um item do CV citado remove as análises que o citam (podem ser refeitas); CV direcionado continua bloqueando a exclusão | Rastreabilidade sem travar a edição do currículo |
| 50 | Localização compara partes inteiras sem acento: a cidade (1ª parte) ou um estado/região informado sozinho ("SP" aceita qualquer cidade de SP) | Evita falsos positivos de substring ("PE" em "Petrópolis") |
| 51 | Requisitos de categoria "location" não entram em nenhuma dimensão (a de localização é calculada por regra), mas contam para lacunas críticas e para o limite de eliminatório | Segue a tabela de dimensões de docs/ai-rules.md sem perder a penalidade |
| 52 | Verificador do CV direcionado em `app/services/tailoring/validator.py`: rejeita frase sem fonte válida, com ano ausente das fontes, com empresa de outro item ou colocada na experiência errada; marca (confiança baixa) número novo, ferramenta fora das fontes, liderança/senioridade não declarada e palavra-chave sem evidência. Edição do usuário passa pelo mesmo verificador | Implementa docs/ai-rules.md; frases barradas ficam visíveis na tela ("barradas pelo verificador") |
| 53 | Uma versão de CV direcionado por vaga x currículo; gerar de novo substitui. Cargo, empresa e período das experiências vêm do item, nunca da IA. "Mantida" que muda o texto vira "Reescrita"; "Antes" só aparece se for cópia literal da fonte | Rastreabilidade e transparência na revisão |
| 54 | Pergunta respondida vira item novo do currículo base (origem usuário, já confirmado) do tipo escolhido (competência, projeto, certificação, idioma); "Não tenho" fecha a pergunta. A versão fica "desatualizada" até gerar de novo | docs/ai-rules.md regra 4, sem a IA inventar onde encaixar a resposta |
| 55 | Dicionário curado de termos técnicos movido para `app/services/tailoring/dictionary.py` (usado pela IA simulada e pelo verificador) | Uma lista só, sem sinônimos inventados pela IA |
| 56 | Dados de contato do CV em tabela própria (`cv_contacts`, migração 0003), editados em Configurações; entram só no arquivo exportado e nunca no prompt | Separar o que é dado pessoal de identificação do que a IA pode ver |
| 57 | Checagem de ATS em `app/services/ats/ats_check.py`: normaliza (sem acento, pontuação unificada, plural simples) e usa só sinônimos da lista curada em `dictionary.py`; recalculada a cada geração, aprovação ou edição; vaga com descrição parcial não tem relatório | docs/ai-rules.md, seção ATS |
| 58 | Exportação DOCX (python-docx, estilos nativos, Calibri) e PDF (reportlab, Helvetica, texto selecionável); o app relê o arquivo pronto e registra as checagens de formato por formato; nome `Nome-Sobrenome-Cargo` (primeiro e último nome, cargo da vaga sem parênteses); títulos de seção no idioma da vaga (pt/en) | Conferir o arquivo como um ATS leria, sem confiar no gerador |
| 59 | Formação, certificações e idiomas do CV exportado vêm direto dos itens verificados do currículo base (não passam pela IA); só frases aprovadas ou editadas entram | Fatos nunca são reescritos |
| 60 | Download pela própria API do app (com renovação de sessão), arquivo guardado em `users/{id}/exports/` no armazenamento; apagado junto com a conta | Arquivos com dados pessoais ficam no espaço da pessoa |
| 61 | Carta em `app/services/tailoring/cover_letter.py`, estado de revisão guardado em `cover_letters.generated_content` (frases com status, alertas e fontes). Frase "de ligação" é checada contra o CV inteiro + texto da vaga (pode citar a vaga, não pode trazer número, ano ou ferramenta que nenhum dos dois tem); frase com fato precisa de fonte. Salário é barrado; clichê e motivação inventada ("apaixonado", "sempre sonhei") recebem alerta | docs/prompts/cover-letter.md, regras 4 e 5 |
| 62 | Depois de revisar as frases, a pessoa pode editar o texto inteiro; o verificador roda sobre ele (alertas, e recusa data/empresa que o CV não mostra) e dá para voltar às frases aprovadas | Liberdade de ajuste sem perder a checagem |
| 63 | Exportação da carta: nome, contato, cidade e data por extenso, parágrafos e assinatura; nome do arquivo `Nome-Sobrenome-Carta-Cargo`; mesmas checagens de formato do CV, menos títulos de seção e datas MM/AAAA. Botão "Copiar texto" para formulários de candidatura | Formulários costumam pedir a carta colada |
| 64 | Painel de exportação virou componente genérico (CV e carta) | Mesmo comportamento e checagens nos dois |
| 65 | Pré-filtro v1 só por texto (sem embeddings): palavra-chave no título 60 / na descrição 35, filtros rígidos de modelo e local, senioridade, empresa seguida; mínimo 40 para entrar. Campo `embedding` continua previsto para uma v2 | A API da Claude não tem embeddings; evitar um segundo provedor pago agora (combinado com o usuário em 2026-12-03) |
| 66 | Coleta do catálogo pelo Celery beat a cada hora (minuto 17), consultando só quadros vencidos (diário ~20 h; sem vagas há 30 dias → semanal; 404 → inválido; 5 falhas seguidas → inativo). Semente versionada em `app/services/discovery/seed_boards.json` (Nubank e BEES no Greenhouse; CloudWalk e Jeeves no Lever, conferidos em 2026-12-03) | docs/job-sources.md, Camada 2 |
| 67 | Busca salva nova ou editada cruza na hora com as vagas abertas do catálogo (últimos 30 dias), sem chamar a rede | A pessoa vê resultado imediato, sem esperar a coleta diária |
| 68 | Descoberta exige o consentimento `job_discovery` (sem ele nada é cruzado nem mostrado); levar para Oportunidades usa o mesmo fluxo da importação manual (exige `ai_processing`) e reaproveita a vaga se o link já existir | LGPD e um caminho só para vagas |
| 69 | Links de Greenhouse/Lever importados à mão (texto com link, link, ou descoberta) cadastram o quadro no catálogo; só o TEXTO do link é lido | Catálogo cresce sem ação do usuário |

## Itens em aberto (não bloqueiam a fase 1)
- Confirmar cobertura do Brasil e cota da chave gratuita do Adzuna e do Jooble.
- Escolher provedor de e-mail transacional para resumos e follow-ups.
- Avaliar ATS adicionais (ex.: Ashby) após checar documentação oficial.
- Escolher provedor de e-mail de entrada (SES, Postmark ou Mailgun) e o domínio `INBOUND_DOMAIN`.
- Coletar e-mails reais de alerta (LinkedIn, Gupy, Indeed, Catho, InfoJobs) para montar fixtures
  e confirmar domínios de remetente.
- Montar a lista semente do catálogo de ATS.
- Avaliar extensão de navegador para o usuário enviar ao app a descrição da vaga que está vendo
  (captura iniciada por ele), reduzindo o "colar texto" em vagas de alertas.
- Licença comercial do Adzuna, caso o app deixe de ser de uso pessoal.

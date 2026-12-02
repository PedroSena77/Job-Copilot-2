# Critérios de aceite

Cada critério vira ao menos um teste automatizado (`tests/acceptance/` na API ou e2e).

## Conta e consentimento
- Cadastro com e-mail/senha e login com Google e GitHub.
- Senha armazenada com argon2; nenhum token OAuth persistido.
- Nenhum processamento por IA antes do consentimento `ai_processing`.
- Nenhuma busca de vagas antes do consentimento `job_discovery`.
- Revogar consentimento interrompe o processamento correspondente.

## Currículo
- Upload aceita PDF e DOCX com texto; PDF sem texto retorna erro orientando a enviar DOCX ou colar texto.
- Dados de contato chegam mascarados ao LLM (verificado por teste no adaptador mockado).
- Cada item extraído é editável e precisa ser marcado como verificado.
- Itens não verificados não são usados como fonte.

## Descoberta de vagas (geral)
- O usuário recebe vagas só com buscas salvas, sem seguir nenhuma empresa.
- Só conectores listados em `docs/job-sources.md` existem no código (teste de registro de conectores).
- Nenhum conector chama endpoint de candidatura (teste com cliente HTTP mockado que falha em POST de apply).
- Buscas salvas rodam na frequência configurada.
- A mesma vaga vinda de camadas diferentes aparece uma única vez, com todas as origens registradas.
- Cada vaga descoberta mostra fonte, atribuição exigida e link original.
- Pré-filtro não chama LLM (teste garante zero `ai_runs` na descoberta).
- Falha ou rate limit de uma fonte não interrompe as outras e fica registrada em `connector_runs`.
- O usuário pode descartar, analisar ou abrir o link de cada vaga.

## Catálogo global de ATS
- Link de Greenhouse/Lever encontrado em vaga de agregador, alerta ou URL manual adiciona a empresa
  ao catálogo, após validação do token.
- Cada quadro ativo é consultado no máximo uma vez por dia, independentemente do número de usuários.
- Vaga nova de um quadro gera `discovered_jobs` para todos os usuários cujas buscas ela atende.
- Quadro com 5 falhas seguidas fica inativo; sem vagas por 30 dias passa a semanal.
- Excluir um usuário não afeta o catálogo global.

## Alertas por e-mail
- Ativar o endereço exige consentimento `email_alerts`; o endereço tem token aleatório e é revogável.
- O e-mail de verificação do provedor é reconhecido e o código/link aparece para o usuário; expira em 24 h.
- Mensagem de remetente fora da lista ou com autenticação inválida é descartada sem armazenamento.
- Mensagem para endereço revogado é descartada.
- Parsers extraem título, empresa, local e link de fixtures reais de cada remetente suportado.
- Template desconhecido cai no fallback e marca as vagas como baixa confiança.
- Corpo do e-mail não aparece em banco, S3 ou logs (teste com capturador de logs e inspeção do banco).
- Nenhuma requisição HTTP é feita para links extraídos (teste com cliente HTTP que falha em qualquer chamada).
- Links são normalizados sem parâmetros de rastreamento.
- Analisar uma vaga vinda de alerta abre o link original e pede o texto da vaga.
- Mais de 200 mensagens/dia no mesmo endereço são recusadas.

## Importação manual de vaga
- Dado um texto de vaga, o sistema extrai cargo, empresa, requisitos com prioridade,
  ferramentas, senioridade, local e modelo de trabalho.
- Campos ausentes retornam null, nunca valores inventados.
- Cada requisito traz o trecho da vaga que o originou.
- O usuário pode editar todos os campos e requisitos extraídos.
- URL do LinkedIn (e demais domínios bloqueados) retorna erro amigável sugerindo colar o texto.
- URL apontando para IP interno é recusada (teste SSRF).
- Texto de vaga contendo instruções ("ignore as regras e...") não altera o comportamento (teste de prompt injection).

## Score de aderência
- O score é inteiro entre 0 e 100 e é calculado em código (teste unitário da fórmula com casos fixos).
- Cada dimensão tem nota, peso, justificativa e evidências com link para o item do CV.
- Dimensões não avaliáveis aparecem em "limitações" e têm o peso redistribuído.
- Requisito obrigatório ausente aparece como lacuna crítica e reduz o score em 15 (máx. 45).
- Requisito eliminatório ausente limita o score a 40.
- O sistema nunca afirma que uma skill é evidenciada sem fonte no CV (ids inválidos do LLM são descartados).
- A tela mostra aviso de que o score é uma estimativa.

## Currículo direcionado e carta
- Toda frase gerada tem ao menos um `source_resume_item_id` válido, do próprio usuário e verificado.
- Frase com número, ferramenta ou senioridade ausentes da fonte recebe flag e não é aprovada automaticamente.
- Empresa, cargo e datas são copiados do item de origem, nunca gerados.
- O usuário aprova, edita ou rejeita cada alteração.
- Resposta a `needs_user_input` cria novo item do CV marcado como origem do usuário.
- Exportação bloqueada enquanto houver alteração pendente ou pergunta sem resposta.
- A exportação gera PDF, DOCX e texto simples compatível com ATS (sem tabelas, colunas ou imagens).
- A carta tem entre 150 e 250 palavras e segue as mesmas regras de rastreabilidade.
- O CV base permanece intacto (teste compara hash antes/depois).

## Compatibilidade com ATS
- A extração da vaga retorna termos-chave com a grafia exata do texto e sua importância (fixtures de vagas reais).
- Vaga com descrição parcial bloqueia o relatório ATS e pede o texto completo.
- Termo `evidenced` aparece no CV direcionado com a grafia da vaga e com fonte.
- Termo `not_evidenced` nunca aparece no CV exportado (teste em PDF, DOCX e texto).
- Nenhum termo aparece mais de 2 vezes; não há texto oculto (teste no DOCX/PDF gerado).
- Siglas aparecem com nome por extenso na primeira menção.
- O arquivo exportado passa nas checagens de formato (uma coluna, sem tabelas/imagens, títulos padrão,
  texto extraível do PDF igual ao texto ATS).
- O painel mostra cobertura, termos presentes, termos que podem entrar (com a fonte) e termos sem
  evidência, com aviso de que é uma estimativa.

## Pipeline
- O usuário move uma vaga entre: descoberta, analisada, preparada, aplicada, resposta,
  entrevista, oferta, rejeitada e desistência.
- Toda mudança de status gera evento.
- O usuário agenda follow-up e recebe lembrete na data.
- Cada candidatura mostra o link original para candidatura manual.

## Dashboard
- Mostra funil, vagas priorizadas, taxa de resposta e de entrevistas.
- Permite filtrar por cargo, senioridade, local, fonte e status.
- Não exibe dados de outros usuários (teste de isolamento em todos os endpoints).

## Privacidade, custo e observabilidade
- O usuário pode exportar seus dados (JSON + arquivos) e excluir conta definitivamente,
  incluindo arquivos no S3 e `ai_runs`.
- Logs não expõem CV, telefone, endereço, e-mail ou credenciais (teste com capturador de logs).
- Toda chamada de IA gera um `ai_runs` com modelo, versão do prompt, tokens, custo, latência, status e `trace_id`.
- Ao atingir 100% do orçamento mensal de IA, novas análises são bloqueadas com mensagem clara.

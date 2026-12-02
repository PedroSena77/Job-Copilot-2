# Product Spec — Job Copilot

## Problema
Candidatos perdem tempo encontrando vagas relevantes, adaptando currículos
e acompanhando candidaturas. O app transforma vagas em oportunidades
priorizadas, com análise de aderência, lacunas e materiais de candidatura.

## Princípio de operação
O app encontra e prepara; o usuário decide e se candidata. Toda candidatura é
feita manualmente pelo usuário, no site original, pelo link entregue pelo app.
Isso elimina risco de bloqueio de conta por automação, porque o app nunca usa
a conta do usuário em nenhum site de terceiros.

## Usuário principal
Profissional em busca de emprego que deseja:
- Receber vagas relevantes sem procurar manualmente em vários sites.
- Organizar vagas em um pipeline.
- Entender sua aderência a cada vaga.
- Gerar versões direcionadas do currículo e carta de apresentação.
- Acompanhar candidaturas e follow-ups.

## Escopo do MVP
### Deve ter
1. Cadastro e login (e-mail/senha, Google, GitHub) com registro de consentimento.
2. Perfil profissional e upload de currículo (PDF ou DOCX com texto; sem OCR).
3. Extração do currículo com IA e validação item a item pelo usuário.
4. Importação manual de vaga por texto colado, PDF/DOCX ou URL.
5. Descoberta automática de vagas a partir de buscas salvas (o usuário não precisa escolher
   empresas), em três camadas (`docs/job-sources.md`): agregadores com API oficial, catálogo
   global de ATS mantido pelo app e alertas por e-mail encaminhados pelo usuário
   (LinkedIn, Gupy, Indeed etc., sem o app acessar esses sites). Resumo diário/semanal com links.
6. Extração estruturada da vaga, editável pelo usuário.
7. Score de aderência explicável (calculado em código, com evidências por dimensão).
8. Análise de lacunas, requisitos obrigatórios e perguntas ao usuário.
9. Currículo direcionado com rastreabilidade e revisão humana de cada alteração.
10. Carta de apresentação curta, com as mesmas regras de rastreabilidade.
11. Compatibilidade com ATS: leitura dos termos-chave da descrição da vaga, cobertura no CV,
    inclusão só de termos com evidência e exportação em PDF, DOCX e texto simples em formato
    que ATS leem bem (`docs/ai-rules.md`).
12. Pipeline de candidaturas com status, eventos e follow-ups.
13. Dashboard com funil, prioridades e métricas.
14. Exclusão definitiva de conta e exportação dos próprios dados (LGPD).

### Não deve ter no MVP
- Automação de candidatura em qualquer site; preenchimento de formulário de candidatura.
- Scraping de LinkedIn, Gupy, Indeed, Catho ou qualquer site sem API pública documentada.
- Login automático em sites de terceiros.
- Promessa de contratação ou precisão absoluta do score.
- Uso de dados do usuário para treinar modelos sem opt-in explícito.
- OCR de PDFs escaneados.

## Requisitos de interface
- Tema claro e escuro: segue o sistema na primeira visita; alternância no menu lateral; preferência
  salva por usuário. Os dois temas atendem contraste WCAG AA.
- Responsivo (menu vira topo no celular), navegação por teclado.

## Fluxo principal
1. O usuário cria conta e registra consentimentos.
2. Cria perfil e envia o CV base.
3. O sistema extrai experiências, skills, educação, certificações e projetos.
4. O usuário valida e corrige cada item extraído.
5. O usuário cria buscas salvas e, opcionalmente, ativa o endereço de alertas por e-mail
   (e segue empresas específicas, se quiser).
6. O sistema reúne vagas dos agregadores, do catálogo global de ATS e dos alertas
   encaminhados, deduplica e aplica um pré-filtro (sem LLM) contra o perfil.
7. O usuário recebe um resumo com links; escolhe quais vagas analisar
   (para vagas vindas de alertas, cola o texto da vaga) ou adiciona uma vaga manualmente.
8. O sistema extrai requisitos e gera a análise de aderência.
9. O sistema sugere CV direcionado e carta; o usuário revisa cada alteração e exporta.
10. O usuário abre o link original, se candidata manualmente e registra no pipeline.
11. O sistema lembra follow-ups.

## Telas
1. Login e cadastro.
2. Onboarding: consentimento → perfil → upload do CV → revisão dos itens.
3. Biblioteca de currículos e versões.
4. Fontes: buscas salvas, alertas por e-mail (endereço, passo a passo, status) e empresas seguidas (opcional).
5. Caixa de descobertas (vagas novas, com pré-score, descartar/analisar/abrir link).
6. Importação manual de vaga.
7. Lista de oportunidades priorizadas.
8. Detalhe da vaga e análise de aderência.
9. Editor de currículo direcionado e carta, com painel de compatibilidade com ATS.
10. Pipeline de candidaturas (kanban).
11. Dashboard de performance.
12. Configurações: privacidade, consentimentos, notificações, exportar/excluir dados.

## Métricas de sucesso
- Tempo médio para preparar uma candidatura.
- Percentual de vagas analisadas com score e justificativa.
- Percentual de vagas descobertas que viram análise (qualidade do pré-filtro).
- Taxa de candidaturas enviadas após análise.
- Taxa de resposta do recrutador e de entrevistas por candidatura.
- Percentual de sugestões de IA aceitas sem alteração.
- Número de afirmações sem fonte bloqueadas pelo validador antes da exportação.
- Custo médio de IA por candidatura preparada.

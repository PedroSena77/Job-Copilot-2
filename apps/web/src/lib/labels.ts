import type { ConsentPurpose, Seniority, WorkMode } from "@/lib/auth-types";

export const SENIORITY_LABELS: Record<Seniority, string> = {
  internship: "Estágio",
  junior: "Júnior",
  mid: "Pleno",
  senior: "Sênior",
  specialist: "Especialista",
  leadership: "Liderança",
};

export const WORK_MODE_LABELS: Record<WorkMode, string> = {
  remote: "Remoto",
  hybrid: "Híbrido",
  onsite: "Presencial",
};

export const LANGUAGE_LEVELS = [
  "Básico",
  "Intermediário",
  "Avançado",
  "Fluente",
  "Nativo",
];

export const CONSENT_TEXTS: Record<
  ConsentPurpose,
  { title: string; description: string }
> = {
  terms: {
    title: "Aceito os termos de uso e a política de privacidade",
    description: "Necessário para usar o Job Copilot.",
  },
  ai_processing: {
    title: "Processar meus currículos e vagas com IA",
    description:
      "Usado para extrair os dados do seu CV, analisar a aderência às vagas e sugerir o CV direcionado. Telefone, e-mail e documentos são mascarados antes do envio ao provedor de IA.",
  },
  job_discovery: {
    title: "Buscar vagas para mim automaticamente",
    description:
      "Usa suas buscas salvas e seu perfil para consultar fontes públicas de vagas.",
  },
  email_alerts: {
    title: "Ler os alertas de vagas que eu encaminhar",
    description:
      "Só os e-mails de alerta que você encaminhar para o seu endereço exclusivo. O conteúdo dos e-mails não é guardado.",
  },
  email_notifications: {
    title: "Receber e-mails do Job Copilot",
    description: "Resumo de vagas novas e lembretes de follow-up.",
  },
  model_training: {
    title: "Permitir o uso dos meus dados para melhorar modelos de IA",
    description:
      "Desligado por padrão. Sem esta autorização, seus dados nunca são usados para treinar modelos.",
  },
};

/** "a, b , c" → ["a", "b", "c"] (sem vazios e sem repetidos) */
export function splitList(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[,\n]/)
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ];
}

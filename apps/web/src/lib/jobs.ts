import type {
  Job,
  RequirementCategory,
  RequirementPriority,
} from "@/lib/auth-types";
import { SENIORITY_LABELS, WORK_MODE_LABELS } from "@/lib/labels";

export const PRIORITY_LABELS: Record<RequirementPriority, string> = {
  mandatory: "Obrigatórios",
  preferred: "Desejáveis",
  bonus: "Diferenciais",
};

export const PRIORITY_SINGULAR: Record<RequirementPriority, string> = {
  mandatory: "Obrigatório",
  preferred: "Desejável",
  bonus: "Diferencial",
};

export const PRIORITY_ORDER: RequirementPriority[] = [
  "mandatory",
  "preferred",
  "bonus",
];

export const CATEGORY_LABELS: Record<RequirementCategory, string> = {
  skill: "Competência",
  tool: "Ferramenta",
  experience: "Experiência",
  education: "Formação",
  certification: "Certificação",
  language: "Idioma",
  location: "Local",
  soft_skill: "Comportamental",
};

export const SOURCE_LABELS: Record<Job["source"], string> = {
  manual_text: "Texto colado",
  manual_file: "Arquivo",
  manual_url: "Link",
  greenhouse: "Greenhouse",
  lever: "Lever",
  jooble: "Jooble",
  adzuna: "Adzuna",
  email_alert: "Alerta por e-mail",
};

export const IMPORTANCE_LABELS: Record<string, string> = {
  high: "Muito citados",
  medium: "Citados como desejáveis",
  low: "Mencionados",
};

/** "Remoto · São Paulo, SP · Pleno" */
export function jobFacts(
  job: Pick<Job, "work_mode" | "location" | "seniority">,
): string {
  return [
    job.work_mode && WORK_MODE_LABELS[job.work_mode],
    job.location,
    job.seniority && SENIORITY_LABELS[job.seniority],
  ]
    .filter(Boolean)
    .join(" · ");
}

export function jobTitle(
  job: Pick<Job, "title" | "company" | "extraction_status">,
): string {
  if (job.title)
    return job.company ? `${job.title} · ${job.company}` : job.title;
  return job.extraction_status === "pending"
    ? "Lendo a vaga…"
    : "Vaga sem título";
}

/** Id da vaga já importada, quando a API responde 409. */
export function duplicateJobId(detail: unknown): string | null {
  const id = (detail as { job_id?: unknown } | null | undefined)?.job_id;
  return typeof id === "string" ? id : null;
}

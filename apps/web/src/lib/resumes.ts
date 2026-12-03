import type { ResumeItem, ResumeItemType } from "@/lib/auth-types";

export const ITEM_TYPE_LABELS: Record<ResumeItemType, string> = {
  summary: "Resumo",
  experience: "Experiências",
  education: "Formação",
  certification: "Certificações",
  project: "Projetos",
  skill: "Competências",
  language: "Idiomas",
};

/** Ordem de exibição na revisão. */
export const ITEM_TYPE_ORDER: ResumeItemType[] = [
  "summary",
  "experience",
  "education",
  "certification",
  "project",
  "skill",
  "language",
];

export const STATUS_LABELS: Record<string, string> = {
  uploaded: "Na fila",
  parsing: "Lendo com IA…",
  needs_review: "Revisar",
  ready: "Pronto",
  failed: "Não foi possível ler",
};

export const IN_PROGRESS = new Set(["uploaded", "parsing"]);

/** "2021-03-01" → "2021-03" (valor de <input type="month">) */
export function toMonth(date: string | null): string {
  return date ? date.slice(0, 7) : "";
}

/** "2021-03" → "2021-03-01" */
export function fromMonth(month: string): string | null {
  return /^\d{4}-\d{2}$/.test(month) ? `${month}-01` : null;
}

const MONTH = new Intl.DateTimeFormat("pt-BR", {
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

export function formatPeriod(
  item: Pick<ResumeItem, "start_date" | "end_date" | "is_current">,
): string {
  const fmt = (d: string | null) =>
    d ? MONTH.format(new Date(`${d}T00:00:00Z`)) : "?";
  if (!item.start_date && !item.end_date && !item.is_current) return "";
  return `${fmt(item.start_date)} – ${item.is_current ? "atual" : fmt(item.end_date)}`;
}

/** Textarea (uma linha por tópico) → bullets, mantendo o id de quem não mudou de posição. */
export function linesToBullets(
  text: string,
  previous: ResumeItem["bullets"],
): ResumeItem["bullets"] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, i) => ({
      id: previous[i]?.id ?? `u${Date.now().toString(36)}${i}`,
      text: line,
    }));
}

/** Título curto de um item, para listas e confirmações. */
export function itemTitle(item: ResumeItem): string {
  switch (item.type) {
    case "summary":
      return "Resumo profissional";
    case "skill":
      return `${item.skills.length} competência(s)`;
    case "language":
      return (
        [item.role, item.description].filter(Boolean).join(" — ") || "Idioma"
      );
    default:
      return (
        [item.role, item.company ?? item.institution]
          .filter(Boolean)
          .join(" · ") || "Sem título"
      );
  }
}

import type { TailoredChange, TailoredResume } from "@/lib/auth-types";

export const REVIEW_LABELS: Record<string, string> = {
  pending: "A revisar",
  approved: "Aprovada",
  edited: "Editada por você",
  rejected: "Rejeitada",
};

export const CHANGE_LABELS: Record<string, string> = {
  rewrite: "Reescrita",
  keep: "Mantida",
  reorder: "Mudou de posição",
  remove: "Removida",
};

export const TAILORED_STATUS: Record<string, string> = {
  draft: "Rascunho",
  in_review: "Em revisão",
  approved: "Revisado",
  exported: "Exportado",
};

export const QUESTION_KINDS = [
  ["skill", "Competência (separe por vírgula)"],
  ["project", "Projeto ou realização"],
  ["certification", "Certificação"],
  ["language", "Idioma"],
] as const;

/** Texto que vai para o CV: o editado, senão o gerado. */
export function shownText(change: TailoredChange): string {
  return change.final_text ?? change.generated_text ?? "";
}

export function allChanges(tr: TailoredResume): TailoredChange[] {
  return [
    ...(tr.headline ? [tr.headline] : []),
    ...tr.summary,
    ...tr.experiences.flatMap((b) => b.changes),
    ...tr.skills,
    ...tr.projects.flatMap((b) => b.changes),
  ];
}

export function progressText(tr: TailoredResume): string {
  const { pending, flagged_pending, open_questions } = tr.counts;
  if (pending === 0 && open_questions === 0) return "Tudo revisado.";
  const parts = [];
  if (pending) parts.push(`${pending} frase(s) a revisar`);
  if (flagged_pending) parts.push(`${flagged_pending} com alerta`);
  if (open_questions) parts.push(`${open_questions} pergunta(s) abertas`);
  return parts.join(" · ");
}

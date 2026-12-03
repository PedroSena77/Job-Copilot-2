import type { MatchResult } from "@/lib/auth-types";

export const ASSESSMENT_LABELS: Record<string, string> = {
  evidenced: "Atende",
  partial: "Atende em parte",
  missing: "Não atende",
  not_assessable: "Não avaliável",
};

export const ASSESSMENT_ORDER = [
  "missing",
  "partial",
  "evidenced",
  "not_assessable",
] as const;

export type ScoreBand = "high" | "medium" | "low";

/** Faixas só para cor e frase; o número é sempre o calculado pela API. */
export function scoreBand(score: number): ScoreBand {
  if (score >= 70) return "high";
  if (score >= 45) return "medium";
  return "low";
}

export const BAND_TEXT: Record<ScoreBand, string> = {
  high: "Boa aderência",
  medium: "Aderência parcial",
  low: "Aderência baixa",
};

/** "Base 78 − 15 (1 requisito obrigatório ausente) = 63" */
export function scoreFormula(
  match: Pick<
    MatchResult,
    | "base_score"
    | "penalty"
    | "eliminatory_cap"
    | "overall_score"
    | "critical_gaps"
  >,
): string {
  const base = Math.round(match.base_score);
  const parts = [`Média das dimensões: ${base}`];
  if (match.penalty > 0) {
    const n = match.critical_gaps.length;
    parts.push(
      `− ${match.penalty} (${n} requisito${n > 1 ? "s" : ""} obrigatório${n > 1 ? "s" : ""} ausente${n > 1 ? "s" : ""})`,
    );
  }
  if (match.eliminatory_cap)
    parts.push("limitada a 40 (requisito eliminatório ausente)");
  return `${parts.join(" ")} → ${match.overall_score}`;
}

export function sourceHref(resumeId: string, itemId: string): string {
  return `/curriculos/${resumeId}#item-${itemId}`;
}

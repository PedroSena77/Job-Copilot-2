"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  MatchDimension,
  MatchRequirement,
  MatchResult,
  SourceRef,
} from "@/lib/auth-types";
import { CATEGORY_LABELS, PRIORITY_SINGULAR } from "@/lib/jobs";
import {
  ASSESSMENT_LABELS,
  ASSESSMENT_ORDER,
  BAND_TEXT,
  scoreBand,
  scoreFormula,
  sourceHref,
} from "@/lib/matches";
import { cn } from "@/lib/utils";

const BAND_STYLE = {
  high: "bg-success text-success-foreground",
  medium: "bg-warning text-warning-foreground",
  low: "bg-destructive text-destructive-foreground",
} as const;

const STATUS_STYLE: Record<string, string> = {
  evidenced: "bg-success text-success-foreground",
  partial: "bg-warning text-warning-foreground",
  missing: "bg-destructive text-destructive-foreground",
  not_assessable: "bg-muted text-muted-foreground",
};

function Sources({
  resumeId,
  sources,
}: {
  resumeId: string;
  sources: SourceRef[];
}) {
  if (sources.length === 0) return null;
  return (
    <p className="text-xs text-muted-foreground">
      Evidência no CV:{" "}
      {sources.map((s, i) => (
        <span key={s.id}>
          {i > 0 && ", "}
          <Link href={sourceHref(resumeId, s.id)}>{s.label}</Link>
        </span>
      ))}
    </p>
  );
}

function DimensionRow({ dim }: { dim: MatchDimension }) {
  const assessable = dim.score !== null && dim.score !== undefined;
  return (
    <li className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{dim.label}</span>
        <span className="text-muted-foreground">
          {assessable ? (
            <>
              <strong className="text-foreground">
                {Math.round(dim.score as number)}
              </strong>{" "}
              · peso {Math.round(dim.weight * 100)}%
            </>
          ) : (
            "não avaliável"
          )}
        </span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-muted"
        role="meter"
        aria-label={dim.label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={assessable ? Math.round(dim.score as number) : undefined}
        aria-valuetext={assessable ? undefined : "não avaliável"}
      >
        {assessable && (
          <div
            className="h-full rounded-full bg-primary"
            style={{ width: `${dim.score}%` }}
          />
        )}
      </div>
      {dim.justification && (
        <p className="text-xs text-muted-foreground">{dim.justification}</p>
      )}
    </li>
  );
}

function RequirementRow({
  req,
  resumeId,
}: {
  req: MatchRequirement;
  resumeId: string;
}) {
  return (
    <li
      className="flex flex-col gap-1 rounded-lg border p-3"
      aria-label={req.requirement}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <span className="text-sm font-medium">{req.requirement}</span>
        <span
          className={cn(
            "rounded-md px-2 py-0.5 text-xs font-medium",
            STATUS_STYLE[req.status],
          )}
        >
          {ASSESSMENT_LABELS[req.status] ?? req.status}
        </span>
      </div>
      <p className="text-xs text-muted-foreground">
        {PRIORITY_SINGULAR[req.priority as keyof typeof PRIORITY_SINGULAR] ??
          req.priority}{" "}
        ·{" "}
        {CATEGORY_LABELS[req.category as keyof typeof CATEGORY_LABELS] ??
          req.category}
        {req.is_eliminatory && " · eliminatório"}
      </p>
      {req.rationale && <p className="text-sm">{req.rationale}</p>}
      <Sources resumeId={resumeId} sources={req.sources} />
    </li>
  );
}

export function MatchPanel({
  jobId,
  ready,
}: {
  jobId: string;
  ready: boolean;
}) {
  const [match, setMatch] = useState<MatchResult | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api<MatchResult>(`/api/v1/jobs/${jobId}/match`)
      .then((m) => active && setMatch(m))
      .catch(() => undefined) // 404 = ainda não analisada
      .finally(() => active && setLoaded(true));
    return () => {
      active = false;
    };
  }, [jobId]);

  async function analyze() {
    setRunning(true);
    setError(null);
    try {
      setMatch(
        await api<MatchResult>(`/api/v1/jobs/${jobId}/match`, {
          method: "POST",
          body: {},
        }),
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível analisar agora.",
      );
    } finally {
      setRunning(false);
    }
  }

  if (!loaded || !ready) return null;

  const errorBox = error && (
    <FormAlert kind="error">
      {error}
      {/currículo/i.test(error) && (
        <>
          {" "}
          <Link href="/curriculos">Ir para Currículos</Link>
        </>
      )}
    </FormAlert>
  );

  if (!match) {
    return (
      <section
        aria-labelledby="aderencia"
        className="flex flex-col gap-3 rounded-xl border bg-card p-6"
      >
        <h2 id="aderencia" className="text-xl font-semibold">
          Aderência ao seu currículo
        </h2>
        <p className="text-sm text-muted-foreground">
          Compara cada requisito com os itens confirmados do seu currículo base
          e calcula uma nota de 0 a 100, explicando de onde ela vem.
        </p>
        {errorBox}
        <Button
          type="button"
          className="self-start"
          disabled={running}
          onClick={analyze}
        >
          {running ? "Analisando…" : "Analisar aderência"}
        </Button>
      </section>
    );
  }

  const band = scoreBand(match.overall_score);
  const byStatus = (status: string) =>
    match.requirements.filter((r) => r.status === status);

  return (
    <section
      aria-labelledby="aderencia"
      className="flex flex-col gap-5 rounded-xl border bg-card p-6"
    >
      <div className="flex flex-wrap items-center gap-5">
        <div
          className={cn(
            "flex size-24 shrink-0 flex-col items-center justify-center rounded-full",
            BAND_STYLE[band],
          )}
          aria-label={`Nota de aderência: ${match.overall_score} de 100`}
          role="img"
        >
          <span className="font-display text-3xl font-semibold leading-none">
            {match.overall_score}
          </span>
          <span className="text-xs">de 100</span>
        </div>
        <div className="min-w-0 flex-1">
          <h2 id="aderencia" className="text-xl font-semibold">
            {BAND_TEXT[band]}
          </h2>
          <p className="text-sm text-muted-foreground">{scoreFormula(match)}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            Comparada com “{match.resume_title}” ·{" "}
            {new Date(match.created_at).toLocaleString("pt-BR")}
            {match.ai_simulated && " · IA simulada"}
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          disabled={running}
          onClick={analyze}
        >
          {running ? "Analisando…" : "Refazer análise"}
        </Button>
      </div>

      <p
        role="note"
        className="rounded-lg bg-accent p-3 text-sm text-accent-foreground"
      >
        É uma estimativa: a IA classifica cada requisito e a nota é calculada
        por uma fórmula fixa. Ela não prevê a decisão da empresa, e a escolha de
        se candidatar é sua.
      </p>
      {match.stale && (
        <FormAlert kind="error">
          A vaga ou o currículo mudaram depois desta análise. Refaça para
          atualizar a nota.
        </FormAlert>
      )}
      {errorBox}
      {match.explanation && <p className="text-sm">{match.explanation}</p>}

      {match.critical_gaps.length > 0 && (
        <div className="rounded-lg border border-destructive/40 p-4">
          <h3 className="font-semibold">Lacunas críticas</h3>
          <ul className="mt-2 list-disc pl-5 text-sm">
            {match.critical_gaps.map((g) => (
              <li key={g.job_requirement_id}>
                {g.requirement}
                {g.is_eliminatory && <strong> (eliminatório)</strong>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-3 font-semibold">Como a nota foi formada</h3>
        <ul className="flex flex-col gap-4">
          {match.dimensions.map((d) => (
            <DimensionRow key={d.key} dim={d} />
          ))}
        </ul>
      </div>

      {match.strengths.length > 0 && (
        <div>
          <h3 className="mb-2 font-semibold">Pontos fortes</h3>
          <ul className="flex flex-col gap-2">
            {match.strengths.map((s) => (
              <li key={s.summary} className="text-sm">
                {s.summary}
                <Sources resumeId={match.resume_id} sources={s.sources} />
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-2 font-semibold">Requisito por requisito</h3>
        <div className="flex flex-col gap-4">
          {ASSESSMENT_ORDER.map((status) => {
            const reqs = byStatus(status);
            if (reqs.length === 0) return null;
            return (
              <div key={status}>
                <h4 className="mb-2 text-sm font-medium">
                  {ASSESSMENT_LABELS[status]} ({reqs.length})
                </h4>
                <ul className="flex flex-col gap-2">
                  {reqs.map((r) => (
                    <RequirementRow
                      key={r.job_requirement_id}
                      req={r}
                      resumeId={match.resume_id}
                    />
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </div>

      {match.questions_for_user.length > 0 && (
        <div>
          <h3 className="font-semibold">Perguntas que podem subir a nota</h3>
          <p className="mb-2 text-xs text-muted-foreground">
            Se a resposta for sim, acrescente isso ao seu currículo (com a
            verdade) e refaça a análise.
          </p>
          <ul className="list-disc pl-5 text-sm">
            {match.questions_for_user.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
        </div>
      )}

      {match.improvement_opportunities.length > 0 && (
        <div>
          <h3 className="mb-2 font-semibold">O que melhorar</h3>
          <ul className="list-disc pl-5 text-sm">
            {match.improvement_opportunities.map((o) => (
              <li key={o}>{o}</li>
            ))}
          </ul>
        </div>
      )}

      {match.limitations.length > 0 && (
        <div>
          <h3 className="mb-2 font-semibold">Limitações desta análise</h3>
          <ul className="list-disc pl-5 text-sm text-muted-foreground">
            {match.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-xs text-muted-foreground">
        Fórmula {match.scoring_version} · prompt {match.prompt_version}
      </p>
    </section>
  );
}

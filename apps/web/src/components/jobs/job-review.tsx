"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import {
  RequirementCard,
  RequirementForm,
} from "@/components/jobs/requirement-card";
import { MatchPanel } from "@/components/jobs/match-panel";
import { Button } from "@/components/ui/button";
import { Field, FormAlert, SelectField } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  JobDetail,
  JobRequirement,
  RequirementPriority,
  Seniority,
  WorkMode,
} from "@/lib/auth-types";
import {
  IMPORTANCE_LABELS,
  jobFacts,
  PRIORITY_LABELS,
  PRIORITY_ORDER,
  SOURCE_LABELS,
} from "@/lib/jobs";
import { SENIORITY_LABELS, WORK_MODE_LABELS } from "@/lib/labels";

const POLL_MS = 1500;
const NONE = [["", "Não informado"]] as const;
const SENIORITY_OPTIONS = [
  ...NONE,
  ...(Object.entries(SENIORITY_LABELS) as [string, string][]),
];
const WORK_MODE_OPTIONS = [
  ...NONE,
  ...(Object.entries(WORK_MODE_LABELS) as [string, string][]),
];

function salaryText(salary: JobDetail["salary"]): string {
  const raw = (salary as { raw?: unknown } | null)?.raw;
  return typeof raw === "string" ? raw : "";
}

function JobFieldsForm({
  job,
  onSaved,
  onCancel,
}: {
  job: JobDetail;
  onSaved: (job: JobDetail) => void;
  onCancel: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const get = (name: string) => String(form.get(name) ?? "").trim();
    const salary = get("salary");
    setSaving(true);
    setError(null);
    try {
      onSaved(
        await api<JobDetail>(`/api/v1/jobs/${job.id}`, {
          method: "PATCH",
          body: {
            title: get("title") || null,
            company: get("company") || null,
            location: get("location") || null,
            seniority: (get("seniority") || null) as Seniority | null,
            work_mode: (get("work_mode") || null) as WorkMode | null,
            salary: salary ? { raw: salary } : null,
          },
        }),
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível salvar.",
      );
      setSaving(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-3 rounded-xl border bg-card p-4"
      noValidate
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id="job-title"
          name="title"
          label="Cargo"
          defaultValue={job.title ?? ""}
        />
        <Field
          id="job-company"
          name="company"
          label="Empresa"
          defaultValue={job.company ?? ""}
        />
        <Field
          id="job-location"
          name="location"
          label="Local"
          defaultValue={job.location ?? ""}
        />
        <Field
          id="job-salary"
          name="salary"
          label="Salário (como está na vaga)"
          defaultValue={salaryText(job.salary)}
        />
        <SelectField
          id="job-seniority"
          name="seniority"
          label="Senioridade"
          options={SENIORITY_OPTIONS}
          defaultValue={job.seniority ?? ""}
        />
        <SelectField
          id="job-work-mode"
          name="work_mode"
          label="Modelo de trabalho"
          options={WORK_MODE_OPTIONS}
          defaultValue={job.work_mode ?? ""}
        />
      </div>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>
          {saving ? "Salvando…" : "Salvar"}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

export function JobReview({ id }: { id: string }) {
  const router = useRouter();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [adding, setAdding] = useState<RequirementPriority | null>(null);
  const [busy, setBusy] = useState(false);
  const [round, setRound] = useState(0); // muda para voltar a consultar depois de "tentar de novo"

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const data = await api<JobDetail>(`/api/v1/jobs/${id}`);
        if (!active) return;
        setJob(data);
        if (data.extraction_status === "pending")
          timer = setTimeout(tick, POLL_MS);
      } catch (err) {
        if (active)
          setError(
            err instanceof ApiError && err.status === 404
              ? "Vaga não encontrada."
              : "Não foi possível carregar.",
          );
      }
    };
    void tick();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [id, round]);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível concluir.",
      );
    } finally {
      setBusy(false);
    }
  }

  function setRequirements(
    update: (reqs: JobRequirement[]) => JobRequirement[],
  ) {
    setJob((j) => j && { ...j, requirements: update(j.requirements) });
  }

  if (!job)
    return error ? (
      <FormAlert kind="error">{error}</FormAlert>
    ) : (
      <p role="status">Carregando…</p>
    );

  const reading = job.extraction_status === "pending";
  const facts = jobFacts(job);
  const salary = salaryText(job.salary);

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <Link href="/oportunidades" className="text-sm">
        ← Oportunidades
      </Link>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-display text-3xl font-semibold">
            {job.title ?? (reading ? "Lendo a vaga…" : "Vaga sem título")}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {[job.company, facts, salary].filter(Boolean).join(" · ")}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Origem: {SOURCE_LABELS[job.source]}
            {job.ai_model &&
              ` · lida por ${job.ai_simulated ? "IA simulada" : job.ai_model}`}
            {job.description_completeness === "partial" &&
              " · texto parcial (pode faltar parte da vaga)"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {job.extraction_status === "ready" && (
            <Link
              href={`/oportunidades/${job.id}/cv`}
              className="inline-flex min-h-10 items-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground no-underline hover:opacity-90"
            >
              CV direcionado
            </Link>
          )}
          {job.extraction_status === "ready" && (
            <Link
              href={`/oportunidades/${job.id}/carta`}
              className="inline-flex min-h-10 items-center rounded-lg border px-4 text-sm font-medium no-underline"
            >
              Carta
            </Link>
          )}
          {job.source_url && (
            <a
              href={job.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-10 items-center rounded-lg border px-4 text-sm font-medium no-underline"
            >
              Abrir vaga original ↗
            </a>
          )}
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={() =>
              act(async () => {
                await api(`/api/v1/jobs/${id}`, { method: "DELETE" });
                router.replace("/oportunidades");
              })
            }
          >
            Excluir vaga
          </Button>
        </div>
      </header>

      {reading && (
        <p role="status" className="rounded-xl border bg-card p-6 text-sm">
          Lendo a vaga com IA… isso costuma levar alguns segundos.
        </p>
      )}

      {job.extraction_status === "failed" && (
        <div className="flex flex-col gap-3">
          <FormAlert kind="error">
            {job.error ?? "Não foi possível ler a vaga."}
          </FormAlert>
          <Button
            type="button"
            variant="outline"
            className="self-start"
            disabled={busy}
            onClick={() =>
              act(async () => {
                await api(`/api/v1/jobs/${id}/extract`, { method: "POST" });
                setRound((r) => r + 1);
              })
            }
          >
            Tentar ler de novo
          </Button>
        </div>
      )}

      <MatchPanel jobId={job.id} ready={job.extraction_status === "ready"} />

      {job.extraction_status === "ready" && (
        <>
          <p
            role="note"
            className="rounded-lg bg-accent p-3 text-sm text-accent-foreground"
          >
            Gerado por IA, confira com a vaga original. Tudo é editável, e a
            análise de aderência (próxima etapa) usa o que estiver aqui.
            {job.ai_simulated &&
              " Esta vaga foi lida pela IA simulada (demonstração)."}
          </p>

          {editing ? (
            <JobFieldsForm
              job={job}
              onCancel={() => setEditing(false)}
              onSaved={(saved) => {
                setJob(saved);
                setEditing(false);
              }}
            />
          ) : (
            <Button
              type="button"
              variant="outline"
              className="self-start"
              onClick={() => setEditing(true)}
            >
              Editar cargo, empresa e condições
            </Button>
          )}

          {job.red_flags.length > 0 && (
            <section
              aria-labelledby="alertas"
              className="rounded-xl border border-warning bg-warning p-4 text-sm text-warning-foreground"
            >
              <h2 id="alertas" className="font-semibold">
                Pontos de atenção
              </h2>
              <ul className="mt-2 list-disc pl-5">
                {job.red_flags.map((flag) => (
                  <li key={flag}>{flag}</li>
                ))}
              </ul>
            </section>
          )}

          <section aria-labelledby="requisitos" className="flex flex-col gap-4">
            <h2 id="requisitos" className="text-xl font-semibold">
              Requisitos
            </h2>
            {PRIORITY_ORDER.map((priority) => {
              const reqs = job.requirements.filter(
                (r) => r.priority === priority,
              );
              return (
                <div key={priority} className="flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-semibold">
                      {PRIORITY_LABELS[priority]}{" "}
                      <span className="text-sm font-normal text-muted-foreground">
                        ({reqs.length})
                      </span>
                    </h3>
                    {adding !== priority && (
                      <Button
                        type="button"
                        variant="ghost"
                        onClick={() => setAdding(priority)}
                        aria-label={`Adicionar requisito ${PRIORITY_LABELS[priority].toLowerCase()}`}
                      >
                        Adicionar
                      </Button>
                    )}
                  </div>
                  {reqs.length === 0 && adding !== priority && (
                    <p className="text-sm text-muted-foreground">
                      Nenhum encontrado.
                    </p>
                  )}
                  <ul className="flex flex-col gap-2">
                    {reqs.map((req) => (
                      <RequirementCard
                        key={req.id}
                        requirement={req}
                        onChanged={(updated) =>
                          setRequirements((rs) =>
                            rs.map((r) => (r.id === updated.id ? updated : r)),
                          )
                        }
                        onDeleted={(deleted) =>
                          setRequirements((rs) =>
                            rs.filter((r) => r.id !== deleted),
                          )
                        }
                      />
                    ))}
                  </ul>
                  {adding === priority && (
                    <div className="rounded-lg border p-4">
                      <RequirementForm
                        requirement={null}
                        defaultPriority={priority}
                        submitLabel="Adicionar"
                        onCancel={() => setAdding(null)}
                        onSubmit={async (payload) => {
                          const created = await api<JobRequirement>(
                            `/api/v1/jobs/${id}/requirements`,
                            {
                              method: "POST",
                              body: payload,
                            },
                          );
                          setRequirements((rs) => [...rs, created]);
                          setAdding(null);
                        }}
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </section>

          {job.ats_keywords.length > 0 && (
            <section aria-labelledby="ats" className="flex flex-col gap-3">
              <div>
                <h2 id="ats" className="text-xl font-semibold">
                  Palavras-chave para ATS
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Termos que os sistemas de triagem provavelmente procuram, com
                  a grafia exata da vaga. Na etapa do CV direcionado, só entram
                  os que você comprova.
                </p>
              </div>
              {(["high", "medium", "low"] as const).map((importance) => {
                const terms = job.ats_keywords.filter(
                  (k) => k.importance === importance,
                );
                if (terms.length === 0) return null;
                return (
                  <div key={importance}>
                    <h3 className="mb-1.5 text-sm font-medium">
                      {IMPORTANCE_LABELS[importance]}
                    </h3>
                    <ul
                      className="flex flex-wrap gap-1.5"
                      aria-label={IMPORTANCE_LABELS[importance]}
                    >
                      {terms.map((k) => (
                        <li
                          key={k.term}
                          title={k.evidence}
                          className="rounded-md bg-muted px-2 py-0.5 text-xs"
                        >
                          {k.term}
                          {k.occurrences > 1 && (
                            <span className="text-muted-foreground">
                              {" "}
                              ×{k.occurrences}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </section>
          )}

          {job.responsibilities.length > 0 && (
            <section aria-labelledby="resp">
              <h2 id="resp" className="text-xl font-semibold">
                Responsabilidades
              </h2>
              <ul className="mt-2 list-disc pl-5 text-sm">
                {job.responsibilities.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      <details className="rounded-xl border bg-card p-4">
        <summary className="cursor-pointer text-sm font-medium">
          Texto original da vaga
        </summary>
        <pre className="mt-3 font-sans text-sm whitespace-pre-wrap">
          {job.description_raw}
        </pre>
      </details>
      {error && <FormAlert kind="error">{error}</FormAlert>}
    </div>
  );
}

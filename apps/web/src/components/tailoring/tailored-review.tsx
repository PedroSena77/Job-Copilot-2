"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { AtsPanel, ExportPanel } from "@/components/tailoring/ats-export";
import { ChangeCard } from "@/components/tailoring/change-card";
import { Button } from "@/components/ui/button";
import { FormAlert, SelectField } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  JobDetail,
  TailoredBlock,
  TailoredQuestion,
  TailoredResume,
} from "@/lib/auth-types";
import { sourceHref } from "@/lib/matches";
import { progressText, QUESTION_KINDS, TAILORED_STATUS } from "@/lib/tailoring";

function QuestionCard({
  question,
  tailoredId,
  onUpdated,
}: {
  question: TailoredQuestion;
  tailoredId: string;
  onUpdated: (tr: TailoredResume) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const url = `/api/v1/tailored-resumes/${tailoredId}/questions/${question.id}`;

  async function send(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await api<TailoredResume>(url, { method: "POST", body }));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível salvar.",
      );
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const answer = String(form.get("answer") ?? "").trim();
    if (!answer) {
      setError("Escreva a resposta, ou use “Não tenho”.");
      return;
    }
    void send({ answer, kind: form.get("kind") });
  }

  if (question.status !== "open") {
    return (
      <li className="rounded-lg border p-3 text-sm text-muted-foreground">
        {question.question} —{" "}
        {question.status === "answered"
          ? "respondida e salva no seu currículo"
          : "você indicou que não tem"}
      </li>
    );
  }
  return (
    <li className="rounded-lg border p-4">
      <form
        onSubmit={submit}
        className="flex flex-col gap-3"
        noValidate
        aria-label={question.question}
      >
        <p className="text-sm font-medium">{question.question}</p>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`a-${question.id}`} className="text-sm">
            Sua resposta (só o que é verdade)
          </label>
          <textarea
            id={`a-${question.id}`}
            name="answer"
            className="min-h-16 rounded-lg border border-input bg-card p-3 text-sm"
          />
        </div>
        <SelectField
          id={`k-${question.id}`}
          name="kind"
          label="Que tipo de informação é?"
          options={QUESTION_KINDS}
        />
        {error && <FormAlert kind="error">{error}</FormAlert>}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={busy}>
            Salvar no meu currículo
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={() => send({ dismiss: true })}
          >
            Não tenho
          </Button>
        </div>
      </form>
    </li>
  );
}

function Blocks({
  blocks,
  resumeId,
  onUpdated,
}: {
  blocks: TailoredBlock[];
  resumeId: string;
  onUpdated: (tr: TailoredResume) => void;
}) {
  return (
    <div className="flex flex-col gap-5">
      {blocks.map((b) => (
        <div key={b.resume_item_id} className="flex flex-col gap-2">
          <div>
            <h3 className="font-semibold">{b.title}</h3>
            {b.subtitle && (
              <p className="text-sm text-muted-foreground">{b.subtitle}</p>
            )}
          </div>
          {b.changes.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Nenhuma frase aprovada pelo verificador.
            </p>
          ) : (
            <ul className="flex flex-col gap-2">
              {b.changes.map((c) => (
                <ChangeCard
                  key={c.id}
                  change={c}
                  resumeId={resumeId}
                  onUpdated={onUpdated}
                />
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

export function TailoredReview({ jobId }: { jobId: string }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [tr, setTr] = useState<TailoredResume | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api<JobDetail>(`/api/v1/jobs/${jobId}`),
      api<TailoredResume>(`/api/v1/jobs/${jobId}/tailored-resume`).catch(
        () => null,
      ),
    ])
      .then(([j, t]) => {
        if (!active) return;
        setJob(j);
        setTr(t);
      })
      .catch(() => active && setError("Vaga não encontrada."))
      .finally(() => active && setLoaded(true));
    return () => {
      active = false;
    };
  }, [jobId]);

  async function act(path: string, body?: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      setTr(
        await api<TailoredResume>(path, { method: "POST", body: body ?? {} }),
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível concluir.",
      );
    } finally {
      setBusy(false);
    }
  }

  const generate = () => act(`/api/v1/jobs/${jobId}/tailored-resume`);
  const reload = () =>
    api<TailoredResume>(`/api/v1/jobs/${jobId}/tailored-resume`)
      .then(setTr)
      .catch(() => undefined);

  if (!loaded) return <p role="status">Carregando…</p>;
  if (!job)
    return (
      <FormAlert kind="error">{error ?? "Vaga não encontrada."}</FormAlert>
    );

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

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <Link href={`/oportunidades/${jobId}`} className="text-sm">
        ← Voltar para a vaga
      </Link>
      <header>
        <h1 className="font-display text-3xl font-semibold">CV direcionado</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Para {job.title ?? "a vaga"}
          {job.company && ` · ${job.company}`}
        </p>
      </header>

      {!tr ? (
        <section className="flex flex-col gap-3 rounded-xl border bg-card p-6">
          <p className="text-sm">
            A IA monta uma versão do seu currículo base para esta vaga:
            reordena, destaca o que a vaga pede e usa os termos dela quando são
            equivalentes à sua experiência. Cada frase aponta de onde veio,
            passa por um verificador e só entra no CV depois que você aprova. O
            currículo base não muda.
          </p>
          {errorBox}
          <Button
            type="button"
            className="self-start"
            disabled={busy}
            onClick={generate}
          >
            {busy ? "Gerando…" : "Gerar CV direcionado"}
          </Button>
        </section>
      ) : (
        <>
          <section
            aria-label="Andamento da revisão"
            className="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-4"
          >
            <div className="min-w-0 flex-1">
              <p className="font-semibold">
                {TAILORED_STATUS[tr.status] ?? tr.status}
              </p>
              <p className="text-sm text-muted-foreground">
                {progressText(tr)}
              </p>
            </div>
            {tr.counts.pending > tr.counts.flagged_pending && (
              <Button
                type="button"
                disabled={busy}
                onClick={() =>
                  act(`/api/v1/tailored-resumes/${tr.id}/approve-clean`)
                }
              >
                Aprovar as frases sem alerta
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={generate}
            >
              {busy ? "Gerando…" : "Gerar de novo"}
            </Button>
          </section>

          <p
            role="note"
            className="rounded-lg bg-accent p-3 text-sm text-accent-foreground"
          >
            Gerado por IA a partir só do seu currículo confirmado. Frases com ⚠
            foram marcadas pelo verificador (número, ferramenta ou cargo que a
            fonte não mostra) e nunca são aprovadas sozinhas.
            {tr.ai_simulated &&
              " Esta versão foi feita pela IA simulada, que só reordena o seu texto."}
          </p>
          {tr.stale && (
            <FormAlert kind="error">
              Seu currículo ou a vaga mudaram depois desta versão (por exemplo,
              com respostas às perguntas). Gere de novo para usar as novidades.
            </FormAlert>
          )}
          {errorBox}

          {tr.ats && <AtsPanel report={tr.ats} resumeId={tr.resume_id} />}

          {tr.questions.length > 0 && (
            <section
              aria-labelledby="perguntas"
              className="flex flex-col gap-3"
            >
              <div>
                <h2 id="perguntas" className="text-xl font-semibold">
                  Perguntas antes de afirmar
                </h2>
                <p className="text-sm text-muted-foreground">
                  A vaga pede isto e seu currículo não mostra. Se for verdade,
                  sua resposta vira um item novo do currículo base, já
                  confirmado.
                </p>
              </div>
              <ul className="flex flex-col gap-2">
                {tr.questions.map((q) => (
                  <QuestionCard
                    key={q.id}
                    question={q}
                    tailoredId={tr.id}
                    onUpdated={setTr}
                  />
                ))}
              </ul>
            </section>
          )}

          {tr.headline && (
            <section aria-labelledby="titulo" className="flex flex-col gap-2">
              <h2 id="titulo" className="text-xl font-semibold">
                Título
              </h2>
              <ul>
                <ChangeCard
                  change={tr.headline}
                  resumeId={tr.resume_id}
                  onUpdated={setTr}
                />
              </ul>
            </section>
          )}

          {tr.summary.length > 0 && (
            <section aria-labelledby="resumo" className="flex flex-col gap-2">
              <h2 id="resumo" className="text-xl font-semibold">
                Resumo
              </h2>
              <ul className="flex flex-col gap-2">
                {tr.summary.map((c) => (
                  <ChangeCard
                    key={c.id}
                    change={c}
                    resumeId={tr.resume_id}
                    onUpdated={setTr}
                  />
                ))}
              </ul>
            </section>
          )}

          {tr.experiences.length > 0 && (
            <section
              aria-labelledby="experiencias"
              className="flex flex-col gap-3"
            >
              <h2 id="experiencias" className="text-xl font-semibold">
                Experiências
              </h2>
              <p className="text-sm text-muted-foreground">
                Cargo, empresa e período vêm do seu currículo, sem mudança.
              </p>
              <Blocks
                blocks={tr.experiences}
                resumeId={tr.resume_id}
                onUpdated={setTr}
              />
            </section>
          )}

          {tr.skills.length > 0 && (
            <section
              aria-labelledby="competencias"
              className="flex flex-col gap-2"
            >
              <h2 id="competencias" className="text-xl font-semibold">
                Competências
              </h2>
              <ul className="grid gap-2 sm:grid-cols-2">
                {tr.skills.map((c) => (
                  <ChangeCard
                    key={c.id}
                    change={c}
                    resumeId={tr.resume_id}
                    onUpdated={setTr}
                    compact
                  />
                ))}
              </ul>
            </section>
          )}

          {tr.projects.length > 0 && (
            <section aria-labelledby="projetos" className="flex flex-col gap-3">
              <h2 id="projetos" className="text-xl font-semibold">
                Projetos
              </h2>
              <Blocks
                blocks={tr.projects}
                resumeId={tr.resume_id}
                onUpdated={setTr}
              />
            </section>
          )}

          {tr.omitted.length > 0 && (
            <section aria-labelledby="omitidas" className="text-sm">
              <h2 id="omitidas" className="font-semibold">
                Experiências deixadas de fora nesta versão
              </h2>
              <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                {tr.omitted.map((o) => (
                  <li key={o.id}>
                    <Link href={sourceHref(tr.resume_id, o.id)}>{o.label}</Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {tr.rejected.length > 0 && (
            <details className="rounded-xl border bg-card p-4 text-sm">
              <summary className="cursor-pointer font-medium">
                {tr.rejected.length} frase(s) barradas pelo verificador
              </summary>
              <ul className="mt-2 flex flex-col gap-1.5">
                {tr.rejected.map((r) => (
                  <li key={`${r.section}-${r.text}`}>
                    <span className="line-through">{r.text}</span>{" "}
                    <span className="text-muted-foreground">({r.reason})</span>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {tr.changes_summary.length > 0 && (
            <section aria-labelledby="mudancas" className="text-sm">
              <h2 id="mudancas" className="font-semibold">
                O que mudou em relação ao currículo base
              </h2>
              <ul className="mt-1 list-disc pl-5">
                {tr.changes_summary.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ul>
            </section>
          )}

          <ExportPanel
            ready={tr.status === "approved" || tr.status === "exported"}
            contactReady={tr.contact_ready}
            exports={tr.exports}
            exportPath={`/api/v1/tailored-resumes/${tr.id}/exports`}
            onExported={reload}
          />
        </>
      )}
    </div>
  );
}

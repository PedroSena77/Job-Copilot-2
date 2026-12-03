"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ExportPanel } from "@/components/tailoring/ats-export";
import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { CoverLetter, JobDetail, LetterSentence } from "@/lib/auth-types";
import { sourceHref } from "@/lib/matches";
import { REVIEW_LABELS } from "@/lib/tailoring";
import { cn } from "@/lib/utils";

const STATUS: Record<string, string> = {
  draft: "Rascunho",
  approved: "Revisada",
  exported: "Exportada",
};

const STATUS_STYLE: Record<string, string> = {
  pending: "bg-muted text-muted-foreground",
  approved: "bg-success text-success-foreground",
  edited: "bg-accent text-accent-foreground",
  rejected: "bg-destructive text-destructive-foreground",
};

/** Muda quando as frases mudam (não quando só o texto final é salvo), para reiniciar a caixa de texto. */
function sentencesKey(letter: CoverLetter): string {
  return `${letter.id}:${letter.paragraphs
    .flatMap((p) =>
      p.sentences.map((s) => `${s.id}${s.review_status}${s.text}`),
    )
    .join("|")}`;
}

export function wordsHint(count: number): string {
  if (count < 150) return `${count} palavras (o ideal é 150 a 250)`;
  if (count > 250) return `${count} palavras: está longa (o ideal é 150 a 250)`;
  return `${count} palavras`;
}

function SentenceCard({
  sentence,
  letter,
  onUpdated,
}: {
  sentence: LetterSentence;
  letter: CoverLetter;
  onUpdated: (l: CoverLetter) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(sentence.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function review(action: "approve" | "reject" | "edit") {
    setBusy(true);
    setError(null);
    try {
      const body =
        action === "edit" ? { action, final_text: draft } : { action };
      onUpdated(
        await api<CoverLetter>(
          `/api/v1/cover-letters/${letter.id}/sentences/${sentence.id}`,
          {
            method: "PATCH",
            body,
          },
        ),
      );
      setEditing(false);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível salvar.",
      );
    } finally {
      setBusy(false);
    }
  }

  const rejected = sentence.review_status === "rejected";
  return (
    <li
      aria-label={sentence.text}
      className={cn(
        "flex flex-col gap-2 rounded-lg border p-3",
        sentence.flags.length > 0 &&
          sentence.review_status === "pending" &&
          "border-warning-foreground/50 bg-warning/30",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        {editing ? (
          <div className="flex w-full flex-col gap-1.5">
            <label htmlFor={`s-${sentence.id}`} className="text-sm font-medium">
              Seu texto
            </label>
            <textarea
              id={`s-${sentence.id}`}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="min-h-16 rounded-lg border border-input bg-card p-3 text-sm"
            />
          </div>
        ) : (
          <p
            className={cn(
              "text-sm",
              rejected && "text-muted-foreground line-through",
            )}
          >
            {sentence.text}
          </p>
        )}
        {!editing && (
          <span
            className={cn(
              "shrink-0 rounded-md px-2 py-0.5 text-xs font-medium",
              STATUS_STYLE[sentence.review_status],
            )}
          >
            {REVIEW_LABELS[sentence.review_status] ?? sentence.review_status}
          </span>
        )}
      </div>
      {sentence.original_text && (
        <p className="text-xs text-muted-foreground">
          <span className="font-medium">Texto da IA:</span>{" "}
          {sentence.original_text}
        </p>
      )}
      {sentence.flags.length > 0 && (
        <ul
          className="flex flex-col gap-1 text-xs text-warning-foreground"
          aria-label="Alertas do verificador"
        >
          {sentence.flags.map((f) => (
            <li key={f.code}>⚠ {f.label}</li>
          ))}
        </ul>
      )}
      <p className="text-xs text-muted-foreground">
        {sentence.kind === "connective" ? (
          "Frase de ligação (não afirma nada sobre você)"
        ) : (
          <>
            Fonte:{" "}
            {sentence.sources.map((s, i) => (
              <span key={s.id}>
                {i > 0 && ", "}
                <Link href={sourceHref(letter.resume_id, s.id)}>{s.label}</Link>
              </span>
            ))}
          </>
        )}
      </p>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        {editing ? (
          <>
            <Button
              type="button"
              disabled={busy}
              onClick={() => review("edit")}
            >
              Salvar texto
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => setEditing(false)}
            >
              Cancelar
            </Button>
          </>
        ) : (
          <>
            {sentence.review_status !== "approved" && (
              <Button
                type="button"
                disabled={busy}
                onClick={() => review("approve")}
              >
                Aprovar
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => setEditing(true)}
            >
              Editar
            </Button>
            {!rejected && (
              <Button
                type="button"
                variant="ghost"
                disabled={busy}
                onClick={() => review("reject")}
              >
                Rejeitar
              </Button>
            )}
          </>
        )}
      </div>
    </li>
  );
}

function FinalText({
  letter,
  onUpdated,
}: {
  letter: CoverLetter;
  onUpdated: (l: CoverLetter) => void;
}) {
  const [text, setText] = useState(letter.text);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{
    kind: "error" | "success";
    text: string;
  } | null>(null);

  async function save(value: string | null) {
    setBusy(true);
    setMessage(null);
    try {
      const updated = await api<CoverLetter>(
        `/api/v1/cover-letters/${letter.id}/text`,
        {
          method: "PUT",
          body: { text: value },
        },
      );
      onUpdated(updated);
      setText(updated.text);
      setMessage({
        kind: "success",
        text:
          value === null
            ? "Voltou ao texto das frases aprovadas."
            : "Texto salvo.",
      });
    } catch (err) {
      setMessage({
        kind: "error",
        text:
          err instanceof ApiError ? err.message : "Não foi possível salvar.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(letter.text);
      setMessage({
        kind: "success",
        text: "Texto copiado. Cole no formulário da candidatura.",
      });
    } catch {
      setMessage({
        kind: "error",
        text: "Não foi possível copiar. Selecione o texto e copie manualmente.",
      });
    }
  }

  return (
    <section
      aria-labelledby="texto-final"
      className="flex flex-col gap-3 rounded-xl border bg-card p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="texto-final" className="text-xl font-semibold">
          Texto final
        </h2>
        <span className="text-sm text-muted-foreground">
          {wordsHint(letter.word_count)}
        </span>
      </div>
      <p className="text-sm text-muted-foreground">
        É assim que a carta sai. Você pode ajustar o texto inteiro; o
        verificador avisa se aparecer algo que o seu currículo não sustenta.
      </p>
      <label htmlFor="carta-texto" className="sr-only">
        Texto final da carta
      </label>
      <textarea
        id="carta-texto"
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="min-h-64 rounded-lg border border-input bg-card p-3 text-sm leading-relaxed"
      />
      {letter.text_flags.length > 0 && (
        <ul
          className="flex flex-col gap-1 text-xs text-warning-foreground"
          aria-label="Alertas do texto final"
        >
          {letter.text_flags.map((f) => (
            <li key={f.code}>⚠ {f.label}</li>
          ))}
        </ul>
      )}
      {message && <FormAlert kind={message.kind}>{message.text}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          disabled={busy || text === letter.text}
          onClick={() => save(text)}
        >
          Salvar texto
        </Button>
        {letter.text_edited && (
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={() => save(null)}
          >
            Voltar às frases aprovadas
          </Button>
        )}
        <Button type="button" variant="outline" onClick={copy}>
          Copiar texto
        </Button>
      </div>
    </section>
  );
}

export function CoverLetterReview({ jobId }: { jobId: string }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [letter, setLetter] = useState<CoverLetter | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api<JobDetail>(`/api/v1/jobs/${jobId}`),
      api<CoverLetter>(`/api/v1/jobs/${jobId}/cover-letter`).catch(() => null),
    ])
      .then(([j, l]) => {
        if (!active) return;
        setJob(j);
        setLetter(l);
      })
      .catch(() => active && setError("Vaga não encontrada."))
      .finally(() => active && setLoaded(true));
    return () => {
      active = false;
    };
  }, [jobId]);

  async function act(path: string) {
    setBusy(true);
    setError(null);
    try {
      setLetter(await api<CoverLetter>(path, { method: "POST", body: {} }));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível concluir.",
      );
    } finally {
      setBusy(false);
    }
  }
  const generate = () => act(`/api/v1/jobs/${jobId}/cover-letter`);
  const reload = () =>
    api<CoverLetter>(`/api/v1/jobs/${jobId}/cover-letter`)
      .then(setLetter)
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
        <h1 className="font-display text-3xl font-semibold">
          Carta de apresentação
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Para {job.title ?? "a vaga"}
          {job.company && ` · ${job.company}`}
        </p>
      </header>

      {!letter ? (
        <section className="flex flex-col gap-3 rounded-xl border bg-card p-6">
          <p className="text-sm">
            A IA escreve uma carta curta (150 a 250 palavras) com até 3
            evidências fortes do seu currículo para os requisitos da vaga. Cada
            fato aponta de onde veio e passa pelo verificador. Nada de salário,
            lacunas ou motivação inventada.
          </p>
          {errorBox}
          <Button
            type="button"
            className="self-start"
            disabled={busy}
            onClick={generate}
          >
            {busy ? "Escrevendo…" : "Gerar carta"}
          </Button>
        </section>
      ) : (
        <>
          <section
            aria-label="Andamento da carta"
            className="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-4"
          >
            <div className="min-w-0 flex-1">
              <p className="font-semibold">
                {STATUS[letter.status] ?? letter.status}
              </p>
              <p className="text-sm text-muted-foreground">
                {letter.pending === 0
                  ? "Todas as frases revisadas."
                  : `${letter.pending} frase(s) a revisar${letter.flagged_pending ? ` · ${letter.flagged_pending} com alerta` : ""}`}
                {" · "}
                {wordsHint(letter.word_count)}
              </p>
            </div>
            {letter.pending > letter.flagged_pending && (
              <Button
                type="button"
                disabled={busy}
                onClick={() =>
                  act(`/api/v1/cover-letters/${letter.id}/approve-clean`)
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
              {busy ? "Escrevendo…" : "Gerar de novo"}
            </Button>
          </section>

          <p
            role="note"
            className="rounded-lg bg-accent p-3 text-sm text-accent-foreground"
          >
            Gerada por IA a partir só do seu currículo confirmado. Frases com ⚠
            foram marcadas pelo verificador e nunca são aprovadas sozinhas.
            {letter.ai_simulated &&
              " Esta versão foi feita pela IA simulada, que monta frases simples a partir do seu currículo."}
          </p>
          {letter.stale && (
            <FormAlert kind="error">
              Seu currículo ou a vaga mudaram depois desta carta. Gere de novo
              para atualizar.
            </FormAlert>
          )}
          {errorBox}

          {letter.questions.length > 0 && (
            <section
              aria-labelledby="carta-perguntas"
              className="rounded-xl border border-warning bg-warning p-4 text-sm text-warning-foreground"
            >
              <h2 id="carta-perguntas" className="font-semibold">
                O que a IA não pôde afirmar
              </h2>
              <ul className="mt-2 list-disc pl-5">
                {letter.questions.map((q) => (
                  <li key={q}>{q}</li>
                ))}
              </ul>
              <p className="mt-2">
                Se for verdade, acrescente ao seu currículo em{" "}
                <Link href="/curriculos">Currículos</Link> e gere de novo.
              </p>
            </section>
          )}

          <section aria-labelledby="frases" className="flex flex-col gap-4">
            <h2 id="frases" className="text-xl font-semibold">
              Frase por frase
            </h2>
            {letter.paragraphs.map((p, i) => (
              <div key={i} className="flex flex-col gap-2">
                <h3 className="text-sm font-medium text-muted-foreground">
                  Parágrafo {i + 1}
                </h3>
                <ul className="flex flex-col gap-2">
                  {p.sentences.map((s) => (
                    <SentenceCard
                      key={s.id}
                      sentence={s}
                      letter={letter}
                      onUpdated={setLetter}
                    />
                  ))}
                </ul>
              </div>
            ))}
          </section>

          {letter.rejected.length > 0 && (
            <details className="rounded-xl border bg-card p-4 text-sm">
              <summary className="cursor-pointer font-medium">
                {letter.rejected.length} frase(s) barradas pelo verificador
              </summary>
              <ul className="mt-2 flex flex-col gap-1.5">
                {letter.rejected.map((r) => (
                  <li key={r.text}>
                    <span className="line-through">{r.text}</span>{" "}
                    <span className="text-muted-foreground">({r.reason})</span>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {letter.status !== "draft" && (
            <FinalText
              key={sentencesKey(letter)}
              letter={letter}
              onUpdated={setLetter}
            />
          )}

          <ExportPanel
            ready={letter.status !== "draft"}
            contactReady={letter.contact_ready}
            exports={letter.exports}
            exportPath={`/api/v1/cover-letters/${letter.id}/exports`}
            onExported={reload}
            description="A carta sai com seu nome, contato e a data, em uma coluna e com fontes padrão. Depois de gerar, o app relê o arquivo para conferir."
          />
        </>
      )}
    </div>
  );
}

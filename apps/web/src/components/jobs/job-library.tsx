"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { AIModeNotice } from "@/components/ai-mode-notice";
import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { Job, JobListItem } from "@/lib/auth-types";
import { duplicateJobId, jobFacts, jobTitle, SOURCE_LABELS } from "@/lib/jobs";
import { scoreBand } from "@/lib/matches";
import { useAISetup } from "@/lib/use-ai-setup";
import { cn } from "@/lib/utils";

const BAND_STYLE = {
  high: "bg-success text-success-foreground",
  medium: "bg-warning text-warning-foreground",
  low: "bg-destructive text-destructive-foreground",
} as const;

const DATE = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });

type Mode = "text" | "url" | "file";
const MODES: { id: Mode; label: string }[] = [
  { id: "text", label: "Colar texto" },
  { id: "url", label: "Colar link" },
  { id: "file", label: "Enviar arquivo" },
];

const STATUS_LABELS: Record<Job["extraction_status"], string> = {
  pending: "Lendo…",
  ready: "Pronta",
  failed: "Não foi possível ler",
};

export function JobImport() {
  const router = useRouter();
  const { status, allowed } = useAISetup();
  const [mode, setMode] = useState<Mode>("text");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [existing, setExisting] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(null);
    setExisting(null);
    let request: Promise<Job>;
    if (mode === "text") {
      const text = String(form.get("text") ?? "").trim();
      if (text.length < 80) {
        setError(
          "Cole a descrição completa da vaga (pelo menos algumas linhas).",
        );
        return;
      }
      const sourceUrl = String(form.get("source_url") ?? "").trim();
      request = api<Job>("/api/v1/jobs/text", {
        method: "POST",
        body: sourceUrl ? { text, source_url: sourceUrl } : { text },
      });
    } else if (mode === "url") {
      const url = String(form.get("url") ?? "").trim();
      if (!url) {
        setError("Cole o link da vaga.");
        return;
      }
      request = api<Job>("/api/v1/jobs/url", { method: "POST", body: { url } });
    } else {
      if (!file || file.size === 0) {
        setError("Escolha um arquivo PDF ou DOCX.");
        return;
      }
      const body = new FormData();
      body.set("file", file);
      request = api<Job>("/api/v1/jobs/file", { method: "POST", body });
    }
    setSending(true);
    try {
      const job = await request;
      router.push(`/oportunidades/${job.id}`);
    } catch (err) {
      setSending(false);
      if (err instanceof ApiError) {
        setError(err.message);
        setExisting(err.status === 409 ? duplicateJobId(err.detail) : null);
      } else {
        setError("Não foi possível importar a vaga.");
      }
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <AIModeNotice status={status} />
      <section
        aria-labelledby="importar"
        className="rounded-xl border bg-card p-6"
      >
        <h2 id="importar" className="text-lg font-semibold">
          Adicionar vaga
        </h2>
        <p className="mt-1 mb-4 text-sm text-muted-foreground">
          A IA separa cargo, empresa, requisitos e palavras-chave, e você
          confere tudo. A candidatura continua sendo sua, no site da vaga.
        </p>
        {allowed === false ? (
          <FormAlert kind="error">
            Para ler vagas com IA, autorize &quot;Processar meus currículos e
            vagas com IA&quot; em{" "}
            <Link href="/configuracoes">Configurações › Privacidade</Link>.
          </FormAlert>
        ) : (
          <>
            <div
              role="tablist"
              aria-label="Como adicionar"
              className="mb-4 flex flex-wrap gap-1 rounded-lg bg-muted p-1"
            >
              {MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  role="tab"
                  aria-selected={mode === m.id}
                  onClick={() => {
                    setMode(m.id);
                    setError(null);
                    setExisting(null);
                  }}
                  className={cn(
                    "min-h-10 flex-1 rounded-md px-3 text-sm font-medium",
                    mode === m.id
                      ? "bg-card shadow-sm"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <form onSubmit={submit} className="flex flex-col gap-3" noValidate>
              {mode === "text" && (
                <>
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="text" className="text-sm font-medium">
                      Texto da vaga
                    </label>
                    <textarea
                      id="text"
                      name="text"
                      className="min-h-56 rounded-lg border border-input bg-card p-3 text-sm"
                      placeholder="Cole aqui a descrição completa: cargo, empresa, requisitos, responsabilidades…"
                    />
                  </div>
                  <Field
                    id="source_url"
                    name="source_url"
                    type="url"
                    label="Link da vaga (opcional)"
                    hint="Só guardamos para você voltar à vaga e se candidatar. O app não abre esse link."
                  />
                </>
              )}
              {mode === "url" && (
                <Field
                  id="url"
                  name="url"
                  type="url"
                  label="Link da vaga"
                  placeholder="https://"
                  hint="Funciona com páginas de carreira das empresas (inclusive Greenhouse e Lever). LinkedIn, Gupy, Indeed e outros sites de emprego não permitem leitura automática: para eles, use Colar texto."
                />
              )}
              {mode === "file" && (
                <div className="flex flex-col gap-1.5">
                  <label htmlFor="job-file" className="text-sm font-medium">
                    Arquivo da vaga
                  </label>
                  <input
                    id="job-file"
                    name="file"
                    type="file"
                    accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    className="text-sm file:mr-3 file:min-h-10 file:rounded-lg file:border file:border-input file:bg-card file:px-3 file:text-sm"
                  />
                  <p className="text-xs text-muted-foreground">
                    PDF com texto selecionável ou DOCX, até 5 MB.
                  </p>
                </div>
              )}
              {error && (
                <FormAlert kind="error">
                  {error}
                  {existing && (
                    <>
                      {" "}
                      <Link href={`/oportunidades/${existing}`}>
                        Abrir a vaga
                      </Link>
                    </>
                  )}
                </FormAlert>
              )}
              <Button
                type="submit"
                disabled={sending || allowed === null}
                className="self-start"
              >
                {sending
                  ? mode === "url"
                    ? "Abrindo a página…"
                    : "Enviando…"
                  : "Adicionar e ler com IA"}
              </Button>
            </form>
          </>
        )}
      </section>
    </div>
  );
}

export function JobList() {
  const [jobs, setJobs] = useState<JobListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api<JobListItem[]>("/api/v1/jobs")
      .then((list) => active && setJobs(list))
      .catch(() => active && setError("Não foi possível carregar suas vagas."));
    return () => {
      active = false;
    };
  }, []);

  return (
    <section aria-labelledby="minhas" className="flex flex-col gap-3">
      <h2 id="minhas" className="text-lg font-semibold">
        Minhas vagas
      </h2>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      {jobs === null ? (
        !error && <p role="status">Carregando…</p>
      ) : jobs.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Nenhuma vaga ainda. Adicione a primeira acima.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {jobs.map((job) => (
            <li key={job.id}>
              <Link
                href={`/oportunidades/${job.id}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-card p-4 no-underline hover:bg-secondary"
              >
                <span className="flex min-w-0 flex-col">
                  <span className="font-medium text-foreground">
                    {jobTitle(job)}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {[
                      jobFacts(job),
                      `${SOURCE_LABELS[job.source]} · ${DATE.format(new Date(job.created_at))}`,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </span>
                {job.match_score != null ? (
                  <span
                    className={cn(
                      "rounded-md px-2 py-0.5 text-sm font-semibold",
                      BAND_STYLE[scoreBand(job.match_score)],
                    )}
                    aria-label={`Aderência ${job.match_score} de 100`}
                  >
                    {job.match_score}
                  </span>
                ) : (
                  <span className="text-sm text-muted-foreground">
                    {job.extraction_status === "ready"
                      ? "Não analisada"
                      : STATUS_LABELS[job.extraction_status]}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

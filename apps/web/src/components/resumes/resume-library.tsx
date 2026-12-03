"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { AIStatus, ConsentState, Resume } from "@/lib/auth-types";
import { STATUS_LABELS } from "@/lib/resumes";

const DATE = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });

export function AIModeNotice({ status }: { status: AIStatus | null }) {
  if (!status) return null;
  if (!status.configured) {
    return (
      <FormAlert kind="error">
        A IA não está configurada neste ambiente. O envio funciona, mas a
        leitura automática vai falhar até alguém configurar o provedor (veja o
        README).
      </FormAlert>
    );
  }
  if (status.simulated) {
    return (
      <p
        role="note"
        className="rounded-lg bg-warning p-3 text-sm text-warning-foreground"
      >
        Modo de demonstração: a leitura usa uma <strong>IA simulada</strong>,
        gratuita e bem mais simples que a real. Serve para conhecer o fluxo;
        para usar com o seu CV de verdade, configure o provedor de IA.
      </p>
    );
  }
  return null;
}

export function ResumeLibrary() {
  const router = useRouter();
  const [resumes, setResumes] = useState<Resume[] | null>(null);
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null);
  const [aiAllowed, setAiAllowed] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [file, setFile] = useState<File | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api<Resume[]>("/api/v1/resumes"),
      api<AIStatus>("/api/v1/ai/status"),
      api<ConsentState>("/api/v1/consents"),
    ])
      .then(([list, status, consents]) => {
        if (!active) return;
        setResumes(list);
        setAiStatus(status);
        setAiAllowed(
          consents.items.some(
            (i) => i.purpose === "ai_processing" && i.granted,
          ),
        );
      })
      .catch(() => {
        if (active) setError("Não foi possível carregar seus currículos.");
      });
    return () => {
      active = false;
    };
  }, []);

  async function onUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || file.size === 0) {
      setError("Escolha um arquivo PDF ou DOCX.");
      return;
    }
    const form = new FormData();
    form.set("file", file);
    const title = String(
      new FormData(event.currentTarget).get("title") ?? "",
    ).trim();
    if (title) form.set("title", title);
    setUploading(true);
    setError(null);
    try {
      const created = await api<Resume>("/api/v1/resumes", {
        method: "POST",
        body: form,
      });
      router.push(`/curriculos/${created.id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível enviar o arquivo.",
      );
      setUploading(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <AIModeNotice status={aiStatus} />
      <section
        aria-labelledby="enviar"
        className="rounded-xl border bg-card p-6"
      >
        <h2 id="enviar" className="text-lg font-semibold">
          Enviar currículo
        </h2>
        <p className="mt-1 mb-4 text-sm text-muted-foreground">
          PDF com texto selecionável ou DOCX, até 5 MB. A IA separa
          experiências, formação e competências, e você confirma item por item.
          Telefone, e-mail e documentos são mascarados antes de qualquer envio à
          IA.
        </p>
        {aiAllowed === false ? (
          <FormAlert kind="error">
            Para ler o currículo com IA, autorize &quot;Processar meus
            currículos e vagas com IA&quot; em{" "}
            <Link href="/configuracoes">Configurações › Privacidade</Link>.
          </FormAlert>
        ) : (
          <form onSubmit={onUpload} className="flex flex-col gap-3" noValidate>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="file" className="text-sm font-medium">
                Arquivo
              </label>
              <input
                id="file"
                name="file"
                type="file"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                className="text-sm file:mr-3 file:min-h-10 file:rounded-lg file:border file:border-input file:bg-card file:px-3 file:text-sm"
              />
            </div>
            <Field
              id="title"
              name="title"
              label="Nome desta versão (opcional)"
              hint="Ex.: CV 2026 — Back-end"
            />
            <Button
              type="submit"
              disabled={uploading || aiAllowed === null}
              className="self-start"
            >
              {uploading ? "Enviando…" : "Enviar e ler com IA"}
            </Button>
          </form>
        )}
        {error && (
          <div className="mt-3">
            <FormAlert kind="error">{error}</FormAlert>
          </div>
        )}
      </section>

      <section aria-labelledby="meus" className="flex flex-col gap-3">
        <h2 id="meus" className="text-lg font-semibold">
          Meus currículos
        </h2>
        {resumes === null ? (
          !error && <p role="status">Carregando…</p>
        ) : resumes.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Nenhum currículo ainda. Envie o primeiro acima.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {resumes.map((r) => (
              <li key={r.id}>
                <Link
                  href={`/curriculos/${r.id}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-card p-4 no-underline hover:bg-secondary"
                >
                  <span className="flex flex-col">
                    <span className="font-medium text-foreground">
                      {r.title}
                      {r.is_base && (
                        <span className="ml-2 rounded-md bg-accent px-2 py-0.5 text-xs text-accent-foreground">
                          Base
                        </span>
                      )}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      Enviado em {DATE.format(new Date(r.created_at))}
                    </span>
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {STATUS_LABELS[r.status] ?? r.status}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

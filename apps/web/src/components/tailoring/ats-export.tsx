"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError, downloadFile } from "@/lib/api";
import type { AtsReport, ExportInfo, FormatCheck } from "@/lib/auth-types";
import { sourceHref } from "@/lib/matches";
import { cn } from "@/lib/utils";

const STATUS_TEXT = {
  present: "No CV",
  evidenced: "Pode entrar (você comprova)",
  not_evidenced: "Sem evidência (fica de fora)",
} as const;

const STATUS_STYLE = {
  present: "bg-success text-success-foreground",
  evidenced: "bg-warning text-warning-foreground",
  not_evidenced: "bg-muted text-muted-foreground",
} as const;

const IMPORTANCE = {
  high: "muito citado",
  medium: "citado",
  low: "mencionado",
} as const;

export function AtsPanel({
  report,
  resumeId,
}: {
  report: AtsReport;
  resumeId: string;
}) {
  if (!report.available) {
    return (
      <section aria-labelledby="ats" className="rounded-xl border bg-card p-4">
        <h2 id="ats" className="text-xl font-semibold">
          Compatibilidade com ATS
        </h2>
        <p className="mt-2 text-sm text-muted-foreground">{report.reason}</p>
      </section>
    );
  }
  const order = ["present", "evidenced", "not_evidenced"] as const;
  return (
    <section
      aria-labelledby="ats"
      className="flex flex-col gap-4 rounded-xl border bg-card p-6"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="ats" className="text-xl font-semibold">
            Compatibilidade com ATS
          </h2>
          <p className="text-sm text-muted-foreground">
            Palavras-chave da vaga que aparecem no seu CV, com peso pela
            importância. É uma estimativa: cada sistema de triagem funciona de
            um jeito.
          </p>
        </div>
        <p className="text-right">
          <span className="font-display text-3xl font-semibold">
            {report.coverage ?? 0}%
          </span>
          <span className="block text-xs text-muted-foreground">
            {report.present} de {report.total} termos
          </span>
        </p>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-muted"
        role="meter"
        aria-label="Cobertura de palavras-chave"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={report.coverage ?? 0}
      >
        <div
          className="h-full rounded-full bg-primary"
          style={{ width: `${report.coverage ?? 0}%` }}
        />
      </div>
      {report.overused.length > 0 && (
        <FormAlert kind="error">
          Repetido demais (mais de 2 vezes), o que pode parecer lista de
          palavras-chave: {report.overused.join(", ")}. Edite ou rejeite alguma
          das frases.
        </FormAlert>
      )}
      {order.map((status) => {
        const terms = report.terms.filter((t) => t.status === status);
        if (terms.length === 0) return null;
        return (
          <div key={status}>
            <h3 className="mb-2 text-sm font-medium">
              {STATUS_TEXT[status]} ({terms.length})
            </h3>
            <ul
              className="flex flex-col gap-1.5"
              aria-label={STATUS_TEXT[status]}
            >
              {terms.map((t) => (
                <li
                  key={t.term}
                  className="flex flex-wrap items-center gap-2 text-sm"
                >
                  <span
                    className={cn(
                      "rounded-md px-2 py-0.5 text-xs font-medium",
                      STATUS_STYLE[status],
                    )}
                  >
                    {t.term}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {IMPORTANCE[t.importance as keyof typeof IMPORTANCE] ??
                      t.importance}
                    {t.mentions > 0 && ` · ${t.mentions}× no CV`}
                  </span>
                  {status === "evidenced" &&
                    t.sources.map((s) => (
                      <Link
                        key={s.id}
                        href={sourceHref(resumeId, s.id)}
                        className="text-xs"
                      >
                        {s.label}
                      </Link>
                    ))}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      {report.terms.some((t) => t.status === "evidenced") && (
        <p className="text-xs text-muted-foreground">
          Para incluir um termo que você comprova, edite uma frase cuja fonte o
          sustenta, ou gere de novo.
        </p>
      )}
    </section>
  );
}

function Checks({ checks }: { checks: FormatCheck[] }) {
  return (
    <ul
      className="grid gap-1 text-xs sm:grid-cols-2"
      aria-label="Checagens de formato"
    >
      {checks.map((c) => (
        <li
          key={c.code}
          className={c.ok ? "text-success-foreground" : "text-destructive"}
        >
          {c.ok ? "✓" : "✗"} {c.label}
          {!c.ok && c.detail && ` (${c.detail})`}
        </li>
      ))}
    </ul>
  );
}

type ExportPanelProps = {
  /** Tudo revisado (frases sem pendência e perguntas fechadas). */
  ready: boolean;
  contactReady: boolean;
  exports: ExportInfo[];
  /** Rota POST que gera o arquivo, ex.: /api/v1/tailored-resumes/{id}/exports */
  exportPath: string;
  onExported: () => void;
  description?: string;
};

export function ExportPanel({
  ready,
  contactReady,
  exports,
  exportPath,
  onExported,
  description = "Só entram as frases que você aprovou ou editou. Formato pensado para sistemas de triagem: uma coluna, sem tabelas nem imagens, títulos padrão e datas MM/AAAA. Depois de gerar, o app relê o arquivo para conferir.",
}: ExportPanelProps) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(format: "docx" | "pdf") {
    setBusy(format);
    setError(null);
    try {
      const info = await api<ExportInfo>(exportPath, {
        method: "POST",
        body: { format },
      });
      await downloadFile(`/api/v1/exports/${info.id}/download`, info.file_name);
      onExported();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível exportar.",
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <section
      aria-labelledby="exportar"
      className="flex flex-col gap-3 rounded-xl border bg-card p-6"
    >
      <h2 id="exportar" className="text-xl font-semibold">
        Exportar
      </h2>
      {!ready ? (
        <p className="text-sm text-muted-foreground">
          Fica liberado quando não houver frases a revisar nem perguntas
          abertas.
        </p>
      ) : !contactReady ? (
        <FormAlert kind="error">
          Falta o seu nome e contato no topo do CV. Preencha em{" "}
          <Link href="/configuracoes#contato">
            Configurações › Dados de contato para o CV
          </Link>
          .
        </FormAlert>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">{description}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              disabled={busy !== null}
              onClick={() => run("docx")}
            >
              {busy === "docx" ? "Gerando…" : "Baixar Word (.docx)"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={busy !== null}
              onClick={() => run("pdf")}
            >
              {busy === "pdf" ? "Gerando…" : "Baixar PDF"}
            </Button>
          </div>
        </>
      )}
      {error && <FormAlert kind="error">{error}</FormAlert>}
      {exports.length > 0 && (
        <div className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">Arquivos gerados</h3>
          <ul className="flex flex-col gap-3">
            {exports.map((e) => (
              <li
                key={e.id}
                className="flex flex-col gap-1.5 rounded-lg border p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <button
                    type="button"
                    className="text-left text-primary underline underline-offset-2"
                    onClick={() =>
                      downloadFile(
                        `/api/v1/exports/${e.id}/download`,
                        e.file_name,
                      ).catch(() =>
                        setError("Não foi possível baixar o arquivo."),
                      )
                    }
                  >
                    {e.file_name}
                  </button>
                  <span className="text-xs text-muted-foreground">
                    {new Date(e.created_at).toLocaleString("pt-BR")}
                  </span>
                </div>
                <Checks checks={e.format_checks} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

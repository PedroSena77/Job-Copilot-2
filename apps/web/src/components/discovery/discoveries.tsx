"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { DiscoveredJob, DiscoveryStatus } from "@/lib/auth-types";
import { WORK_MODE_LABELS } from "@/lib/labels";
import { cn } from "@/lib/utils";

const DATE = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });
const SOURCES: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  jooble: "Jooble",
  adzuna: "Adzuna",
  email_alert: "Alerta por e-mail",
};
const TABS = [
  { id: "new", label: "Novas" },
  { id: "imported", label: "Levadas para Oportunidades" },
  { id: "dismissed", label: "Descartadas" },
] as const;
type Tab = (typeof TABS)[number]["id"];

export function DiscoveryCard({
  item,
  onImport,
  onDismiss,
  busy,
}: {
  item: DiscoveredJob;
  onImport?: () => void;
  onDismiss?: () => void;
  busy: boolean;
}) {
  const facts = [
    item.company,
    item.location,
    item.work_mode
      ? WORK_MODE_LABELS[item.work_mode as keyof typeof WORK_MODE_LABELS]
      : null,
  ].filter(Boolean);
  return (
    <li
      className="flex flex-col gap-3 rounded-xl border bg-card p-4"
      aria-label={item.title}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold">{item.title}</h3>
          <p className="text-sm text-muted-foreground">{facts.join(" · ")}</p>
          <p className="text-xs text-muted-foreground">
            {SOURCES[item.source] ?? item.source}
            {item.search_name && ` · busca “${item.search_name}”`}
            {item.posted_at &&
              ` · publicada em ${DATE.format(new Date(item.posted_at))}`}
          </p>
        </div>
        {item.prefilter_score != null && (
          <span
            className="flex flex-col items-center rounded-lg bg-muted px-3 py-1.5"
            title="Pré-relevância: calculada sem IA, só com as suas buscas. Não é a nota de aderência."
          >
            <span className="text-lg font-semibold leading-none">
              {item.prefilter_score}
            </span>
            <span className="text-[10px] text-muted-foreground">
              pré-relevância
            </span>
          </span>
        )}
      </div>
      {item.prefilter_reasons.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label="Por que apareceu">
          {item.prefilter_reasons.map((r) => (
            <li
              key={r}
              className="rounded-md bg-accent px-2 py-0.5 text-xs text-accent-foreground"
            >
              {r}
            </li>
          ))}
        </ul>
      )}
      {item.low_confidence && (
        <p className="text-xs text-muted-foreground">
          A vaga não informa o modelo de trabalho ou o local: confira.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <a
          href={item.canonical_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-10 items-center rounded-lg border px-4 text-sm font-medium no-underline"
        >
          Ver vaga original ↗
        </a>
        {onImport && (
          <Button type="button" disabled={busy} onClick={onImport}>
            Trazer para Oportunidades
          </Button>
        )}
        {item.job_id && (
          <Link
            href={`/oportunidades/${item.job_id}`}
            className="inline-flex min-h-10 items-center rounded-lg border px-4 text-sm font-medium no-underline"
          >
            Abrir em Oportunidades
          </Link>
        )}
        {onDismiss && (
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={onDismiss}
          >
            Descartar
          </Button>
        )}
      </div>
    </li>
  );
}

export function Discoveries() {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("new");
  const [items, setItems] = useState<DiscoveredJob[] | null>(null);
  const [status, setStatus] = useState<DiscoveryStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api<DiscoveredJob[]>(`/api/v1/discovered-jobs?status=${tab}`),
      api<DiscoveryStatus>("/api/v1/discovery/status"),
    ])
      .then(([list, st]) => {
        if (!active) return;
        setItems(list);
        setStatus(st);
      })
      .catch(
        () => active && setError("Não foi possível carregar as descobertas."),
      );
    return () => {
      active = false;
    };
  }, [tab]);

  async function importItem(item: DiscoveredJob) {
    setBusy(true);
    setError(null);
    try {
      const result = await api<{ job_id: string }>(
        `/api/v1/discovered-jobs/${item.id}/import`,
        { method: "POST" },
      );
      router.push(`/oportunidades/${result.job_id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível trazer a vaga.",
      );
      setBusy(false);
    }
  }

  async function dismiss(item: DiscoveredJob) {
    setBusy(true);
    try {
      await api(`/api/v1/discovered-jobs/${item.id}/dismiss`, {
        method: "POST",
      });
      setItems((list) => list && list.filter((i) => i.id !== item.id));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível descartar.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p
        role="note"
        className="rounded-lg bg-accent p-3 text-sm text-accent-foreground"
      >
        A <strong>pré-relevância</strong> é calculada sem IA, só comparando a
        vaga com suas buscas. Para a nota de aderência ao seu currículo, traga a
        vaga para Oportunidades e clique em &quot;Analisar aderência&quot;.
      </p>
      <div
        role="tablist"
        aria-label="Situação"
        className="flex flex-wrap gap-1 rounded-lg bg-muted p-1"
      >
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => {
              setItems(null);
              setTab(t.id);
            }}
            className={cn(
              "min-h-10 flex-1 rounded-md px-3 text-sm font-medium",
              tab === t.id
                ? "bg-card shadow-sm"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      {items === null ? (
        !error && <p role="status">Carregando…</p>
      ) : items.length === 0 ? (
        <div className="rounded-xl border bg-card p-6 text-sm">
          {tab !== "new" ? (
            <p className="text-muted-foreground">Nada aqui ainda.</p>
          ) : status && !status.consent ? (
            <p>
              Para receber vagas automaticamente, autorize a busca em{" "}
              <Link href="/configuracoes">Configurações › Privacidade</Link> e
              crie uma busca em <Link href="/fontes">Fontes de vagas</Link>.
            </p>
          ) : status && status.searches === 0 ? (
            <p>
              Crie sua primeira busca em{" "}
              <Link href="/fontes">Fontes de vagas</Link>: palavras-chave, local
              e modelo de trabalho. As vagas que combinarem aparecem aqui.
            </p>
          ) : (
            <p className="text-muted-foreground">
              Nada novo por enquanto. O catálogo é consultado uma vez por dia e
              as vagas que combinarem com suas buscas aparecem aqui.
            </p>
          )}
        </div>
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((item) => (
            <DiscoveryCard
              key={item.id}
              item={item}
              busy={busy}
              onImport={tab === "new" ? () => importItem(item) : undefined}
              onDismiss={tab === "new" ? () => dismiss(item) : undefined}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

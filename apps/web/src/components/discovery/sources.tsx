"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  CompanyFollow,
  DiscoveryStatus,
  SavedSearch,
  SavedSearchRun,
  Seniority,
  WorkMode,
} from "@/lib/auth-types";
import { SENIORITY_LABELS, splitList, WORK_MODE_LABELS } from "@/lib/labels";

const DATE = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
});

type Draft = Partial<SavedSearch>;

export function searchPayload(form: FormData) {
  return {
    name: String(form.get("name") ?? "").trim(),
    keywords: splitList(String(form.get("keywords") ?? "")),
    locations: splitList(String(form.get("locations") ?? "")),
    work_modes: form.getAll("work_modes").map(String) as WorkMode[],
    seniority: form.getAll("seniority").map(String) as Seniority[],
    frequency:
      (String(form.get("frequency") ?? "daily") as "daily" | "weekly") ??
      "daily",
    active: form.get("active") === "on",
  };
}

function SearchForm({
  initial,
  onSaved,
  onCancel,
}: {
  initial: Draft | null;
  onSaved: (run: SavedSearchRun) => void;
  onCancel: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const key = initial?.id ?? "nova";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = searchPayload(new FormData(event.currentTarget));
    if (!body.name || body.keywords.length === 0) {
      setError(
        "Dê um nome e pelo menos uma palavra-chave (ex.: Python, Analista de Dados).",
      );
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const run = await api<SavedSearchRun>(
        initial?.id
          ? `/api/v1/saved-searches/${initial.id}`
          : "/api/v1/saved-searches",
        { method: initial?.id ? "PUT" : "POST", body },
      );
      onSaved(run);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível salvar a busca.",
      );
      setSaving(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-4 rounded-lg border p-4"
      noValidate
      aria-label="Busca salva"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          id={`${key}-name`}
          name="name"
          label="Nome da busca"
          defaultValue={initial?.name ?? ""}
        />
        <Field
          id={`${key}-keywords`}
          name="keywords"
          label="Palavras-chave"
          hint="Separe por vírgula. Cada uma é procurada no título e na descrição."
          defaultValue={(initial?.keywords ?? []).join(", ")}
        />
        <Field
          id={`${key}-locations`}
          name="locations"
          label="Locais (opcional)"
          hint="Vazio = usa os do seu perfil. Vagas remotas sempre entram."
          defaultValue={(initial?.locations ?? []).join(", ")}
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${key}-frequency`} className="text-sm font-medium">
            Frequência do resumo
          </label>
          <select
            id={`${key}-frequency`}
            name="frequency"
            defaultValue={initial?.frequency ?? "daily"}
            className="min-h-10 rounded-lg border border-input bg-card px-3 text-sm"
          >
            <option value="daily">Diária</option>
            <option value="weekly">Semanal</option>
          </select>
        </div>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium">
          Modelo de trabalho (vazio = os do seu perfil)
        </legend>
        <div className="flex flex-wrap gap-4">
          {(Object.entries(WORK_MODE_LABELS) as [WorkMode, string][]).map(
            ([value, label]) => (
              <label
                key={value}
                className="flex min-h-10 items-center gap-2 text-sm"
              >
                <input
                  type="checkbox"
                  name="work_modes"
                  value={value}
                  className="size-4"
                  defaultChecked={initial?.work_modes?.includes(value)}
                />
                {label}
              </label>
            ),
          )}
        </div>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium">
          Senioridade (vazio = a do seu perfil)
        </legend>
        <div className="flex flex-wrap gap-4">
          {(Object.entries(SENIORITY_LABELS) as [Seniority, string][]).map(
            ([value, label]) => (
              <label
                key={value}
                className="flex min-h-10 items-center gap-2 text-sm"
              >
                <input
                  type="checkbox"
                  name="seniority"
                  value={value}
                  className="size-4"
                  defaultChecked={initial?.seniority?.includes(value)}
                />
                {label}
              </label>
            ),
          )}
        </div>
      </fieldset>
      <label className="flex min-h-10 items-center gap-2 text-sm">
        <input
          type="checkbox"
          name="active"
          className="size-4"
          defaultChecked={initial?.active ?? true}
        />
        Busca ativa
      </label>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>
          {saving ? "Salvando…" : "Salvar e buscar"}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

function summary(s: SavedSearch): string {
  const parts = [
    s.locations.length ? s.locations.join(", ") : "locais do perfil",
    s.work_modes.length
      ? s.work_modes.map((m) => WORK_MODE_LABELS[m]).join("/")
      : "modelos do perfil",
    s.seniority.length
      ? s.seniority.map((x) => SENIORITY_LABELS[x]).join("/")
      : "senioridade do perfil",
    s.frequency === "weekly" ? "resumo semanal" : "resumo diário",
  ];
  return parts.join(" · ");
}

export function SourcesPanel() {
  const [status, setStatus] = useState<DiscoveryStatus | null>(null);
  const [searches, setSearches] = useState<SavedSearch[]>([]);
  const [follows, setFollows] = useState<CompanyFollow[]>([]);
  const [editing, setEditing] = useState<Draft | null | "new">(null);
  const [message, setMessage] = useState<{
    kind: "error" | "success";
    text: string;
  } | null>(null);
  const [followUrl, setFollowUrl] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [st, ss, fs] = await Promise.all([
      api<DiscoveryStatus>("/api/v1/discovery/status"),
      api<SavedSearch[]>("/api/v1/saved-searches"),
      api<CompanyFollow[]>("/api/v1/company-follows"),
    ]);
    setStatus(st);
    setSearches(ss);
    setFollows(fs);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      api<DiscoveryStatus>("/api/v1/discovery/status"),
      api<SavedSearch[]>("/api/v1/saved-searches"),
      api<CompanyFollow[]>("/api/v1/company-follows"),
    ])
      .then(([st, ss, fs]) => {
        if (!active) return;
        setStatus(st);
        setSearches(ss);
        setFollows(fs);
      })
      .catch(
        () =>
          active &&
          setMessage({
            kind: "error",
            text: "Não foi possível carregar suas fontes.",
          }),
      );
    return () => {
      active = false;
    };
  }, []);

  function found(run: SavedSearchRun) {
    setEditing(null);
    setMessage({
      kind: "success",
      text:
        run.new_discoveries > 0
          ? `Busca “${run.search.name}” salva: ${run.new_discoveries} vaga(s) nova(s) em Descobertas.`
          : `Busca “${run.search.name}” salva. Nada novo no catálogo agora; a coleta diária continua procurando.`,
    });
    void load();
  }

  async function act(fn: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await fn();
    } catch (err) {
      setMessage({
        kind: "error",
        text:
          err instanceof ApiError ? err.message : "Não foi possível concluir.",
      });
    } finally {
      setBusy(false);
    }
  }

  if (!status)
    return message ? (
      <FormAlert kind="error">{message.text}</FormAlert>
    ) : (
      <p role="status">Carregando…</p>
    );

  return (
    <div className="flex flex-col gap-6">
      {!status.consent && (
        <FormAlert kind="error">
          Para o app buscar vagas para você, autorize &quot;Buscar vagas para
          mim automaticamente&quot; em{" "}
          <Link href="/configuracoes">Configurações › Privacidade</Link>.
        </FormAlert>
      )}
      {message && <FormAlert kind={message.kind}>{message.text}</FormAlert>}

      <section
        aria-labelledby="buscas"
        className="flex flex-col gap-3 rounded-xl border bg-card p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 id="buscas" className="text-lg font-semibold">
              Buscas salvas
            </h2>
            <p className="text-sm text-muted-foreground">
              Diga uma vez o que procura. O app cruza com as vagas novas todos
              os dias (até 10 buscas).
            </p>
          </div>
          {editing === null && status.consent && searches.length < 10 && (
            <Button type="button" onClick={() => setEditing("new")}>
              Nova busca
            </Button>
          )}
        </div>
        {editing === "new" && (
          <SearchForm
            initial={null}
            onSaved={found}
            onCancel={() => setEditing(null)}
          />
        )}
        {searches.length === 0 && editing === null && (
          <p className="text-sm text-muted-foreground">Nenhuma busca ainda.</p>
        )}
        <ul className="flex flex-col gap-2">
          {searches.map((s) =>
            editing !== null && editing !== "new" && editing.id === s.id ? (
              <li key={s.id}>
                <SearchForm
                  initial={s}
                  onSaved={found}
                  onCancel={() => setEditing(null)}
                />
              </li>
            ) : (
              <li
                key={s.id}
                className="flex flex-col gap-2 rounded-lg border p-4"
                aria-label={s.name}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-medium">
                      {s.name}
                      {!s.active && (
                        <span className="ml-2 text-xs text-muted-foreground">
                          (pausada)
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {summary(s)}
                    </p>
                  </div>
                  <ul
                    className="flex flex-wrap gap-1.5"
                    aria-label="Palavras-chave"
                  >
                    {s.keywords.map((k) => (
                      <li
                        key={k}
                        className="rounded-md bg-muted px-2 py-0.5 text-xs"
                      >
                        {k}
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={busy || !status.consent}
                    onClick={() =>
                      act(async () =>
                        found(
                          await api<SavedSearchRun>(
                            `/api/v1/saved-searches/${s.id}/run`,
                            { method: "POST" },
                          ),
                        ),
                      )
                    }
                  >
                    Buscar agora
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => setEditing(s)}
                  >
                    Editar
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={busy}
                    onClick={() =>
                      act(async () => {
                        await api(`/api/v1/saved-searches/${s.id}`, {
                          method: "DELETE",
                        });
                        await load();
                      })
                    }
                  >
                    Excluir
                  </Button>
                </div>
              </li>
            ),
          )}
        </ul>
      </section>

      <section
        aria-labelledby="empresas"
        className="flex flex-col gap-3 rounded-xl border bg-card p-6"
      >
        <div>
          <h2 id="empresas" className="text-lg font-semibold">
            Empresas que você segue (opcional)
          </h2>
          <p className="text-sm text-muted-foreground">
            Não é preciso seguir empresas: o catálogo cresce sozinho. Seguir só
            dá prioridade às vagas de uma empresa nas suas descobertas. Funciona
            com páginas de carreira no Greenhouse ou no Lever.
          </p>
        </div>
        {status.consent && (
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void act(async () => {
                await api("/api/v1/company-follows", {
                  method: "POST",
                  body: { url: followUrl },
                });
                setFollowUrl("");
                await load();
                setMessage({ kind: "success", text: "Empresa adicionada." });
              });
            }}
          >
            <div className="min-w-64 flex-1">
              <Field
                id="follow-url"
                name="url"
                type="url"
                label="Link da página de vagas"
                placeholder="https://boards.greenhouse.io/empresa"
                value={followUrl}
                onChange={(e) => setFollowUrl(e.target.value)}
              />
            </div>
            <Button type="submit" disabled={busy || !followUrl.trim()}>
              Seguir
            </Button>
          </form>
        )}
        {follows.length > 0 && (
          <ul className="flex flex-col gap-2">
            {follows.map((f) => (
              <li
                key={f.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3 text-sm"
              >
                <span>
                  <strong>{f.company_name ?? f.board_token}</strong>{" "}
                  <span className="text-muted-foreground">
                    · {f.ats === "greenhouse" ? "Greenhouse" : "Lever"} ·{" "}
                    {f.status === "invalid"
                      ? "página não encontrada"
                      : `${f.open_jobs} vaga(s) aberta(s)`}
                  </span>
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  disabled={busy}
                  onClick={() =>
                    act(async () => {
                      await api(`/api/v1/company-follows/${f.id}`, {
                        method: "DELETE",
                      });
                      await load();
                    })
                  }
                >
                  Deixar de seguir
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section
        aria-labelledby="catalogo"
        className="rounded-xl border bg-card p-6 text-sm"
      >
        <h2 id="catalogo" className="text-lg font-semibold">
          De onde vêm as vagas
        </h2>
        <ul className="mt-2 flex flex-col gap-1.5">
          <li>
            <strong>Catálogo de empresas (Greenhouse e Lever):</strong>{" "}
            {status.companies_in_catalog} empresa(s),{" "}
            {status.open_jobs_in_catalog} vaga(s) aberta(s).{" "}
            {status.last_collected_at
              ? `Última coleta: ${DATE.format(new Date(status.last_collected_at))}.`
              : "A coleta começa quando o app estiver no ar (uma vez por dia)."}
          </li>
          <li className="text-muted-foreground">
            <strong>Agregadores (Jooble, Adzuna):</strong> em breve.
          </li>
          <li className="text-muted-foreground">
            <strong>Alertas por e-mail (LinkedIn, Gupy, Indeed):</strong> em
            breve.
          </li>
        </ul>
        <p className="mt-3 text-xs text-muted-foreground">
          Só fontes com API pública de leitura. O app nunca acessa sua conta em
          sites de emprego nem se candidata por você.
        </p>
      </section>
    </div>
  );
}

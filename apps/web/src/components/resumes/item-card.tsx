"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { ResumeItem, ResumeItemType } from "@/lib/auth-types";
import { splitList } from "@/lib/labels";
import {
  formatPeriod,
  fromMonth,
  itemTitle,
  linesToBullets,
  toMonth,
} from "@/lib/resumes";
import { cn } from "@/lib/utils";

type Payload = Record<string, unknown>;

const HAS = {
  roleCompany: new Set<ResumeItemType>(["experience"]),
  institution: new Set<ResumeItemType>(["education", "certification"]),
  period: new Set<ResumeItemType>(["experience", "education"]),
  singleDate: new Set<ResumeItemType>(["certification"]),
  description: new Set<ResumeItemType>([
    "summary",
    "experience",
    "project",
    "language",
  ]),
  bullets: new Set<ResumeItemType>(["experience", "project"]),
  skills: new Set<ResumeItemType>(["experience", "project", "skill"]),
  role: new Set<ResumeItemType>([
    "experience",
    "education",
    "certification",
    "project",
    "language",
  ]),
};

const ROLE_LABEL: Partial<Record<ResumeItemType, string>> = {
  experience: "Cargo",
  education: "Curso",
  certification: "Certificação",
  project: "Projeto",
  language: "Idioma",
};

/** Lê o formulário de edição e devolve só os campos que o tipo de item usa. */
export function itemPayload(
  type: ResumeItemType,
  form: FormData,
  item: ResumeItem | null,
): Payload {
  const get = (name: string) => String(form.get(name) ?? "").trim();
  const out: Payload = {};
  if (HAS.role.has(type)) out.role = get("role") || null;
  if (HAS.roleCompany.has(type)) {
    out.company = get("company") || null;
    out.location = get("location") || null;
  }
  if (HAS.institution.has(type)) out.institution = get("institution") || null;
  if (HAS.period.has(type)) {
    out.is_current = form.get("is_current") === "on";
    out.start_date = fromMonth(get("start"));
    out.end_date = out.is_current ? null : fromMonth(get("end"));
  }
  if (HAS.singleDate.has(type)) out.start_date = fromMonth(get("start"));
  if (HAS.description.has(type)) out.description = get("description") || null;
  if (HAS.bullets.has(type))
    out.bullets = linesToBullets(
      String(form.get("bullets") ?? ""),
      item?.bullets ?? [],
    );
  if (HAS.skills.has(type)) out.skills = splitList(get("skills"));
  return out;
}

export function ItemForm({
  type,
  item,
  onSubmit,
  onCancel,
  submitLabel,
}: {
  type: ResumeItemType;
  item: ResumeItem | null;
  onSubmit: (payload: Payload) => Promise<void>;
  onCancel: () => void;
  submitLabel: string;
}) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [current, setCurrent] = useState(item?.is_current ?? false);
  const key = item?.id ?? `new-${type}`;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSubmit(
        itemPayload(type, new FormData(event.currentTarget), item),
      );
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? "Confira as datas: o fim não pode ser antes do início."
          : err instanceof ApiError
            ? err.message
            : "Não foi possível salvar.",
      );
    } finally {
      setSaving(false);
    }
  }

  const textarea =
    "min-h-24 rounded-lg border border-input bg-card p-3 text-sm";
  return (
    <form onSubmit={submit} className="flex flex-col gap-3" noValidate>
      <div className="grid gap-3 sm:grid-cols-2">
        {HAS.role.has(type) && (
          <Field
            id={`${key}-role`}
            name="role"
            label={ROLE_LABEL[type] ?? "Título"}
            defaultValue={item?.role ?? ""}
          />
        )}
        {HAS.roleCompany.has(type) && (
          <Field
            id={`${key}-company`}
            name="company"
            label="Empresa"
            defaultValue={item?.company ?? ""}
          />
        )}
        {HAS.institution.has(type) && (
          <Field
            id={`${key}-institution`}
            name="institution"
            label={type === "education" ? "Instituição" : "Emissor"}
            defaultValue={item?.institution ?? ""}
          />
        )}
        {HAS.roleCompany.has(type) && (
          <Field
            id={`${key}-location`}
            name="location"
            label="Local"
            defaultValue={item?.location ?? ""}
          />
        )}
        {(HAS.period.has(type) || HAS.singleDate.has(type)) && (
          <Field
            id={`${key}-start`}
            name="start"
            type="month"
            label={HAS.singleDate.has(type) ? "Data" : "Início"}
            defaultValue={toMonth(item?.start_date ?? null)}
          />
        )}
        {HAS.period.has(type) && !current && (
          <Field
            id={`${key}-end`}
            name="end"
            type="month"
            label="Fim"
            defaultValue={toMonth(item?.end_date ?? null)}
          />
        )}
      </div>
      {HAS.period.has(type) && (
        <label className="flex min-h-10 items-center gap-2 text-sm">
          <input
            type="checkbox"
            name="is_current"
            className="size-4"
            checked={current}
            onChange={(e) => setCurrent(e.target.checked)}
          />
          {type === "education" ? "Em andamento" : "Trabalho atual"}
        </label>
      )}
      {HAS.description.has(type) && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${key}-description`} className="text-sm font-medium">
            {type === "language"
              ? "Nível"
              : type === "summary"
                ? "Resumo"
                : "Descrição"}
          </label>
          {type === "language" ? (
            <input
              id={`${key}-description`}
              name="description"
              defaultValue={item?.description ?? ""}
              className="min-h-10 rounded-lg border border-input bg-card px-3 text-sm"
            />
          ) : (
            <textarea
              id={`${key}-description`}
              name="description"
              defaultValue={item?.description ?? ""}
              className={textarea}
            />
          )}
        </div>
      )}
      {HAS.bullets.has(type) && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${key}-bullets`} className="text-sm font-medium">
            Realizações e atividades
          </label>
          <textarea
            id={`${key}-bullets`}
            name="bullets"
            defaultValue={(item?.bullets ?? []).map((b) => b.text).join("\n")}
            className={textarea}
            aria-describedby={`${key}-bullets-hint`}
          />
          <p
            id={`${key}-bullets-hint`}
            className="text-xs text-muted-foreground"
          >
            Uma por linha. Use só o que é verdade: o CV direcionado parte daqui.
          </p>
        </div>
      )}
      {HAS.skills.has(type) && (
        <Field
          id={`${key}-skills`}
          name="skills"
          label={
            type === "skill"
              ? "Competências"
              : "Ferramentas e competências usadas"
          }
          hint="Separe por vírgula."
          defaultValue={(item?.skills ?? []).join(", ")}
        />
      )}
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={saving}>
          {saving ? "Salvando…" : submitLabel}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

export function ItemCard({
  item,
  onChanged,
  onDeleted,
}: {
  item: ResumeItem;
  onChanged: (item: ResumeItem) => void;
  onDeleted: (id: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function patch(payload: Payload) {
    const updated = await api<ResumeItem>(`/api/v1/resume-items/${item.id}`, {
      method: "PATCH",
      body: payload,
    });
    onChanged(updated);
  }

  async function run(action: () => Promise<void>) {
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

  const period = formatPeriod(item);
  return (
    <article
      className={cn(
        "flex scroll-mt-6 flex-col gap-3 rounded-lg border p-4 target:ring-2 target:ring-primary",
        item.user_verified
          ? "border-border"
          : "border-warning-foreground/40 bg-warning/30",
      )}
      aria-label={itemTitle(item)}
      id={`item-${item.id}`}
    >
      {editing ? (
        <ItemForm
          type={item.type}
          item={item}
          submitLabel="Salvar e confirmar"
          onCancel={() => setEditing(false)}
          onSubmit={async (payload) => {
            await patch({ ...payload, user_verified: true });
            setEditing(false);
          }}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <h3 className="text-sm font-semibold">{itemTitle(item)}</h3>
              {(period || item.location) && (
                <p className="text-xs text-muted-foreground">
                  {[period, item.location].filter(Boolean).join(" · ")}
                </p>
              )}
            </div>
            <span
              className={cn(
                "rounded-md px-2 py-0.5 text-xs font-medium",
                item.user_verified
                  ? "bg-success text-success-foreground"
                  : "bg-warning text-warning-foreground",
              )}
            >
              {item.user_verified
                ? "Confirmado"
                : item.origin === "user"
                  ? "Adicionado"
                  : "A revisar"}
            </span>
          </div>
          {item.description && item.type !== "language" && (
            <p className="text-sm whitespace-pre-line">{item.description}</p>
          )}
          {item.bullets.length > 0 && (
            <ul className="list-disc pl-5 text-sm">
              {item.bullets.map((b) => (
                <li key={b.id}>{b.text}</li>
              ))}
            </ul>
          )}
          {item.skills.length > 0 && (
            <ul className="flex flex-wrap gap-1.5" aria-label="Competências">
              {item.skills.map((s) => (
                <li key={s} className="rounded-md bg-muted px-2 py-0.5 text-xs">
                  {s}
                </li>
              ))}
            </ul>
          )}
          {error && <FormAlert kind="error">{error}</FormAlert>}
          <div className="flex flex-wrap gap-2">
            {!item.user_verified && (
              <Button
                type="button"
                disabled={busy}
                onClick={() => run(() => patch({ user_verified: true }))}
              >
                Está correto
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
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await api(`/api/v1/resume-items/${item.id}`, {
                    method: "DELETE",
                  });
                  onDeleted(item.id);
                })
              }
            >
              Excluir
            </Button>
          </div>
        </>
      )}
    </article>
  );
}

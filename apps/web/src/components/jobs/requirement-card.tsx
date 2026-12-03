"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert, SelectField } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  JobRequirement,
  RequirementCategory,
  RequirementPriority,
} from "@/lib/auth-types";
import { CATEGORY_LABELS, PRIORITY_ORDER, PRIORITY_SINGULAR } from "@/lib/jobs";

type Payload = {
  requirement: string;
  category: RequirementCategory;
  priority: RequirementPriority;
  is_eliminatory: boolean;
};

const CATEGORY_OPTIONS = Object.entries(CATEGORY_LABELS) as [
  RequirementCategory,
  string,
][];
const PRIORITY_OPTIONS = PRIORITY_ORDER.map(
  (p) => [p, PRIORITY_SINGULAR[p]] as const,
);

export function RequirementForm({
  requirement,
  defaultPriority,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  requirement: JobRequirement | null;
  defaultPriority: RequirementPriority;
  submitLabel: string;
  onSubmit: (payload: Payload) => Promise<void>;
  onCancel: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const key = requirement?.id ?? `novo-${defaultPriority}`;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = String(form.get("requirement") ?? "").trim();
    if (!text) {
      setError("Descreva o requisito.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onSubmit({
        requirement: text,
        category: form.get("category") as RequirementCategory,
        priority: form.get("priority") as RequirementPriority,
        is_eliminatory: form.get("is_eliminatory") === "on",
      });
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível salvar.",
      );
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3" noValidate>
      <Field
        id={`${key}-req`}
        name="requirement"
        label="Requisito"
        defaultValue={requirement?.requirement ?? ""}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <SelectField
          id={`${key}-cat`}
          name="category"
          label="Tipo"
          options={CATEGORY_OPTIONS}
          defaultValue={requirement?.category ?? "skill"}
        />
        <SelectField
          id={`${key}-prio`}
          name="priority"
          label="Peso"
          options={PRIORITY_OPTIONS}
          defaultValue={requirement?.priority ?? defaultPriority}
        />
      </div>
      <label className="flex min-h-10 items-center gap-2 text-sm">
        <input
          type="checkbox"
          name="is_eliminatory"
          className="size-4"
          defaultChecked={requirement?.is_eliminatory ?? false}
        />
        Eliminatório (sem isso, a candidatura não segue)
      </label>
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

export function RequirementCard({
  requirement,
  onChanged,
  onDeleted,
}: {
  requirement: JobRequirement;
  onChanged: (r: JobRequirement) => void;
  onDeleted: (id: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (editing) {
    return (
      <li className="rounded-lg border p-4">
        <RequirementForm
          requirement={requirement}
          defaultPriority={requirement.priority}
          submitLabel="Salvar"
          onCancel={() => setEditing(false)}
          onSubmit={async (payload) => {
            onChanged(
              await api<JobRequirement>(
                `/api/v1/job-requirements/${requirement.id}`,
                {
                  method: "PATCH",
                  body: payload,
                },
              ),
            );
            setEditing(false);
          }}
        />
      </li>
    );
  }

  return (
    <li
      className="flex flex-col gap-2 rounded-lg border p-4"
      aria-label={requirement.requirement}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="text-sm font-medium">{requirement.requirement}</p>
        <span className="flex flex-wrap gap-1.5">
          <span className="rounded-md bg-muted px-2 py-0.5 text-xs">
            {CATEGORY_LABELS[requirement.category]}
          </span>
          {requirement.is_eliminatory && (
            <span className="rounded-md bg-destructive px-2 py-0.5 text-xs text-destructive-foreground">
              Eliminatório
            </span>
          )}
          {requirement.user_edited && (
            <span className="rounded-md bg-accent px-2 py-0.5 text-xs text-accent-foreground">
              Editado por você
            </span>
          )}
        </span>
      </div>
      {requirement.evidence && (
        <blockquote className="border-l-2 border-border pl-3 text-xs text-muted-foreground">
          Trecho da vaga: “{requirement.evidence}”
        </blockquote>
      )}
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={() => setEditing(true)}
        >
          Editar
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={async () => {
            try {
              await api(`/api/v1/job-requirements/${requirement.id}`, {
                method: "DELETE",
              });
              onDeleted(requirement.id);
            } catch (err) {
              setError(
                err instanceof ApiError
                  ? err.message
                  : "Não foi possível excluir.",
              );
            }
          }}
        >
          Excluir
        </Button>
      </div>
    </li>
  );
}

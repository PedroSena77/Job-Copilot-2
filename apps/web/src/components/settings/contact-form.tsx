"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { CVContact } from "@/lib/auth-types";

const FIELDS = [
  {
    name: "full_name",
    label: "Nome completo",
    type: "text",
    autoComplete: "name",
  },
  { name: "email", label: "E-mail", type: "email", autoComplete: "email" },
  { name: "phone", label: "Telefone", type: "tel", autoComplete: "tel" },
  {
    name: "city",
    label: "Cidade",
    type: "text",
    autoComplete: "address-level2",
    hint: "Ex.: São Paulo, SP",
  },
  {
    name: "linkedin_url",
    label: "LinkedIn",
    type: "url",
    hint: "Link completo, começando com https://",
  },
  { name: "website_url", label: "Site ou portfólio (opcional)", type: "url" },
] as const;

export function contactPayload(form: FormData): Record<string, string | null> {
  const out: Record<string, string | null> = {};
  for (const f of FIELDS) {
    const value = String(form.get(f.name) ?? "").trim();
    out[f.name] = value || null;
  }
  return out;
}

export function ContactForm() {
  const [contact, setContact] = useState<CVContact | null | undefined>(
    undefined,
  );
  const [result, setResult] = useState<{
    kind: "error" | "success";
    text: string;
  } | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    api<CVContact | null>("/api/v1/profile/contact")
      .then((c) => active && setContact(c))
      .catch(() => active && setContact(null));
    return () => {
      active = false;
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = contactPayload(new FormData(event.currentTarget));
    if (!body.full_name) {
      setResult({ kind: "error", text: "Informe seu nome completo." });
      return;
    }
    setSaving(true);
    setResult(null);
    try {
      setContact(
        await api<CVContact>("/api/v1/profile/contact", {
          method: "PUT",
          body,
        }),
      );
      setResult({ kind: "success", text: "Dados de contato salvos." });
    } catch (err) {
      setResult({
        kind: "error",
        text:
          err instanceof ApiError && err.status === 422
            ? "Confira os campos: o LinkedIn e o site precisam começar com https:// e o telefone só pode ter números."
            : "Não foi possível salvar.",
      });
    } finally {
      setSaving(false);
    }
  }

  if (contact === undefined) return <p role="status">Carregando…</p>;
  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-4"
      noValidate
      aria-label="Dados de contato para o CV"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {FIELDS.map((f) => (
          <Field
            key={f.name}
            id={`contact-${f.name}`}
            name={f.name}
            label={f.label}
            type={f.type}
            autoComplete={"autoComplete" in f ? f.autoComplete : undefined}
            hint={"hint" in f ? f.hint : undefined}
            defaultValue={contact?.[f.name] ?? ""}
          />
        ))}
      </div>
      {result && <FormAlert kind={result.kind}>{result.text}</FormAlert>}
      <Button type="submit" disabled={saving} className="self-start">
        {saving ? "Salvando…" : "Salvar contato"}
      </Button>
    </form>
  );
}

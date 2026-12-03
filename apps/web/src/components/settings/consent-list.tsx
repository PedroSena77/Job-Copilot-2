"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { ConsentPurpose, ConsentState } from "@/lib/auth-types";
import { CONSENT_TEXTS } from "@/lib/labels";

const DATE = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
});

/**
 * Lista de autorizações. No onboarding, `terms` aparece desmarcado e é obrigatório;
 * em Configurações, `terms` aparece só como informação (retirar = excluir a conta).
 */
export function ConsentList({
  mode,
  onSaved,
}: {
  mode: "onboarding" | "settings";
  onSaved?: (state: ConsentState) => void;
}) {
  const [state, setState] = useState<ConsentState | null>(null);
  const [choices, setChoices] = useState<
    Partial<Record<ConsentPurpose, boolean>>
  >({});
  const [result, setResult] = useState<{
    kind: "error" | "success";
    text: string;
  } | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    api<ConsentState>("/api/v1/consents")
      .then((s) => {
        if (!active) return;
        setState(s);
        setChoices(
          Object.fromEntries(s.items.map((i) => [i.purpose, i.granted])),
        );
      })
      .catch(() => {
        if (active)
          setResult({
            kind: "error",
            text: "Não foi possível carregar suas autorizações.",
          });
      });
    return () => {
      active = false;
    };
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!choices.terms) {
      setResult({
        kind: "error",
        text: "Para continuar, aceite os termos de uso e a política de privacidade.",
      });
      return;
    }
    setSaving(true);
    setResult(null);
    try {
      const items = Object.entries(choices).map(([purpose, granted]) => ({
        purpose: purpose as ConsentPurpose,
        granted: Boolean(granted),
      }));
      const saved = await api<ConsentState>("/api/v1/consents", {
        method: "PUT",
        body: { items },
      });
      setState(saved);
      setResult({ kind: "success", text: "Autorizações salvas." });
      onSaved?.(saved);
    } catch (err) {
      setResult({
        kind: "error",
        text:
          err instanceof ApiError ? err.message : "Não foi possível salvar.",
      });
    } finally {
      setSaving(false);
    }
  }

  if (!state) {
    return result ? (
      <FormAlert kind="error">{result.text}</FormAlert>
    ) : (
      <p role="status">Carregando…</p>
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <ul className="flex flex-col gap-3">
        {state.items.map((item) => {
          const text = CONSENT_TEXTS[item.purpose];
          const locked = mode === "settings" && item.required;
          return (
            <li key={item.purpose} className="rounded-lg border p-4">
              <label className="flex gap-3">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 shrink-0"
                  checked={Boolean(choices[item.purpose])}
                  disabled={locked}
                  onChange={(e) =>
                    setChoices({ ...choices, [item.purpose]: e.target.checked })
                  }
                  aria-describedby={`consent-${item.purpose}`}
                />
                <span className="flex flex-col gap-1">
                  <span className="text-sm font-medium">
                    {text.title}
                    {item.required && (
                      <span className="text-muted-foreground">
                        {" "}
                        (obrigatório)
                      </span>
                    )}
                  </span>
                  <span
                    id={`consent-${item.purpose}`}
                    className="text-xs text-muted-foreground"
                  >
                    {text.description}
                    {item.purpose === "terms" && (
                      <>
                        {" "}
                        <Link href="/privacidade" target="_blank">
                          Ler resumo
                        </Link>
                      </>
                    )}
                    {locked &&
                      " · Para retirar este aceite, exclua sua conta abaixo."}
                    {mode === "settings" && item.updated_at && (
                      <>
                        {" "}
                        · Atualizado em {DATE.format(new Date(item.updated_at))}
                      </>
                    )}
                  </span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      {result && <FormAlert kind={result.kind}>{result.text}</FormAlert>}
      <Button type="submit" disabled={saving} className="self-start">
        {saving
          ? "Salvando…"
          : mode === "onboarding"
            ? "Continuar"
            : "Salvar autorizações"}
      </Button>
    </form>
  );
}

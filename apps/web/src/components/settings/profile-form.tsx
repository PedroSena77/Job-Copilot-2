"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type {
  Profile,
  ProfileUpdate,
  Seniority,
  WorkMode,
} from "@/lib/auth-types";
import {
  LANGUAGE_LEVELS,
  SENIORITY_LABELS,
  splitList,
  WORK_MODE_LABELS,
} from "@/lib/labels";

type Language = { language: string; level: string };

export function toProfileUpdate(
  form: FormData,
  languages: Language[],
): ProfileUpdate {
  const seniority = String(form.get("seniority") ?? "");
  return {
    target_roles: splitList(String(form.get("target_roles") ?? "")),
    seniority: seniority ? (seniority as Seniority) : null,
    locations: splitList(String(form.get("locations") ?? "")),
    work_modes: form.getAll("work_modes").map(String) as WorkMode[],
    industries: splitList(String(form.get("industries") ?? "")),
    languages: languages
      .filter((l) => l.language.trim())
      .map((l) => ({ language: l.language.trim(), level: l.level || null })),
  };
}

export function ProfileForm({
  submitLabel = "Salvar perfil",
  onSaved,
}: {
  submitLabel?: string;
  onSaved?: (profile: Profile) => void;
}) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [result, setResult] = useState<{
    kind: "error" | "success";
    text: string;
  } | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    api<Profile>("/api/v1/profile")
      .then((p) => {
        if (!active) return;
        setProfile(p);
        setLanguages(
          p.languages.map((l) => ({
            language: l.language,
            level: l.level ?? "",
          })),
        );
      })
      .catch(() => {
        if (active)
          setResult({
            kind: "error",
            text: "Não foi possível carregar o perfil.",
          });
      });
    return () => {
      active = false;
    };
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setResult(null);
    try {
      const saved = await api<Profile>("/api/v1/profile", {
        method: "PUT",
        body: toProfileUpdate(new FormData(event.currentTarget), languages),
      });
      setProfile(saved);
      setResult({ kind: "success", text: "Perfil salvo." });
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

  if (!profile) {
    return result ? (
      <FormAlert kind="error">{result.text}</FormAlert>
    ) : (
      <p role="status">Carregando perfil…</p>
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
      <Field
        id="target_roles"
        name="target_roles"
        label="Cargos que você procura"
        hint="Separe por vírgula. Ex.: Desenvolvedora Back-end, Engenheira de Dados"
        defaultValue={profile.target_roles.join(", ")}
      />
      <div className="flex flex-col gap-1.5">
        <label htmlFor="seniority" className="text-sm font-medium">
          Senioridade
        </label>
        <select
          id="seniority"
          name="seniority"
          defaultValue={profile.seniority ?? ""}
          className="min-h-10 rounded-lg border border-input bg-card px-3 text-sm"
        >
          <option value="">Não informar</option>
          {Object.entries(SENIORITY_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-sm font-medium">
          Modelos de trabalho que você aceita
        </legend>
        <div className="flex flex-wrap gap-4">
          {Object.entries(WORK_MODE_LABELS).map(([value, label]) => (
            <label
              key={value}
              className="flex min-h-10 items-center gap-2 text-sm"
            >
              <input
                type="checkbox"
                name="work_modes"
                value={value}
                defaultChecked={profile.work_modes.includes(value as WorkMode)}
                className="size-4"
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <Field
        id="locations"
        name="locations"
        label="Locais"
        hint="Cidades ou regiões, separadas por vírgula. Ex.: São Paulo, SP, Campinas, SP"
        defaultValue={profile.locations.join(", ")}
      />
      <Field
        id="industries"
        name="industries"
        label="Setores de interesse (opcional)"
        hint="Ex.: Fintech, Saúde, Varejo"
        defaultValue={profile.industries.join(", ")}
      />
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-sm font-medium">Idiomas</legend>
        {languages.map((lang, i) => (
          <div key={i} className="flex flex-wrap items-end gap-2">
            <Field
              id={`language-${i}`}
              label="Idioma"
              value={lang.language}
              onChange={(e) =>
                setLanguages(
                  languages.map((l, j) =>
                    j === i ? { ...l, language: e.target.value } : l,
                  ),
                )
              }
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor={`level-${i}`} className="text-sm font-medium">
                Nível
              </label>
              <select
                id={`level-${i}`}
                value={lang.level}
                onChange={(e) =>
                  setLanguages(
                    languages.map((l, j) =>
                      j === i ? { ...l, level: e.target.value } : l,
                    ),
                  )
                }
                className="min-h-10 rounded-lg border border-input bg-card px-3 text-sm"
              >
                <option value="">Não informar</option>
                {LANGUAGE_LEVELS.map((lvl) => (
                  <option key={lvl} value={lvl}>
                    {lvl}
                  </option>
                ))}
              </select>
            </div>
            <Button
              type="button"
              variant="ghost"
              onClick={() => setLanguages(languages.filter((_, j) => j !== i))}
              aria-label={`Remover idioma ${lang.language || i + 1}`}
            >
              Remover
            </Button>
          </div>
        ))}
        <Button
          type="button"
          variant="outline"
          className="self-start"
          onClick={() =>
            setLanguages([...languages, { language: "", level: "" }])
          }
        >
          Adicionar idioma
        </Button>
      </fieldset>
      {result && <FormAlert kind={result.kind}>{result.text}</FormAlert>}
      <Button type="submit" disabled={saving} className="self-start">
        {saving ? "Salvando…" : submitLabel}
      </Button>
    </form>
  );
}

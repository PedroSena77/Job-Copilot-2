"use client";

import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { MessageOut, User } from "@/lib/auth-types";

type Result = { kind: "error" | "success"; text: string } | null;

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export function AccountSection() {
  const { user, setUser } = useAuth();
  const [result, setResult] = useState<Result>(null);
  const [saving, setSaving] = useState(false);
  if (!user) return null;

  const methods = [
    user.has_password && "E-mail e senha",
    (user.linked_providers ?? []).includes("google") && "Google",
    (user.linked_providers ?? []).includes("github") && "GitHub",
  ].filter(Boolean);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setResult(null);
    try {
      const fullName = String(
        new FormData(event.currentTarget).get("full_name"),
      ).trim();
      const updated = await api<User>("/api/v1/me", {
        method: "PATCH",
        body: { full_name: fullName || null },
      });
      setUser(updated);
      setResult({ kind: "success", text: "Nome atualizado." });
    } catch (err) {
      setResult({
        kind: "error",
        text: errorText(err, "Não foi possível salvar."),
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <Field
        id="full_name"
        name="full_name"
        label="Nome"
        defaultValue={user.full_name ?? ""}
        autoComplete="name"
      />
      <dl className="grid gap-1 text-sm sm:grid-cols-[10rem_1fr]">
        <dt className="text-muted-foreground">E-mail</dt>
        <dd>
          {user.email}{" "}
          {user.email_verified_at ? "(confirmado)" : "(não confirmado)"}
        </dd>
        <dt className="text-muted-foreground">Formas de entrar</dt>
        <dd>{methods.join(", ") || "—"}</dd>
      </dl>
      {result && <FormAlert kind={result.kind}>{result.text}</FormAlert>}
      <Button type="submit" disabled={saving} className="self-start">
        {saving ? "Salvando…" : "Salvar nome"}
      </Button>
    </form>
  );
}

export function DataSection() {
  const { user, logout } = useAuth();
  const [downloading, setDownloading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [result, setResult] = useState<Result>(null);
  if (!user) return null;

  async function download() {
    setDownloading(true);
    setResult(null);
    try {
      const data = await api<unknown>("/api/v1/me/export");
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = `job-copilot-meus-dados-${new Date().toISOString().slice(0, 10)}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setResult({
        kind: "error",
        text: errorText(err, "Não foi possível gerar o arquivo."),
      });
    } finally {
      setDownloading(false);
    }
  }

  async function onDelete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setDeleting(true);
    setResult(null);
    try {
      await api<MessageOut>("/api/v1/me", {
        method: "DELETE",
        body: {
          confirmation: String(form.get("confirmation")).trim(),
          password: user?.has_password ? String(form.get("password")) : null,
          confirm_email: user?.has_password
            ? null
            : String(form.get("confirm_email")),
        },
      });
      await logout("/login?motivo=conta-excluida");
    } catch (err) {
      setResult({
        kind: "error",
        text:
          err instanceof ApiError && err.status === 422
            ? "Digite EXCLUIR para confirmar."
            : errorText(err, "Não foi possível excluir."),
      });
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">Baixar meus dados</h3>
        <p className="text-sm text-muted-foreground">
          Um arquivo com tudo o que o Job Copilot guarda sobre você: conta,
          perfil, autorizações, currículos, vagas e candidaturas. Senhas e
          chaves de acesso nunca entram no arquivo.
        </p>
        <Button
          type="button"
          variant="outline"
          onClick={download}
          disabled={downloading}
          className="self-start"
        >
          {downloading ? "Gerando…" : "Baixar meus dados"}
        </Button>
      </div>
      <div className="flex flex-col gap-2 rounded-lg border border-destructive-foreground/40 p-4">
        <h3 className="text-sm font-semibold">Excluir minha conta</h3>
        <p className="text-sm text-muted-foreground">
          Apaga de forma definitiva sua conta e todos os seus dados e arquivos.
          Não dá para desfazer. Se quiser guardar uma cópia, baixe seus dados
          antes.
        </p>
        {!confirming ? (
          <Button
            type="button"
            variant="outline"
            onClick={() => setConfirming(true)}
            className="self-start"
          >
            Quero excluir minha conta
          </Button>
        ) : (
          <form onSubmit={onDelete} className="flex flex-col gap-3" noValidate>
            {user.has_password ? (
              <Field
                id="delete-password"
                name="password"
                type="password"
                label="Sua senha"
                autoComplete="current-password"
              />
            ) : (
              <Field
                id="delete-email"
                name="confirm_email"
                type="email"
                label="Digite o e-mail da conta"
              />
            )}
            <Field
              id="delete-confirmation"
              name="confirmation"
              label="Digite EXCLUIR para confirmar"
              autoComplete="off"
            />
            <div className="flex flex-wrap gap-2">
              <Button
                type="submit"
                disabled={deleting}
                className="bg-destructive-foreground text-card"
              >
                {deleting ? "Excluindo…" : "Excluir definitivamente"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => setConfirming(false)}
              >
                Cancelar
              </Button>
            </div>
          </form>
        )}
      </div>
      {result && <FormAlert kind={result.kind}>{result.text}</FormAlert>}
    </div>
  );
}

"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth-provider";
import { OAUTH_ERRORS, OAuthButtons } from "@/components/auth/oauth-buttons";
import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { SessionOut } from "@/lib/auth-types";

/** Só aceita caminhos internos (evita redirecionar para outro site via ?next=). */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { status, setUser } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const next = safeNext(params.get("next"));
  const errorCode = params.get("erro");
  const oauthError = errorCode
    ? (OAUTH_ERRORS[errorCode] ?? OAUTH_ERRORS.falha_provedor)
    : null;

  useEffect(() => {
    if (status === "authenticated") router.replace(next);
  }, [status, router, next]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    setError(null);
    try {
      const session = await api<SessionOut>("/api/v1/auth/login", {
        method: "POST",
        body: {
          email: String(form.get("email")),
          password: String(form.get("password")),
        },
      });
      setUser(session.user);
      router.replace(next);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Não foi possível entrar.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <h1 className="font-display text-2xl font-semibold">Entrar</h1>
      {params.get("motivo") === "senha-redefinida" && (
        <FormAlert kind="success">
          Senha alterada. Entre com a nova senha.
        </FormAlert>
      )}
      {params.get("motivo") === "conta-excluida" && (
        <FormAlert kind="success">
          Sua conta e todos os seus dados foram excluídos.
        </FormAlert>
      )}
      {oauthError && <FormAlert kind="error">{oauthError}</FormAlert>}
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <OAuthButtons next={next} />
      <Field
        id="email"
        name="email"
        type="email"
        label="E-mail"
        autoComplete="email"
        required
      />
      <Field
        id="password"
        name="password"
        type="password"
        label="Senha"
        autoComplete="current-password"
        required
      />
      <Button type="submit" disabled={submitting}>
        {submitting ? "Entrando…" : "Entrar"}
      </Button>
      <div className="flex flex-wrap justify-between gap-2 text-sm">
        <Link href="/esqueci-senha">Esqueci minha senha</Link>
        <Link href="/cadastro">Criar conta</Link>
      </div>
    </form>
  );
}

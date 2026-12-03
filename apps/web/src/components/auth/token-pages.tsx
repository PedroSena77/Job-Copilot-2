"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth-provider";
import { validatePassword } from "@/components/auth/register-form";
import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { MessageOut } from "@/lib/auth-types";

type Result = { kind: "error" | "success"; text: string } | null;

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export function ForgotPasswordForm() {
  const [result, setResult] = useState<Result>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSubmitting(true);
    try {
      const res = await api<MessageOut>("/api/v1/auth/forgot-password", {
        method: "POST",
        body: { email: String(form.get("email")) },
      });
      setResult({ kind: "success", text: res.message });
    } catch (err) {
      setResult({
        kind: "error",
        text: message(err, "Não foi possível enviar o link."),
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <h1 className="font-display text-2xl font-semibold">
        Esqueci minha senha
      </h1>
      <p className="text-sm text-muted-foreground">
        Informe seu e-mail. Se houver uma conta, enviamos um link para criar uma
        nova senha.
      </p>
      {result && <FormAlert kind={result.kind}>{result.text}</FormAlert>}
      <Field
        id="email"
        name="email"
        type="email"
        label="E-mail"
        autoComplete="email"
        required
      />
      <Button type="submit" disabled={submitting}>
        {submitting ? "Enviando…" : "Enviar link"}
      </Button>
      <Link href="/login" className="text-sm">
        Voltar para o login
      </Link>
    </form>
  );
}

export function ResetPasswordForm() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [error, setError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password"));
    const invalid = validatePassword(password, String(form.get("confirm")));
    setPasswordError(invalid);
    if (invalid) return;
    setSubmitting(true);
    setError(null);
    try {
      await api<MessageOut>("/api/v1/auth/reset-password", {
        method: "POST",
        body: { token, password },
      });
      router.replace("/login?motivo=senha-redefinida");
    } catch (err) {
      setError(message(err, "Não foi possível alterar a senha."));
    } finally {
      setSubmitting(false);
    }
  }

  if (!token) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="font-display text-2xl font-semibold">Link incompleto</h1>
        <FormAlert kind="error">
          Abra o link exatamente como chegou no seu e-mail.
        </FormAlert>
        <Link href="/esqueci-senha" className="text-sm">
          Pedir um novo link
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <h1 className="font-display text-2xl font-semibold">Criar nova senha</h1>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <Field
        id="password"
        name="password"
        type="password"
        label="Nova senha"
        autoComplete="new-password"
        error={passwordError ?? undefined}
        required
      />
      <Field
        id="confirm"
        name="confirm"
        type="password"
        label="Repita a nova senha"
        autoComplete="new-password"
        required
      />
      <Button type="submit" disabled={submitting}>
        {submitting ? "Salvando…" : "Salvar nova senha"}
      </Button>
    </form>
  );
}

export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const { status, reload } = useAuth();
  const [result, setResult] = useState<Result>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    if (!token) return;
    started.current = true;
    api<MessageOut>("/api/v1/auth/verify-email", {
      method: "POST",
      body: { token },
    })
      .then(async (res) => {
        // Atualiza a conta antes de liberar o link, para o aviso de e-mail sumir na hora.
        await reload().catch(() => undefined);
        setResult({ kind: "success", text: res.message });
      })
      .catch((err: unknown) =>
        setResult({
          kind: "error",
          text: message(err, "Não foi possível confirmar."),
        }),
      );
  }, [token, reload]);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="font-display text-2xl font-semibold">
        Confirmação de e-mail
      </h1>
      {!token ? (
        <FormAlert kind="error">
          Link incompleto. Abra o link exatamente como chegou no e-mail.
        </FormAlert>
      ) : result ? (
        <FormAlert kind={result.kind}>{result.text}</FormAlert>
      ) : (
        <p role="status">Confirmando…</p>
      )}
      {(result || !token) && (
        <Link
          href={status === "authenticated" ? "/" : "/login"}
          className="text-sm"
        >
          {status === "authenticated" ? "Ir para o app" : "Ir para o login"}
        </Link>
      )}
    </div>
  );
}

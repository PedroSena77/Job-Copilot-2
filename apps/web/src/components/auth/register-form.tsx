"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { OAuthButtons } from "@/components/auth/oauth-buttons";
import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/form";
import { api, ApiError } from "@/lib/api";
import type { MessageOut } from "@/lib/auth-types";

export const MIN_PASSWORD = 10;

export function validatePassword(
  password: string,
  confirm: string,
): string | null {
  if (password.length < MIN_PASSWORD)
    return `Use pelo menos ${MIN_PASSWORD} caracteres.`;
  if (password !== confirm) return "As senhas não são iguais.";
  return null;
}

export function RegisterForm() {
  const [error, setError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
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
      const fullName = String(form.get("full_name")).trim();
      const res = await api<MessageOut>("/api/v1/auth/register", {
        method: "POST",
        body: {
          email: String(form.get("email")),
          password,
          full_name: fullName || null,
        },
      });
      setDone(res.message);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível criar a conta.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (done) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="font-display text-2xl font-semibold">
          Confira seu e-mail
        </h1>
        <FormAlert kind="success">{done}</FormAlert>
        <Link href="/login" className="text-sm">
          Ir para o login
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <h1 className="font-display text-2xl font-semibold">Criar conta</h1>
      {error && <FormAlert kind="error">{error}</FormAlert>}
      <OAuthButtons />
      <Field
        id="full_name"
        name="full_name"
        label="Nome (opcional)"
        autoComplete="name"
      />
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
        autoComplete="new-password"
        hint={`Pelo menos ${MIN_PASSWORD} caracteres.`}
        error={passwordError ?? undefined}
        required
      />
      <Field
        id="confirm"
        name="confirm"
        type="password"
        label="Repita a senha"
        autoComplete="new-password"
        required
      />
      <Button type="submit" disabled={submitting}>
        {submitting ? "Criando…" : "Criar conta"}
      </Button>
      <p className="text-sm">
        Já tem conta? <Link href="/login">Entrar</Link>
      </p>
    </form>
  );
}

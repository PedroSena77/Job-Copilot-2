"use client";

import { useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { MessageOut } from "@/lib/auth-types";

export function VerifyEmailBanner() {
  const { user } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  if (!user || user.email_verified_at) return null;

  async function resend() {
    setSending(true);
    try {
      const res = await api<MessageOut>("/api/v1/auth/resend-verification", {
        method: "POST",
      });
      setMessage(res.message);
    } catch (err) {
      setMessage(
        err instanceof ApiError ? err.message : "Não foi possível reenviar.",
      );
    } finally {
      setSending(false);
    }
  }

  return (
    <div
      role="region"
      aria-label="Confirmação de e-mail"
      className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-warning bg-warning p-4 text-sm text-warning-foreground"
    >
      <p className="flex-1">
        Confirme seu e-mail para ativar todos os recursos. Enviamos um link para{" "}
        <strong>{user.email}</strong>.
      </p>
      {message ? (
        <p role="status">{message}</p>
      ) : (
        <Button
          type="button"
          variant="outline"
          onClick={resend}
          disabled={sending}
        >
          {sending ? "Enviando…" : "Reenviar link"}
        </Button>
      )}
    </div>
  );
}
